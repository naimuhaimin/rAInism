"""P7 web system: every page and API route, security rules (scrypt, CSRF, throttling, per-user 404, audit, headers),
runs on the real engine (small GA settings for speed) and explanations with a FAKE LLM (no API calls)."""
import json
import re
import time

import pytest

from experiments import ROOT

if not (ROOT / "runs" / "20261204-0303-jps2024").exists():
    pytest.skip("P4 run not present (server defaults come from it)", allow_module_level=True)

from rwh_server import create_app
from rwh_server import engine_bridge as E

SMALL = {"target_m3yr": 2000, "seeds": 2, "rainfall": {"source": "jps2024"},
         "ga": {"selection": "rank", "crossover": "block_uniform", "mutation": "random_reset", "p_crossover": 0.6,
                "p_mutation": 0.02, "pop_size": 10, "generations": 5}}
PW = "correct horse battery"


@pytest.fixture()
def app(tmp_path):
    return create_app({"INSTANCE": tmp_path / "instance", "TESTING": True, "RUN_IN_BACKGROUND": False})


@pytest.fixture()
def client(app):
    return app.test_client()


def csrf(c):
    c.get("/login")
    with c.session_transaction() as s:
        return s["csrf"]


def register(c, user="alice", pw=PW):
    tok = csrf(c)
    return c.post("/register", data={"username": user, "password": pw, "password2": pw, "csrf_token": tok})


def api(c, method, path, body=None):
    with c.session_transaction() as s:
        tok = s.get("csrf", "")
    return c.open(path, method=method, json=body, headers={"X-CSRF-Token": tok})


def logged_in(client, user="alice"):
    assert register(client, user).status_code == 302
    return client


# ---------- auth ----------

def test_register_login_logout_and_scrypt(client, app):
    assert client.get("/register").status_code == 200 and client.get("/login").status_code == 200
    r = register(client)
    assert r.status_code == 302
    import sqlite3
    con = sqlite3.connect(app.config["DATABASE"])
    h = con.execute("SELECT pw_hash FROM users WHERE username = 'alice'").fetchone()[0]
    assert h.startswith("scrypt:") and PW not in h
    assert con.execute("SELECT COUNT(*) FROM sites").fetchone()[0] == 1          # case-study site copied
    tok = csrf(client)
    assert client.post("/logout", data={"csrf_token": tok}).status_code == 302
    assert client.get("/").status_code == 302                                    # back to login
    tok = csrf(client)
    assert client.post("/login", data={"username": "alice", "password": PW, "csrf_token": tok}).status_code == 302
    assert client.get("/").status_code == 200


def test_landing_page_3d_site_model(client):
    """The sign-in page carries the case-study site (areas + pipe distances) for the 3D model, from the config."""
    import html
    page = client.get("/login").get_data(as_text=True)
    m = re.search(r'id="site3d" data-site="([^"]+)"', page)
    assert m and "site3d.js" in page
    model = json.loads(html.unescape(m.group(1)))
    _, roofs, _ = E.default_site()
    assert model == {k: roofs[k] for k in ("roof_ids", "tank_ids", "area", "dist")}
    assert client.get("/static/site3d.js").status_code == 200


def test_register_rules(client):
    tok = csrf(client)
    assert client.post("/register", data={"username": "a", "password": PW, "password2": PW, "csrf_token": tok}).status_code == 400
    assert client.post("/register", data={"username": "bob", "password": "short", "password2": "short",
                                          "csrf_token": tok}).status_code == 400
    assert register(client, "bob").status_code == 302
    client2 = client.application.test_client()
    assert register(client2, "BOB").status_code == 400                           # taken (case-insensitive)


def test_login_throttle_and_audit(client, app):
    register(client)
    tok = csrf(client)
    client.post("/logout", data={"csrf_token": tok})
    c = app.test_client()
    tok = csrf(c)
    for _ in range(5):
        assert c.post("/login", data={"username": "alice", "password": "wrong password", "csrf_token": tok}).status_code == 401
    assert c.post("/login", data={"username": "alice", "password": PW, "csrf_token": tok}).status_code == 429
    import sqlite3
    acts = [r[0] for r in sqlite3.connect(app.config["DATABASE"]).execute("SELECT action FROM audit")]
    assert acts.count("login_failed") == 5 and "login_throttled" in acts
    assert not any(PW in r[0] for r in sqlite3.connect(app.config["DATABASE"]).execute("SELECT detail FROM audit"))


def test_csrf_required(client):
    logged_in(client)
    assert client.post("/logout").status_code == 400
    assert client.post("/api/sites", json={"name": "x"}).status_code == 400     # no X-CSRF-Token


def test_login_required_and_safe_next(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/audit").status_code == 302
    register(client)
    tok = csrf(client)
    client.post("/logout", data={"csrf_token": tok})
    tok = csrf(client)
    r = client.post("/login?next=//evil.example", data={"username": "alice", "password": PW, "csrf_token": tok})
    assert r.headers["Location"].endswith("/")


def test_security_headers(client):
    r = client.get("/login")
    assert r.headers["X-Frame-Options"] == "DENY" and r.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]


# ---------- API: sites ----------

def test_api_sites_crud_and_validation(client):
    logged_in(client)
    me = api(client, "GET", "/api/me").get_json()
    assert me["username"] == "alice" and me["csrf_token"]
    sites = api(client, "GET", "/api/sites").get_json()
    base = sites[0]
    r = api(client, "POST", "/api/sites", {"name": "Small", "roofs": {"area": [500, 600], "dist": [[10], [20]]},
                                           "params": base["params"]})
    assert r.status_code == 201
    sid = r.get_json()["id"]
    assert api(client, "GET", f"/api/sites/{sid}").get_json()["roofs"]["roof_ids"] == ["R1", "R2"]
    upd = api(client, "PUT", f"/api/sites/{sid}", {"name": "Small 2", "roofs": {"area": [500, 650], "dist": [[10], [20]]},
                                                   "params": base["params"]})
    assert upd.status_code == 200 and upd.get_json()["name"] == "Small 2"
    bad = api(client, "POST", "/api/sites", {"name": "Bad", "roofs": {"area": [-5], "dist": [[10]]}, "params": base["params"]})
    assert bad.status_code == 400 and "area" in bad.get_json()["error"]
    assert api(client, "DELETE", f"/api/sites/{sid}").status_code == 200
    assert api(client, "GET", f"/api/sites/{sid}").status_code == 404


def test_other_users_records_are_404(app):
    a, b = app.test_client(), app.test_client()
    logged_in(a, "alice")
    logged_in(b, "bob")
    sid = api(a, "GET", "/api/sites").get_json()[0]["id"]
    rid = api(a, "POST", "/api/runs", dict(SMALL, site_id=sid)).get_json()["id"]
    for path in (f"/api/sites/{sid}", f"/api/runs/{rid}", f"/api/runs/{rid}/explanations", f"/sites/{sid}", f"/runs/{rid}",
                 f"/designer?site={sid}", f"/runs/new?site={sid}"):
        assert api(b, "GET", path).status_code == 404, path
    assert api(b, "DELETE", f"/api/sites/{sid}").status_code == 404
    assert api(b, "POST", f"/api/runs/{rid}/cancel").status_code == 404
    assert len(api(b, "GET", "/api/runs").get_json()) == 0


# ---------- API: runs ----------

def test_api_run_on_real_engine(client):
    logged_in(client)
    sid = api(client, "GET", "/api/sites").get_json()[0]["id"]
    r = api(client, "POST", "/api/runs", dict(SMALL, site_id=sid))
    assert r.status_code == 202
    run = api(client, "GET", f"/api/runs/{r.get_json()['id']}").get_json()
    assert run["status"] == "done" and len(run["results"]["runs"]) == 2
    res = run["results"]
    assert res["runs"][0]["evaluations"] == 10 * 6 and res["rainfall"].startswith("JPS")
    assert 0 < res["evaluation"]["reliability"] <= 1 and res["evaluation"]["cost_breakdown"]["total"] > 0
    assert api(client, "GET", "/api/runs").get_json()[0]["id"] == run["id"]
    assert api(client, "POST", f"/api/runs/{run['id']}/cancel").status_code == 409     # already done
    assert api(client, "DELETE", f"/api/sites/{sid}").status_code == 409               # site has runs


def test_run_validation_and_synthetic_label(client):
    logged_in(client)
    sid = api(client, "GET", "/api/sites").get_json()[0]["id"]
    bad = dict(SMALL, site_id=sid, ga=dict(SMALL["ga"], pop_size=5000))
    assert api(client, "POST", "/api/runs", bad).status_code == 400
    assert api(client, "POST", "/api/runs", dict(SMALL, site_id=sid, ga=dict(SMALL["ga"], selection="magic"))).status_code == 400
    assert api(client, "POST", "/api/runs", {"seeds": 1}).status_code == 400                       # no site_id
    syn = api(client, "POST", "/api/runs", dict(SMALL, site_id=sid, rainfall={"source": "synthetic", "annual_mm": 2500, "seed": 1}))
    res = api(client, "GET", f"/api/runs/{syn.get_json()['id']}").get_json()["results"]
    assert "SYNTHETIC" in res["rainfall"] and "SYNTHETIC" in res["label"]


def test_background_run_and_cancel(tmp_path):
    app = create_app({"INSTANCE": tmp_path / "bg", "TESTING": True, "RUN_IN_BACKGROUND": True})
    c = app.test_client()
    logged_in(c)
    sid = api(c, "GET", "/api/sites").get_json()[0]["id"]
    long = dict(SMALL, site_id=sid, seeds=10, ga=dict(SMALL["ga"], pop_size=80, generations=1000))
    rid = api(c, "POST", "/api/runs", long).get_json()["id"]
    assert api(c, "POST", "/api/runs", long).status_code == 409                       # one active run per user
    assert api(c, "POST", f"/api/runs/{rid}/cancel").status_code == 200
    for _ in range(100):
        st = api(c, "GET", f"/api/runs/{rid}").get_json()["status"]
        if st not in ("queued", "running"):
            break
        time.sleep(0.2)
    assert st == "cancelled"


# ---------- explanations (fake LLM) ----------

@pytest.fixture()
def fake_llm(monkeypatch):
    from rwh_proto.genai import experiments as X
    from test_genai_pipeline import fake_llm_factory
    fake, calls = fake_llm_factory()
    monkeypatch.setattr(X, "call_llm", fake)
    return calls


def test_api_explain_and_explanations(client, fake_llm):
    logged_in(client)
    sid = api(client, "GET", "/api/sites").get_json()[0]["id"]
    rid = api(client, "POST", "/api/runs", dict(SMALL, site_id=sid)).get_json()["id"]
    r = api(client, "POST", f"/api/runs/{rid}/explain", {"models": ["M1", "M3"]})
    assert r.status_code == 202
    job = api(client, "GET", f"/api/runs/{rid}").get_json()["explain_job"]
    assert job["status"] == "done" and job["progress"] == 1 and job["models"] == ["M1", "M3"]
    assert "template" in job["message"]                                   # fake LAY always falls back
    x = api(client, "GET", f"/api/runs/{rid}/explanations").get_json()
    assert set(x) == {"M1", "M3"} and set(x["M1"]) == {"ENG", "MGR", "LAY"}
    assert x["M1"]["LAY"]["fallback"] is True and x["M1"]["MGR"]["fallback"] is False   # fake LAY invents a number
    assert x["M1"]["MGR"]["numbers"] > 0


def test_explain_needs_finished_run(client):
    logged_in(client)
    assert api(client, "POST", "/api/runs/999/explain", {}).status_code == 404


# ---------- pages ----------

def test_pages_end_to_end(client, fake_llm):
    logged_in(client)
    sid = api(client, "GET", "/api/sites").get_json()[0]["id"]
    tok = csrf(client)
    assert client.get("/").status_code == 200 and b"Case study" in client.get("/").data
    assert client.get("/sites/new").status_code == 200
    site = api(client, "GET", f"/api/sites/{sid}").get_json()
    form = {"csrf_token": tok, "name": "Form site", "site_json": json.dumps({"roofs": site["roofs"], "params": site["params"]})}
    r = client.post("/sites/new", data=form)
    assert r.status_code == 302
    new_id = int(re.search(r"/sites/(\d+)", r.headers["Location"]).group(1))
    assert client.get(f"/sites/{new_id}").status_code == 200
    assert client.post(f"/sites/{new_id}", data=dict(form, name="Form site 2")).status_code == 302
    assert client.post(f"/sites/{new_id}", data=dict(form, site_json="not json")).status_code == 400
    assert client.post(f"/sites/{new_id}/delete", data={"csrf_token": tok}).status_code == 302
    assert client.get(f"/runs/new?site={sid}").status_code == 200
    run_form = {"csrf_token": tok, "target_m3yr": "2000", "seeds": "2", "selection": "rank", "crossover": "one_point",
                "mutation": "creep", "p_crossover": "0.6", "p_mutation": "0.02", "pop_size": "10", "generations": "5",
                "rain_source": "jps2024"}
    r = client.post(f"/runs/new?site={sid}", data=run_form)
    assert r.status_code == 302
    rid = int(r.headers["Location"].rsplit("/", 1)[1])
    page = client.get(f"/runs/{rid}")
    assert page.status_code == 200 and b"Cheapest design found" in page.data and b"<svg" in page.data
    assert client.post(f"/runs/{rid}/explain", data={"csrf_token": tok, "models": "M1"}).status_code == 302
    assert b"Numbers verified" in client.get(f"/runs/{rid}").data or b"xBadge" in client.get(f"/runs/{rid}").data
    assert client.post(f"/runs/{rid}/cancel", data={"csrf_token": tok}).status_code == 409
    assert client.post(f"/runs/new?site={sid}", data=dict(run_form, pop_size="1")).status_code == 400
    audit = client.get("/audit")
    assert audit.status_code == 200 and b"run_create" in audit.data and b"explain" in audit.data


def test_designer_server_mode(client):
    logged_in(client)
    sid = api(client, "GET", "/api/sites").get_json()[0]["id"]
    r = client.get(f"/designer?site={sid}")
    html = r.data.decode()
    assert r.status_code == 200 and "window.RWH_SERVER" in html and "/api/runs" in html
    assert "__SITE_ID__" not in html and "__CSRF__" not in html and "/*__DATA__*/" not in html
    assert client.get("/designer").status_code == 400


def test_execute_matches_engine_directly():
    """A server run uses the same engine and evaluation as the experiments (same seed -> same result)."""
    name, roofs, params = E.default_site()
    snap = {"name": name, "roofs": roofs, "params": params}
    s = E.validate_settings(SMALL)
    a, b = E.execute(snap, s), E.execute(snap, s)
    assert a["runs"] == b["runs"] and a["best"]["seed"] == 100


def test_explain_job_one_at_a_time(client, app):
    logged_in(client)
    sid = api(client, "GET", "/api/sites").get_json()[0]["id"]
    rid = api(client, "POST", "/api/runs", dict(SMALL, site_id=sid)).get_json()["id"]
    import sqlite3
    con = sqlite3.connect(app.config["DATABASE"])
    uid = con.execute("SELECT id FROM users").fetchone()[0]
    con.execute("INSERT INTO explain_jobs (run_id, user_id, models, personas, status, created) VALUES (?, ?, '[\"M1\"]', '[]', 'running', 'now')", (rid, uid))
    con.commit()
    assert api(client, "POST", f"/api/runs/{rid}/explain", {}).status_code == 409
    page = client.get(f"/runs/{rid}").data
    assert b"written in the background" in page and b"pollJob" in page


def test_exports_and_presets(app):
    a, b = app.test_client(), app.test_client()
    logged_in(a, "alice")
    logged_in(b, "bob")
    sid = api(a, "GET", "/api/sites").get_json()[0]["id"]
    rid = api(a, "POST", "/api/runs", dict(SMALL, site_id=sid)).get_json()["id"]
    c = a.get(f"/runs/{rid}/export.csv")
    text = c.data.decode()
    assert c.status_code == 200 and c.mimetype == "text/csv" and "attachment" in c.headers["Content-Disposition"]
    assert "illustrative prices" in text and "seed,feasible,cost_rm" in text
    assert [ln.split(",")[0] for ln in text.splitlines() if ln[:3].isdigit()] == ["100", "101"]   # one row per seed
    j = a.get(f"/runs/{rid}/export.json")
    body = json.loads(j.data)
    assert j.status_code == 200 and body["results"]["best_seed"] == 100 and "explanations" in body
    assert b.get(f"/runs/{rid}/export.csv").status_code == 404 and b.get(f"/runs/{rid}/export.json").status_code == 404
    form = a.get(f"/runs/new?site={sid}").data.decode()
    assert form.count('class="preset"') == 3 and "50% of this site" in form
    assert b"export" in a.get("/audit").data


def test_design_visual_matches_engine(app):
    a, b = app.test_client(), app.test_client()
    logged_in(a, "alice")
    logged_in(b, "bob")
    sid = api(a, "GET", "/api/sites").get_json()[0]["id"]
    rid = api(a, "POST", "/api/runs", dict(SMALL, site_id=sid)).get_json()["id"]
    run = api(a, "GET", f"/api/runs/{rid}").get_json()
    v = api(a, "GET", f"/api/runs/{rid}/visual").get_json()
    e = run["results"]["evaluation"]
    years = len(v["rain"]) / 365.0
    assert len(v["dates"]) == len(v["rain"]) and len(v["roofs"]) == 8 and len(v["tanks"]) == 3
    assert v["dist_table"] == run["site_snapshot"]["roofs"]["dist"]                 # 3D view sketches positions from it
    supply = sum(sum(t["supply"]) for t in v["tanks"]) / years
    overflow = sum(sum(t["overflow"]) for t in v["tanks"]) / years
    assert abs(supply - e["supply_m3yr"]) < 0.5 and abs(overflow - e["overflow_m3yr"]) < 0.5   # same balance as the GA
    assert v["balance_error"] < 1e-9
    built = [t for t in v["tanks"] if t["built"]]
    assert built and all(max(t["storage"]) <= t["volume"] + 1e-9 for t in built)
    assert all(r["connected"] == (r["tank"] is not None) or not r["connected"] for r in v["roofs"])
    assert "not to scale" in v["note"]
    page = a.get(f"/runs/{rid}").data
    assert b'id="siteViz"' in page and b"window.RWH_VIS" in page and b"siteviz.js" in page
    assert b.get(f"/api/runs/{rid}/visual").status_code == 404


def test_report_page_numbers_come_from_the_run(app, fake_llm):
    """The report (HTML the PDF prints) shows the run's own numbers and sums the engine's daily balance correctly."""
    from rwh_server import report as R
    a, b = app.test_client(), app.test_client()
    logged_in(a, "alice")
    logged_in(b, "bob")
    sid = api(a, "GET", "/api/sites").get_json()[0]["id"]
    rid = api(a, "POST", "/api/runs", dict(SMALL, site_id=sid)).get_json()["id"]
    api(a, "POST", f"/api/runs/{rid}/explain", {"models": ["M1"]})
    run = api(a, "GET", f"/api/runs/{rid}").get_json()
    v = api(a, "GET", f"/api/runs/{rid}/visual").get_json()
    e = run["results"]["evaluation"]
    page = a.get(f"/runs/{rid}/report.html").get_data(as_text=True)
    assert f"RM{e['cost_breakdown']['total']:,.0f}" in page and f"{e['supply_m3yr']:,.0f}" in page
    assert run["results"]["label"] in page and "not proven optimal" in page and "Explanation by" in page
    rows = R.monthly(v)
    assert len(rows) == 12 and sum(m["days"] for m in rows) == len(v["rain"])
    years = len(v["rain"]) / 365.0
    assert sum(m["supply"] for m in rows) / years == pytest.approx(e["supply_m3yr"], rel=1e-3)
    assert "run_report_pdf" not in page and f"/runs/{rid}/report.pdf" in a.get(f"/runs/{rid}").get_data(as_text=True)
    assert b.get(f"/runs/{rid}/report.html").status_code == 404 and b.get(f"/runs/{rid}/report.pdf").status_code == 404


def test_report_pdf(app):
    """Prints the report with headless Chrome; skipped when no browser can be launched on this machine."""
    from rwh_server import report as R
    try:
        R.html_to_pdf("<html><body><script>window.__reportReady = true</script></body></html>", 0, "test")
    except Exception as ex:                                   # noqa: BLE001
        pytest.skip(f"no browser for PDF printing: {ex}")
    a = app.test_client()
    logged_in(a, "alice")
    sid = api(a, "GET", "/api/sites").get_json()[0]["id"]
    rid = api(a, "POST", "/api/runs", dict(SMALL, site_id=sid)).get_json()["id"]
    r = a.get(f"/runs/{rid}/report.pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data[:5] == b"%PDF-"
    assert "attachment" in r.headers["Content-Disposition"] and len(r.data) > 20000
    assert b"pdf" in a.get("/audit").data


# ---------- checked chat (fake LLM) ----------

@pytest.fixture()
def fake_chat(monkeypatch):
    """Fake model for chat: answers from the fact sheet in the prompt; invents numbers on cue words."""
    from rwh_proto.genai import experiments as X
    calls = []

    def fake(system, user, mcfg, gen):
        calls.append(user)
        if "BOOM" in user:
            raise RuntimeError("429 quota exceeded per day")
        fs = json.loads(user.split("FACT SHEET:\n", 1)[1].split("\n\n", 1)[0])
        q = user.split("USER QUESTION:\n", 1)[1].split("\n\n", 1)[0].lower()
        retry = "previous answer failed" in user
        if "payback" in q:
            text = "It pays back in 4 years."                              # invented twice -> safe reply
        elif "retry" in q and not retry:
            text = f"It costs {fs['cost']['total_rm']}, about 7% less than a typical design."   # invented once
        elif "wrong" in q:
            unused = fs["design"]["unconnected_roofs"][0]
            tank = fs["design"]["tanks"][0]["site"]
            text = f"Roof {unused} drains to {tank}."                       # wrong pairing twice -> safe reply
        else:
            text = f"The design costs {fs['cost']['total_rm']} (illustrative prices)."
        return {"text": text, "tokens_in": 10, "tokens_out": 10, "tokens_thinking": 0, "finish_reason": "STOP",
                "model_id": mcfg["id"], "provider": "fake", "temperature": 0.2, "seconds": 0.0, "cost": 0.0,
                "prompt_hash": "x", "called_at": "now", "rate_limit_retries": []}
    monkeypatch.setattr(X, "call_llm", fake)
    return calls


def test_chat_answers_are_checked(app, fake_chat):
    a, b = app.test_client(), app.test_client()
    logged_in(a, "alice")
    logged_in(b, "bob")
    sid = api(a, "GET", "/api/sites").get_json()[0]["id"]
    rid = api(a, "POST", "/api/runs", dict(SMALL, site_id=sid)).get_json()["id"]
    cost = f"RM{api(a, 'GET', f'/api/runs/{rid}').get_json()['results']['evaluation']['cost_breakdown']['total']:,.0f}"
    ask = lambda q, m=None: api(a, "POST", f"/api/runs/{rid}/chat", {"message": q, "model": m})

    r = ask("What does it cost?").get_json()["messages"]
    assert [m["role"] for m in r] == ["user", "assistant"]
    assert cost in r[1]["text"] and cost in r[1]["matched"] and not r[1]["fallback"] and r[1]["model"] == "M2"
    r = ask("retry please", "M3").get_json()["messages"][1]                       # passes on the second attempt
    assert not r["fallback"] and r["attempts"] == 2 and r["model"] == "M3" and "7%" not in r["text"]
    for q in ("What is the payback?", "Is the wrong roof connected?"):            # never passes -> safe reply
        r = ask(q).get_json()["messages"][1]
        assert r["fallback"] and r["source"] == "safe reply" and not any(ch.isdigit() for ch in r["text"])
    r = ask("BOOM").get_json()["messages"][1]
    assert r["fallback"] and r["api_failed"] and r["source"] == "unreachable"
    assert "CONVERSATION SO FAR" in fake_chat[-1] and "What does it cost?" in fake_chat[-1]   # history is passed
    hist = api(a, "GET", f"/api/runs/{rid}/chat").get_json()["messages"]
    assert len(hist) == 10
    assert ask("   ").status_code == 400 and ask("x" * 501).status_code == 400
    assert api(b, "GET", f"/api/runs/{rid}/chat").status_code == 404
    assert api(b, "POST", f"/api/runs/{rid}/chat", {"message": "hi"}).status_code == 404
    assert api(a, "DELETE", f"/api/runs/{rid}/chat").get_json()["messages"] == []    # hidden, still logged
    import sqlite3
    assert sqlite3.connect(app.config["DATABASE"]).execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0] == 10
    assert b"chat" in a.get("/audit").data and b'id="chatbot"' in a.get(f"/runs/{rid}").data


def test_chat_daily_limit(app, fake_chat, monkeypatch):
    a = app.test_client()
    logged_in(a, "alice")
    sid = api(a, "GET", "/api/sites").get_json()[0]["id"]
    rid = api(a, "POST", "/api/runs", dict(SMALL, site_id=sid)).get_json()["id"]
    real = E.chat_settings()
    monkeypatch.setattr(E, "chat_settings", lambda: dict(real, max_messages_per_day=2))
    assert api(a, "POST", f"/api/runs/{rid}/chat", {"message": "cost?"}).status_code == 200
    assert api(a, "POST", f"/api/runs/{rid}/chat", {"message": "cost?"}).status_code == 200
    r = api(a, "POST", f"/api/runs/{rid}/chat", {"message": "cost?"})
    assert r.status_code == 429 and "limit" in r.get_json()["error"]


def test_dashboard_widgets_and_about(app):
    a, b = app.test_client(), app.test_client()
    logged_in(a, "alice")
    logged_in(b, "bob")
    sid = api(a, "GET", "/api/sites").get_json()[0]["id"]
    rid = api(a, "POST", "/api/runs", dict(SMALL, site_id=sid)).get_json()["id"]
    run = api(a, "GET", f"/api/runs/{rid}").get_json()
    ev = run["results"]["evaluation"]
    page = a.get("/").get_data(as_text=True)
    assert f"RM{ev['cost_breakdown']['total']:,.0f}" in page            # best cost comes from the run
    assert f"{ev['supply_m3yr']:,.0f}" in page and f"{round(ev['reliability'] * 100)}%" in page
    assert f'href="/runs/{rid}/report.pdf"' in page and 'class="mini3d"' in page
    assert "Run started" in page                                          # activity feed from the audit log
    import csv
    with open(ROOT / "data" / "clean" / "rain_daily_2024.csv", encoding="utf-8") as f:
        total = sum(float(r["rain_mm"]) for r in csv.DictReader(f))
    assert f"<b>{total:,.0f}</b> mm" in page                              # rainfall widget = the data file
    other = b.get("/").get_data(as_text=True)                             # bob sees none of alice's runs
    assert f'href="/runs/{rid}"' not in other and "No runs yet" in other
    for c in (a, app.test_client()):                                      # About is public
        r = c.get("/about")
        assert r.status_code == 200 and b"Limits, honestly" in r.data and f"{total:,.0f}".encode() in r.data


def test_msma_sheet_numbers_come_from_the_engine(app):
    """MSMA reference sheet: public, demand = engine's msma_demand_m3d, rainfall facts = the data file, DID links."""
    import csv
    from rwh_proto.inputs import msma_demand_m3d
    from rwh_server import report as R
    _, roofs, params = E.default_site()
    r = app.test_client().get("/reference/msma")                          # no sign-in needed
    page = r.get_data(as_text=True)
    assert r.status_code == 200
    d = msma_demand_m3d(**params["demand"])
    assert f"Demand = <b>{d:,.1f} m³/day</b>" in page and f"{d * 365:,.1f} m³/yr" in page
    with open(ROOT / "data" / "clean" / "rain_daily_2024.csv", encoding="utf-8") as f:
        rain = [(row["date"], float(row["rain_mm"])) for row in csv.DictReader(f)]
    date, mm = max(rain, key=lambda t: t[1])
    k = max(range(len(roofs["area"])), key=lambda i: roofs["area"][i])
    q = roofs["area"][k] * params["runoff"] * (mm - params["first_flush_mm"]) / 1000
    assert date in page and f"<b>{q:,.1f} m³</b>" in page
    assert R.MSMA_PAGE in page and R.MSMA_PDF in page and R.MSMA_ISBN in page
    assert b"msma.pdf" in app.test_client().get("/about").data


def test_msma_sheet_pdf(app):
    from rwh_server import report as R
    try:
        R.html_to_pdf("<html><body><script>window.__reportReady = true</script></body></html>", None, "", footer="t")
    except Exception as ex:                                   # noqa: BLE001
        pytest.skip(f"no browser for PDF printing: {ex}")
    a = app.test_client()
    logged_in(a, "alice")
    r = a.get("/reference/msma.pdf")
    assert r.status_code == 200 and r.data[:5] == b"%PDF-" and "attachment" in r.headers["Content-Disposition"]
    assert b"export" in a.get("/audit").data and b"msma" in a.get("/audit").data
    assert app.test_client().get("/reference/msma.pdf").status_code == 200   # public as well
