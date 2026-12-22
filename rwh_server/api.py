"""JSON API (docs/USER_SYSTEM.md section 7). Every route needs a login; POST/PUT/DELETE need X-CSRF-Token;
every query is filtered by the current user (another user's id -> 404)."""
from __future__ import annotations

import datetime as dt
import json
import threading

from flask import Blueprint, abort, current_app, g, jsonify, request

from . import engine_bridge as E
from .db import get_db, loads, now
from .security import audit, csrf_token, login_required, owned

bp = Blueprint("api", __name__, url_prefix="/api")
PERSONAS = ["ENG", "MGR", "LAY"]


# ---------- shared helpers (also used by the pages) ----------

def site_public(row: dict) -> dict:
    d = loads(row, "roofs", "params")
    d.pop("user_id", None)
    return d


def run_public(row: dict, full: bool = True) -> dict:
    d = loads(row, "site_snapshot", "settings", "results")
    d.pop("user_id", None)
    if not full:
        d.pop("site_snapshot", None)
        if d.get("results"):
            r = d["results"]
            d["results"] = {k: r.get(k) for k in ("spread", "feasible", "best_seed", "target_m3yr", "label")}
    return d


def create_site(name, roofs, params) -> int:
    name, roofs, params = E.validate_site(name, roofs, params)
    db = get_db()
    cur = db.execute("INSERT INTO sites (user_id, name, roofs, params, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
                     (g.user["id"], name, json.dumps(roofs), json.dumps(params), now(), now()))
    db.commit()
    audit("site_create", f"site {cur.lastrowid} '{name}'")
    return cur.lastrowid


def update_site(site_id, name, roofs, params) -> None:
    owned("sites", site_id)
    name, roofs, params = E.validate_site(name, roofs, params)
    db = get_db()
    db.execute("UPDATE sites SET name = ?, roofs = ?, params = ?, updated = ? WHERE id = ? AND user_id = ?",
               (name, json.dumps(roofs), json.dumps(params), now(), site_id, g.user["id"]))
    db.commit()
    audit("site_update", f"site {site_id} '{name}'")


def delete_site(site_id) -> None:
    owned("sites", site_id)
    db = get_db()
    if db.execute("SELECT 1 FROM runs WHERE site_id = ?", (site_id,)).fetchone():
        abort(409, description="This site has runs; it cannot be deleted.")
    db.execute("DELETE FROM sites WHERE id = ? AND user_id = ?", (site_id, g.user["id"]))
    db.commit()
    audit("site_delete", f"site {site_id}")


def create_run(site_id: int, settings: dict, inputs: dict | None = None) -> int:
    site = owned("sites", site_id)
    settings = E.validate_settings(settings)
    if inputs:                                    # designer in server mode: the edited inputs become the snapshot
        name, roofs, params = E.validate_site(site["name"], inputs.get("roofs") or {}, inputs.get("params") or {})
    else:
        name, roofs, params = site["name"], json.loads(site["roofs"]), json.loads(site["params"])
    db = get_db()
    if db.execute("SELECT 1 FROM runs WHERE user_id = ? AND status IN ('queued', 'running')", (g.user["id"],)).fetchone():
        abort(409, description="You already have a run in progress; wait for it or cancel it.")
    snap = {"site_id": site_id, "name": name, "roofs": roofs, "params": params}
    cur = db.execute("INSERT INTO runs (user_id, site_id, site_snapshot, settings, status, created) VALUES (?, ?, ?, ?, 'queued', ?)",
                     (g.user["id"], site_id, json.dumps(snap), json.dumps(settings), now()))
    db.commit()
    rid = cur.lastrowid
    audit("run_create", f"run {rid} on site {site_id}: target {settings['target_m3yr']:g} m3/yr, "
                        f"{settings['seeds']} seeds, rain {settings['rainfall']['source']}")
    E._CANCEL[rid] = threading.Event()
    if current_app.config["RUN_IN_BACKGROUND"]:
        E.start_run(current_app.config["DATABASE"], rid)
    else:                                         # tests: run in this thread
        E._work(current_app.config["DATABASE"], rid)
    return rid


def cancel_run(run_id: int) -> dict:
    run = owned("runs", run_id)
    if run["status"] not in ("queued", "running"):
        abort(409, description=f"Run is {run['status']}; only queued or running runs can be cancelled.")
    E.cancel_run(run_id)
    audit("run_cancel", f"run {run_id}")
    return run


def explain_run(run_id: int, models, personas) -> int:
    """Start an explanation job (background); returns its id. One active job per run."""
    run = owned("runs", run_id)
    if run["status"] != "done":
        abort(409, description="Only a finished run can be explained.")
    db = get_db()
    if db.execute("SELECT 1 FROM explain_jobs WHERE run_id = ? AND status IN ('queued', 'running')", (run_id,)).fetchone():
        abort(409, description="Explanations for this run are already being written.")
    choices = E.model_choices()
    models = [m for m in (models or ["M1"]) if m in choices] or ["M1"]
    personas = [p for p in (personas or PERSONAS) if p in PERSONAS] or PERSONAS
    cur = db.execute("INSERT INTO explain_jobs (run_id, user_id, models, personas, status, created) VALUES (?,?,?,?,'queued',?)",
                     (run_id, g.user["id"], json.dumps(models), json.dumps(personas), now()))
    db.commit()
    audit("explain_request", f"run {run_id}: models {','.join(models)}")
    E.start_explain(current_app.config["DATABASE"], cur.lastrowid, current_app.config["RUN_IN_BACKGROUND"])
    return cur.lastrowid


CHAT_FIELDS = ("id", "role", "text", "model", "model_id", "source", "fallback", "api_failed", "matched", "created")


def chat_public(row) -> dict:
    d = {k: row[k] for k in CHAT_FIELDS}
    d.update(fallback=bool(d["fallback"]), api_failed=bool(d["api_failed"]), matched=json.loads(d["matched"]))
    if d["role"] == "assistant":
        att = json.loads(row["record"]).get("attempts", [])
        d["attempts"] = len(att)
    return d


def chat_messages(run_id: int) -> list[dict]:
    rows = get_db().execute("SELECT * FROM chat_messages WHERE run_id = ? AND user_id = ? AND cleared = 0 ORDER BY id",
                            (run_id, g.user["id"])).fetchall()
    return [chat_public(r) for r in rows]


def chat_ask(run_id: int, question, model) -> dict:
    """Store the question, get one checked answer (synchronous), store it; returns both messages."""
    run = run_public(owned("runs", run_id))
    if run["status"] != "done":
        abort(409, description="Only a finished run can be discussed.")
    cfg = E.chat_settings()
    question = (question or "").strip() if isinstance(question, str) else ""
    if not question:
        abort(400, description="Type a question first.")
    if len(question) > cfg["max_question_chars"]:
        abort(400, description=f"Please keep a question under {cfg['max_question_chars']} characters.")
    model = model if model in E.model_choices() else cfg["default_model"]
    db = get_db()
    since = (dt.datetime.now() - dt.timedelta(days=1)).isoformat(timespec="seconds")
    n = db.execute("SELECT COUNT(*) FROM chat_messages WHERE user_id = ? AND role = 'user' AND created >= ?",
                   (g.user["id"], since)).fetchone()[0]
    if n >= cfg["max_messages_per_day"]:
        abort(429, description=f"Chat limit reached ({cfg['max_messages_per_day']} questions a day) to protect the free model quota.")
    history = [{"role": m["role"], "text": m["text"]} for m in chat_messages(run_id)]
    cur = db.execute("INSERT INTO chat_messages (run_id, user_id, role, text, created) VALUES (?, ?, 'user', ?, ?)",
                     (run_id, g.user["id"], question, now()))
    db.commit()
    qid = cur.lastrowid
    a = E.chat_answer(run, history, question, model)
    cur = db.execute("INSERT INTO chat_messages (run_id, user_id, role, text, model, model_id, source, fallback, api_failed, "
                     "matched, record, created) VALUES (?, ?, 'assistant', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (run_id, g.user["id"], a["text"], a["model"], a["model_id"], a["source"], a["fallback"], a["api_failed"],
                      json.dumps(a["matched"]), json.dumps(a["record"], ensure_ascii=False), now()))
    db.commit()
    audit("chat", f"run {run_id}: {a['model']} {a['source']}")
    rows = db.execute("SELECT * FROM chat_messages WHERE id IN (?, ?) ORDER BY id", (qid, cur.lastrowid)).fetchall()
    return {"messages": [chat_public(r) for r in rows]}


def chat_clear(run_id: int) -> None:
    """Start a new conversation: old messages are hidden, not deleted (kept for the O3 evidence log)."""
    owned("runs", run_id)
    db = get_db()
    db.execute("UPDATE chat_messages SET cleared = 1 WHERE run_id = ? AND user_id = ?", (run_id, g.user["id"]))
    db.commit()
    audit("chat_clear", f"run {run_id}")


def latest_job(run_id: int) -> dict | None:
    row = get_db().execute("SELECT * FROM explain_jobs WHERE run_id = ? AND user_id = ? ORDER BY id DESC LIMIT 1",
                           (run_id, g.user["id"])).fetchone()
    return loads(row, "models", "personas") if row else None


def latest_explanations(run_id: int) -> dict:
    """{model: {persona: {...}}}: the newest text per model and persona."""
    rows = get_db().execute("SELECT * FROM explanations WHERE run_id = ? AND user_id = ? ORDER BY id",
                            (run_id, g.user["id"])).fetchall()
    out: dict = {}
    for r in rows:
        out.setdefault(r["model"], {})[r["persona"]] = {
            "model_id": r["model_id"], "text": r["text"], "source": r["source"], "fallback": bool(r["fallback"]),
            "api_failed": bool(r["api_failed"]), "matched": json.loads(r["matched"]),
            "numbers": len(json.loads(r["matched"])), "created": r["created"],
            "attempts": len(json.loads(r["record"]).get("attempts", []))}
    return out


def _body() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, description="JSON body required")
    return data


def _input_errors(fn):
    try:
        return fn()
    except E.InputError as e:
        abort(400, description=str(e))


# ---------- routes ----------

@bp.get("/me")
@login_required
def me():
    return jsonify(username=g.user["username"], csrf_token=csrf_token())


@bp.route("/sites", methods=["GET", "POST"])
@login_required
def sites():
    if request.method == "POST":
        b = _body()
        sid = _input_errors(lambda: create_site(b.get("name"), b.get("roofs") or {}, b.get("params") or {}))
        return jsonify(site_public(owned("sites", sid))), 201
    rows = get_db().execute("SELECT * FROM sites WHERE user_id = ? ORDER BY id", (g.user["id"],)).fetchall()
    return jsonify([site_public(dict(r)) for r in rows])


@bp.route("/sites/<int:site_id>", methods=["GET", "PUT", "DELETE"])
@login_required
def site(site_id):
    if request.method == "PUT":
        b = _body()
        _input_errors(lambda: update_site(site_id, b.get("name"), b.get("roofs") or {}, b.get("params") or {}))
    elif request.method == "DELETE":
        delete_site(site_id)
        return jsonify(deleted=site_id)
    return jsonify(site_public(owned("sites", site_id)))


@bp.route("/runs", methods=["GET", "POST"])
@login_required
def runs():
    if request.method == "POST":
        b = _body()
        site_id = b.get("site_id")
        if not isinstance(site_id, int):
            abort(400, description="site_id (integer) required")
        defaults = E.default_run_settings()
        settings = {k: b.get(k, defaults[k]) for k in ("target_m3yr", "ga", "seeds", "rainfall")}
        rid = _input_errors(lambda: create_run(site_id, settings, b.get("inputs")))
        return jsonify(id=rid, status=get_db().execute("SELECT status FROM runs WHERE id = ?", (rid,)).fetchone()[0],
                       url=f"/runs/{rid}"), 202
    rows = get_db().execute("SELECT * FROM runs WHERE user_id = ? ORDER BY id DESC", (g.user["id"],)).fetchall()
    return jsonify([run_public(dict(r), full=False) for r in rows])


@bp.get("/runs/<int:run_id>")
@login_required
def run(run_id):
    return jsonify(dict(run_public(owned("runs", run_id)), explain_job=latest_job(run_id)))


@bp.post("/runs/<int:run_id>/cancel")
@login_required
def cancel(run_id):
    cancel_run(run_id)
    return jsonify(id=run_id, cancelling=True)


@bp.post("/runs/<int:run_id>/explain")
@login_required
def explain(run_id):
    b = request.get_json(silent=True) or {}
    jid = explain_run(run_id, b.get("models"), b.get("personas"))
    return jsonify(job_id=jid, job=latest_job(run_id)), 202


@bp.route("/runs/<int:run_id>/chat", methods=["GET", "POST", "DELETE"])
@login_required
def chat(run_id):
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        return jsonify(chat_ask(run_id, b.get("message"), b.get("model")))
    if request.method == "DELETE":
        chat_clear(run_id)
    owned("runs", run_id)
    return jsonify(messages=chat_messages(run_id), settings=E.chat_settings())


@bp.get("/runs/<int:run_id>/visual")
@login_required
def visual(run_id):
    r = run_public(owned("runs", run_id))
    if r["status"] != "done":
        abort(409)
    return jsonify(E.design_visual(r))


@bp.get("/runs/<int:run_id>/explanations")
@login_required
def explanations(run_id):
    owned("runs", run_id)
    return jsonify(latest_explanations(run_id))
