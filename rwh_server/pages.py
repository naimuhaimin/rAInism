"""HTML pages (docs/USER_SYSTEM.md section 6). Forms post with a CSRF token; data is filtered per user."""
from __future__ import annotations

import calendar
import json
from functools import lru_cache

from flask import Blueprint, Response, abort, current_app, flash, g, redirect, render_template, request, url_for
from markupsafe import Markup

from experiments import ROOT

from . import api as A
from . import engine_bridge as E
from .db import get_db
from .security import csrf_token, login_required, owned

bp = Blueprint("pages", __name__)
LABELS = {"rank": "Rank", "roulette": "Roulette wheel", "tournament": "Tournament", "one_point": "One-point",
          "two_point": "Two-point", "block_uniform": "Block uniform", "random_reset": "Random reset", "creep": "Creep",
          "block_swap": "Block swap"}


ACTIVITY = {"login": ("Signed in", "key"), "logout": ("Signed out", "door"), "register": ("Account created", "star"),
            "site_create": ("Site added", "site"), "site_update": ("Site edited", "site"), "site_delete": ("Site deleted", "site"),
            "run_create": ("Run started", "run"), "run_cancel": ("Run cancelled", "run"), "explain_request": ("Explanation requested", "ai"),
            "chat": ("Asked the design assistant", "ai"), "chat_clear": ("New assistant conversation", "ai"),
            "export": ("Downloaded results", "down"), "login_failed": ("Failed sign-in", "warn"), "login_throttled": ("Sign-in blocked", "warn")}


def ago(iso: str) -> str:
    import datetime as dt
    try:
        s = (dt.datetime.now() - dt.datetime.fromisoformat(iso)).total_seconds()
    except (TypeError, ValueError):
        return ""
    for unit, n in (("day", 86400), ("hour", 3600), ("min", 60)):
        if s >= n:
            k = int(s // n)
            return f"{k} {unit}{'s' if k > 1 and unit != 'min' else ''} ago"
    return "just now"


@lru_cache(maxsize=1)
def rainfall_months() -> dict:
    """Monthly totals of the real JPS 2024 daily series (data/clean/rain_daily_2024.csv) for the dashboard widget."""
    import csv
    months: dict = {}
    with open(ROOT / "data" / "clean" / "rain_daily_2024.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            m = months.setdefault(r["date"][:7], {"mm": 0.0, "wet": 0})
            m["mm"] += float(r["rain_mm"])
            m["wet"] += float(r["rain_mm"]) > 1.0
    rows = [{"key": k, "label": "JFMAMJJASOND"[int(k[5:]) - 1], "name": calendar.month_abbr[int(k[5:])],
             "mm": v["mm"], "wet": v["wet"]} for k, v in sorted(months.items())]
    top = max(r["mm"] for r in rows) or 1
    for r in rows:
        r["h"] = r["mm"] / top
    wettest = max(rows, key=lambda r: r["mm"])
    return {"months": rows, "total": sum(r["mm"] for r in rows), "wettest": wettest,
            "wet_days": sum(r["wet"] for r in rows)}


@bp.route("/about")
def about():
    """Public page: what the system does, the data behind it, and its limits."""
    _, roofs, params = E.default_site()
    return render_template("about.html", rain=rainfall_months(), n_roofs=len(roofs["roof_ids"]),
                           n_tanks=len(roofs["tank_ids"]), prices=params["prices"], models=E.model_choices())


def _msma_html() -> str:
    from . import report as R
    _, roofs, params = E.default_site()
    f = R.msma_facts(params, roofs["area"], roofs["roof_ids"], ROOT / "data" / "clean" / "rain_daily_2024.csv")
    return render_template("msma_sheet.html", f=f, build=current_app.jinja_env.globals.get("build", ""))


@bp.get("/reference/msma")
def msma_sheet():
    """MSMA reference sheet as a web page (public): the MSMA values the system uses, with DID's official link."""
    return _msma_html()


@lru_cache(maxsize=2)
def _msma_pdf(html: str) -> bytes:
    from . import report as R
    return R.html_to_pdf(html, None, "", footer="rAInism · MSMA reference sheet · values used by the system")


@bp.get("/reference/msma.pdf")
def msma_sheet_pdf():
    """The same sheet as a downloadable PDF (made once per content, then cached)."""
    if current_app.config["PDF_MODE"] == "print":          # hosted: the browser prints the sheet page
        return redirect(url_for("pages.msma_sheet", print=1))
    try:
        pdf = _msma_pdf(_msma_html())
    except RuntimeError as ex:
        abort(503, description=f"The PDF could not be made on this computer ({ex}).")
    if g.get("user"):
        from .security import audit
        audit("export", "msma reference sheet pdf")
    return Response(pdf, mimetype="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=rainism_MSMA_reference_sheet.pdf"})


@bp.route("/")
@login_required
def dashboard():
    import datetime as dt
    db = get_db()
    uid = g.user["id"]
    sites = [A.site_public(dict(r)) for r in db.execute("SELECT * FROM sites WHERE user_id = ? ORDER BY id", (uid,))]
    for s in sites:
        r = s["roofs"]
        s["model"] = json.dumps({k: r[k] for k in ("area", "dist")})
        s["total_area"] = sum(r["area"])
        s["n_runs"] = db.execute("SELECT COUNT(*) FROM runs WHERE site_id = ? AND user_id = ?", (s["id"], uid)).fetchone()[0]
    runs = [A.run_public(dict(r)) for r in db.execute("SELECT * FROM runs WHERE user_id = ? ORDER BY id DESC LIMIT 50", (uid,))]
    for r in runs:
        r.pop("site_snapshot", None)
        ev = (r.get("results") or {}).get("evaluation")
        r["best"] = None if not ev else {"cost": ev["cost_breakdown"]["total"], "supply": ev["supply_m3yr"],
                                         "reliability": ev["reliability"], "overflow": ev["overflow_share"],
                                         "feasible": r["results"].get("feasible", 0) > 0}
        r["ago"] = ago(r.get("finished") or r["created"])
    names = {s["id"]: s["name"] for s in sites}
    done = [r for r in runs if r["status"] == "done"]
    feas = [r for r in done if r["best"] and r["best"]["feasible"]]
    cheapest = min(feas, key=lambda r: r["best"]["cost"]) if feas else None
    count = lambda sql: db.execute(sql, (uid,)).fetchone()[0]
    stats = {"sites": len(sites), "runs": len(runs), "done": len(done),
             "active": sum(r["status"] in ("queued", "running") for r in runs), "cheapest": cheapest,
             "explanations": count("SELECT COUNT(*) FROM explanations WHERE user_id = ?"),
             "questions": count("SELECT COUNT(*) FROM chat_messages WHERE user_id = ? AND role = 'user'")}
    activity = [{"what": ACTIVITY.get(a["action"], (a["action"].replace("_", " ").capitalize(), "dot"))[0],
                 "icon": ACTIVITY.get(a["action"], ("", "dot"))[1], "detail": a["detail"], "ago": ago(a["at"])}
                for a in db.execute("SELECT action, detail, at FROM audit WHERE user_id = ? ORDER BY id DESC LIMIT 7", (uid,))]
    h = dt.datetime.now().hour
    greeting = "Good morning" if h < 12 else "Good afternoon" if h < 18 else "Good evening"
    return render_template("dashboard.html", sites=sites, runs=runs, names=names, stats=stats, activity=activity,
                           rain=rainfall_months(), greeting=greeting)


def _site_from_form():
    try:
        data = json.loads(request.form.get("site_json", "{}"))
    except json.JSONDecodeError:
        abort(400, description="site data is not valid JSON")
    return request.form.get("name", ""), data.get("roofs") or {}, data.get("params") or {}


@bp.route("/sites/new", methods=["GET", "POST"])
@login_required
def site_new():
    if request.method == "POST":
        try:
            sid = A.create_site(*_site_from_form())
        except E.InputError as e:
            flash(str(e), "error")
            name, roofs, params = _site_from_form()
            return render_template("site_form.html", site={"id": None, "name": name, "roofs": roofs, "params": params}), 400
        flash("Site saved.", "ok")
        return redirect(url_for("pages.site_edit", site_id=sid))
    name, roofs, params = E.default_site()
    return render_template("site_form.html", site={"id": None, "name": "New site (copy of the case study)",
                                                   "roofs": roofs, "params": params})


@bp.route("/sites/<int:site_id>", methods=["GET", "POST"])
@login_required
def site_edit(site_id):
    site = A.site_public(owned("sites", site_id))
    if request.method == "POST":
        try:
            A.update_site(site_id, *_site_from_form())
            flash("Site saved.", "ok")
            return redirect(url_for("pages.site_edit", site_id=site_id))
        except E.InputError as e:
            flash(str(e), "error")
            return render_template("site_form.html", site=site), 400
    return render_template("site_form.html", site=site)


@bp.post("/sites/<int:site_id>/delete")
@login_required
def site_delete(site_id):
    A.delete_site(site_id)
    flash("Site deleted.", "ok")
    return redirect(url_for("pages.dashboard"))


@bp.route("/runs/new", methods=["GET", "POST"])
@login_required
def run_new():
    site_id = request.values.get("site", type=int)
    if site_id is None:
        abort(400, description="choose a site")
    site = A.site_public(owned("sites", site_id))
    d = E.default_run_settings()
    from rwh_proto.inputs import msma_demand_m3d
    annual = msma_demand_m3d(**site["params"]["demand"]) * 365
    d["presets"] = [{"label": f"Knee of the case study ({d['target_m3yr']:,.0f})", "value": round(d["target_m3yr"])},
                    {"label": f"50% of this site's demand ({0.5 * annual:,.0f})", "value": round(0.5 * annual)},
                    {"label": f"75% of this site's demand ({0.75 * annual:,.0f})", "value": round(0.75 * annual)}]
    d["annual_demand"] = annual
    if request.method == "POST":
        f = request.form
        settings = {"target_m3yr": f.get("target_m3yr"), "seeds": f.get("seeds"),
                    "ga": {k: f.get(k) for k in ("selection", "crossover", "mutation", "p_crossover", "p_mutation",
                                                  "pop_size", "generations")},
                    "rainfall": ({"source": "synthetic", "annual_mm": f.get("annual_mm"), "seed": f.get("rain_seed")}
                                 if f.get("rain_source") == "synthetic" else {"source": "jps2024"})}
        try:
            rid = A.create_run(site_id, settings)
        except E.InputError as e:
            flash(str(e), "error")
            return render_template("run_form.html", site=site, d=d, labels=LABELS, form=f), 400
        return redirect(url_for("pages.run_view", run_id=rid))
    return render_template("run_form.html", site=site, d=d, labels=LABELS, form={})


@bp.route("/runs/<int:run_id>")
@login_required
def run_view(run_id):
    run = A.run_public(owned("runs", run_id))
    svg = vis = None
    if run["status"] == "done":
        vis = E.design_visual(run)
        snap = run["site_snapshot"]
        svg = Markup(E.tank_layout_svg(run["results"]["best"]["chromosome"], snap["roofs"],
                                       snap["params"]["prices"]["vol_table_m3"]))
    return render_template("run.html", run=run, svg=svg, vis=vis, labels=LABELS, models=E.model_choices(), chat=E.chat_settings(),
                           expl=A.latest_explanations(run_id), job=A.latest_job(run_id))


@bp.get("/runs/<int:run_id>/export.csv")
@login_required
def run_export_csv(run_id):
    """Per-seed results of a finished run, with the settings and the honesty label as comment lines."""
    import csv
    import io
    run = A.run_public(owned("runs", run_id))
    if run["status"] != "done":
        abort(409, description="Only a finished run can be exported.")
    s, res = run["settings"], run["results"]
    buf = io.StringIO()
    buf.write(f"# rAInism run {run_id}: site '{run['site_snapshot']['name']}'; {res['label']}\n")
    buf.write(f"# target {s['target_m3yr']:g} m3/yr; GA {json.dumps(s['ga'])}; rainfall: {res['rainfall']}\n")
    buf.write(f"# best design (seed {res['best_seed']}): cost RM{res['evaluation']['cost']:.0f}, supply "
              f"{res['evaluation']['supply_m3yr']:.1f} m3/yr, reliability {res['evaluation']['reliability']:.4f}, "
              f"overflow {res['evaluation']['overflow_m3yr']:.1f} m3/yr ({res['evaluation']['overflow_share']:.4f} of inflow)\n")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["seed", "feasible", "cost_rm", "supply_m3yr", "evaluations", "optimal_generation", "chromosome"])
    for r in res["runs"]:
        w.writerow([r["seed"], r["feasible"], f"{r['cost']:.2f}" if r["feasible"] else "", f"{r['supply']:.3f}",
                    r["evaluations"], r["optimal_generation"], " ".join(map(str, r["chromosome"]))])
    from .security import audit
    audit("export", f"run {run_id} csv")
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=rainism_run_{run_id}.csv"})


@bp.get("/runs/<int:run_id>/export.json")
@login_required
def run_export_json(run_id):
    """Everything about a run: settings, site snapshot, results and the latest explanations."""
    run = A.run_public(owned("runs", run_id))
    if run["status"] != "done":
        abort(409, description="Only a finished run can be exported.")
    from .security import audit
    audit("export", f"run {run_id} json")
    body = dict(run, explanations=A.latest_explanations(run_id), exported=__import__("rwh_server.db", fromlist=["now"]).now())
    return Response(json.dumps(body, indent=2, ensure_ascii=False), mimetype="application/json",
                    headers={"Content-Disposition": f"attachment; filename=rainism_run_{run_id}.json"})


@bp.get("/runs/<int:run_id>/report.pdf")
@login_required
def run_report_pdf(run_id):
    """Design report of a finished run as a PDF (website look; see rwh_server/report.py)."""
    from . import report as R
    from .security import audit
    run = A.run_public(owned("runs", run_id))
    if run["status"] != "done":
        abort(409, description="Only a finished run has a report.")
    if current_app.config["PDF_MODE"] == "print":          # hosted: the browser prints the report page
        return redirect(url_for("pages.run_report_html", run_id=run_id, print=1))
    html = R.report_html(run, E.design_visual(run), A.latest_explanations(run_id), E.model_choices(), LABELS)
    try:
        pdf = R.html_to_pdf(html, run_id, run["results"]["label"])
    except RuntimeError as ex:
        abort(503, description=f"The PDF could not be made on this computer ({ex}).")
    audit("export", f"run {run_id} pdf")
    return Response(pdf, mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=rainism_run_{run_id}_report.pdf"})


@bp.get("/runs/<int:run_id>/report.html")
@login_required
def run_report_html(run_id):
    """The same report as a web page (what the PDF prints), for a quick look in the browser."""
    from . import report as R
    run = A.run_public(owned("runs", run_id))
    if run["status"] != "done":
        abort(409, description="Only a finished run has a report.")
    return R.report_html(run, E.design_visual(run), A.latest_explanations(run_id), E.model_choices(), LABELS)


@bp.post("/runs/<int:run_id>/cancel")
@login_required
def run_cancel(run_id):
    A.cancel_run(run_id)
    flash("Cancelling the run.", "ok")
    return redirect(url_for("pages.run_view", run_id=run_id))


@bp.post("/runs/<int:run_id>/explain")
@login_required
def run_explain(run_id):
    A.explain_run(run_id, request.form.getlist("models"), None)
    return redirect(url_for("pages.run_view", run_id=run_id) + "#explanations")


@bp.route("/audit")
@login_required
def audit_log():
    rows = get_db().execute("SELECT action, detail, ip, at FROM audit WHERE user_id = ? ORDER BY id DESC LIMIT 200",
                            (g.user["id"],)).fetchall()
    return render_template("audit.html", rows=rows)


@bp.route("/designer")
@login_required
def designer():
    """The rwh_ui designer page in SERVER MODE: same page and engine.js; 'Run' posts the inputs to /api/runs."""
    site_id = request.args.get("site", type=int)
    if site_id is None:
        abort(400, description="choose a site")
    site = A.site_public(owned("sites", site_id))
    d = E.default_run_settings()
    from rwh_proto.inputs import load_rainfall
    rain = load_rainfall(ROOT / "data" / "clean" / "rain_daily_2024.csv")
    r, p = site["roofs"], site["params"]
    data = {"honesty": "All results: assumed site layout, illustrative prices, real JPS 2024 rainfall (one year). "
                       "Server mode: runs execute on the server (Python engine) and are saved to your account.",
            "rain": {"label": "JPS 2024, Sg. Klang di Taman Sri Muda (real, cleaned)", "values": [round(float(v), 1) for v in rain]},
            "defaults": {"site": {"area": r["area"], "dist": r["dist"], "roofIds": r["roof_ids"], "tankIds": r["tank_ids"]},
                         "runoff": p["runoff"], "firstFlushMm": p["first_flush_mm"],
                         "demand": {"workers": p["demand"]["workers"], "flushesPerWorkerDay": p["demand"]["flushes_per_worker_day"],
                                    "litresPerFlush": p["demand"]["litres_per_flush"],
                                    "gardenMinutesPerDay": p["demand"]["garden_minutes_per_day"],
                                    "gardenLitresPerMinute": p["demand"]["garden_litres_per_minute"]},
                         "prices": {"volumes": p["prices"]["vol_table_m3"], "pricePerM3": p["prices"]["price_per_m3"],
                                    "cPipe": p["prices"]["c_pipe"], "cConn": p["prices"]["c_conn"]},
                         "target": round(d["target_m3yr"]), "budget": p["budget_rm"], "runs": d["seeds"],
                         "targetNote": d["_notes"]["target"],
                         "ga": {"selection": d["ga"]["selection"], "crossover": d["ga"]["crossover"],
                                "mutation": d["ga"]["mutation"], "pCrossover": d["ga"]["p_crossover"],
                                "pMutation": d["ga"]["p_mutation"], "popSize": d["ga"]["pop_size"],
                                "generations": d["ga"]["generations"]},
                         "gaNote": f"Defaults = {d['_notes']['ga']}. In server mode the run executes in Python on the "
                                   "server with JPS 2024 rainfall and is saved to your account."},
            "best": None, "explanations": None, "cases": []}
    html = (ROOT / "rwh_ui" / "template.html").read_text(encoding="utf-8")
    engine = (ROOT / "rwh_ui" / "engine.js").read_text(encoding="utf-8")
    server_js = SERVER_JS.replace("__SITE_ID__", str(site_id)).replace("__CSRF__", csrf_token())
    html = html.replace("<script>/*__ENGINE__*/</script>", f"<script>{server_js}</script><script>{engine}</script>")
    html = html.replace("/*__DATA__*/", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))
    html = html.replace("<body>", "<body><canvas id=\"rain\" data-intensity=\"soft\" aria-hidden=\"true\"></canvas>"
                        "<nav class=\"srvnav\"><a href=\"/\">&larr; Back to my sites and runs</a></nav>", 1)
    html = html.replace("</head>", DESIGNER_RAIN_CSS + "</head>", 1)
    html = html.replace("</body>", f"<script src=\"{url_for('static', filename='rain.js')}\"></script></body>", 1)
    return html


DESIGNER_RAIN_CSS = """<style>
  body { background:linear-gradient(180deg, #0B2A5B 0%, #123D7A 45%, #1B5AA6 100%) fixed; min-height:100vh; }
  #rain { position:fixed; inset:0; width:100vw; height:100vh; z-index:0; display:block; cursor:crosshair; }
  header, .srvnav { position:relative; z-index:3; }
  .srvnav { padding:8px 24px; background:#fff; border-bottom:1px solid #D3D1C7; font-size:13px; }
  .srvnav a { color:#534AB7; text-decoration:none; }
  main { position:relative; z-index:1; pointer-events:none; }
  main > div > * , main > div { pointer-events:auto; }
  main > div { position:relative; z-index:2; }
  .card, .tile { box-shadow:0 10px 30px rgba(4, 20, 50, .35); }
</style>
"""


SERVER_JS = """
window.RWH_SERVER = {
  run: async function (p) {
    const $ = (id) => document.getElementById(id);
    if ($("rainSrc") && $("rainSrc").value !== "jps") { $("status").textContent = "Server mode uses the JPS 2024 series; uploaded rainfall is not sent."; }
    const site = { roof_ids: Array.from({length: p.s.area.length}, (_, i) => "R" + (i + 1)),
                   tank_ids: Array.from({length: p.s.dist[0].length}, (_, j) => "T" + (j + 1)),
                   area: p.s.area, dist: p.s.dist };
    const params = { demand: { workers: +$("workers").value, flushes_per_worker_day: +$("flushes").value,
                               litres_per_flush: +$("lpf").value, garden_minutes_per_day: +$("gmin").value,
                               garden_litres_per_minute: +$("glpm").value },
                     runoff: p.s.runoff, first_flush_mm: p.s.firstFlushMm, budget_rm: p.s.budget,
                     prices: { vol_table_m3: p.cat.volumes, price_per_m3: p.cat.pricePerM3, c_pipe: p.cat.cPipe, c_conn: p.cat.cConn } };
    const body = { site_id: __SITE_ID__, target_m3yr: p.target, seeds: p.runs, rainfall: { source: "jps2024" },
                   ga: { selection: p.cfg.selection, crossover: p.cfg.crossover, mutation: p.cfg.mutation,
                         p_crossover: p.cfg.pCrossover, p_mutation: p.cfg.pMutation, pop_size: p.cfg.popSize,
                         generations: p.cfg.generations },
                   inputs: { roofs: site, params: params } };
    $("status").textContent = "Sending the run to the server...";
    const r = await fetch("/api/runs", { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": "__CSRF__" },
                                         body: JSON.stringify(body), credentials: "same-origin" });
    const j = await r.json();
    if (!r.ok) { $("status").textContent = "Server refused the run: " + (j.error || r.status); return; }
    window.location.href = j.url;
  }
};
"""
