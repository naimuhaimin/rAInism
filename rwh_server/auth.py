"""Register, login (throttled), logout. Every outcome is written to the audit log; passwords never are."""
from __future__ import annotations

import json
import re

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for

from .db import get_db, now
from .engine_bridge import default_site
from .security import (MIN_PASSWORD, audit, check_password, csrf_token, hash_password, record_attempt, throttled)

bp = Blueprint("auth", __name__)
USER_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")


def _landing(**kw):
    """The sign-in page is the landing page: it shows a 3D model of the case-study site (assumed layout)."""
    _, roofs, _ = default_site()
    model = {k: roofs[k] for k in ("roof_ids", "tank_ids", "area", "dist")}
    return render_template("login.html", site_model=json.dumps(model), n_roofs=len(roofs["roof_ids"]),
                           n_tanks=len(roofs["tank_ids"]), **kw)


def _safe_next(target: str | None) -> str:
    return target if target and target.startswith("/") and not target.startswith("//") else url_for("pages.dashboard")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        u, pw = request.form.get("username", "").strip(), request.form.get("password", "")
        err = None
        if not USER_RE.match(u):
            err = "Username: 3-32 letters, digits, '.', '_' or '-'."
        elif len(pw) < MIN_PASSWORD:
            err = f"Password: at least {MIN_PASSWORD} characters."
        elif pw != request.form.get("password2", ""):
            err = "The two passwords differ."
        elif get_db().execute("SELECT 1 FROM users WHERE lower(username) = lower(?)", (u,)).fetchone():
            err = "That username is taken."
        if err:
            flash(err, "error")
            return render_template("register.html", username=u), 400
        db = get_db()
        cur = db.execute("INSERT INTO users (username, pw_hash, created) VALUES (?, ?, ?)", (u, hash_password(pw), now()))
        uid = cur.lastrowid
        name, roofs, params = default_site()                       # every user starts with the case-study site
        db.execute("INSERT INTO sites (user_id, name, roofs, params, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
                   (uid, name, json.dumps(roofs), json.dumps(params), now(), now()))
        db.commit()
        session.clear()                                 # new session on sign-in (no fixation), fresh CSRF token
        session["uid"] = uid
        csrf_token()
        audit("register", f"user {u}", uid)
        return redirect(url_for("pages.dashboard"))
    return render_template("register.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u, pw = request.form.get("username", "").strip(), request.form.get("password", "")
        if throttled(u):
            audit("login_throttled", f"user {u}")
            abort(429, description="Too many failed logins. Try again in 15 minutes.")
        row = get_db().execute("SELECT * FROM users WHERE lower(username) = lower(?)", (u,)).fetchone()
        if row is None or not check_password(row["pw_hash"], pw):
            record_attempt(u, False)
            audit("login_failed", f"user {u}")
            flash("Wrong username or password.", "error")
            return _landing(username=u), 401
        record_attempt(u, True)
        session.clear()
        session["uid"] = row["id"]
        csrf_token()
        audit("login", f"user {row['username']}", row["id"])
        return redirect(_safe_next(request.args.get("next")))
    return _landing()


@bp.route("/logout", methods=["POST"])
def logout():
    if g.get("user"):
        audit("logout", f"user {g.user['username']}")
    session.clear()
    return redirect(url_for("auth.login"))
