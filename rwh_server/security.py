"""Security rules (docs/USER_SYSTEM.md section 4): sessions, CSRF, login throttling, per-user access, audit log,
response headers. Passwords are never logged; only scrypt hashes are stored."""
from __future__ import annotations

import functools
import hmac
import secrets
import time

from flask import abort, g, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db, now

THROTTLE_MAX = 5
THROTTLE_WINDOW_S = 15 * 60
MIN_PASSWORD = 10


def hash_password(pw: str) -> str:
    return generate_password_hash(pw, method="scrypt")


def check_password(pw_hash: str, pw: str) -> bool:
    return check_password_hash(pw_hash, pw)


def client_ip() -> str:
    """The visitor's IP. Behind Vercel's proxy (TRUST_PROXY) it is the first X-Forwarded-For entry, which Vercel sets."""
    from flask import current_app
    if current_app.config.get("TRUST_PROXY"):
        fwd = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        if fwd:
            return fwd[:64]
    return request.remote_addr or "unknown"


def audit(action: str, detail: str = "", user_id=None) -> None:
    db = get_db()
    uid = user_id if user_id is not None else session.get("uid")
    db.execute("INSERT INTO audit (user_id, action, detail, ip, at) VALUES (?, ?, ?, ?, ?)",
               (uid, action, detail[:500], client_ip(), now()))
    db.commit()


# ---------- CSRF ----------
def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def check_csrf() -> None:
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token") or ""
        if not session.get("csrf") or not hmac.compare_digest(sent, session["csrf"]):
            abort(400, description="missing or wrong CSRF token")


# ---------- login throttling ----------
def throttled(username: str) -> bool:
    db = get_db()
    since = time.time() - THROTTLE_WINDOW_S
    n_user = db.execute("SELECT COUNT(*) FROM login_attempts WHERE username = ? AND ok = 0 AND at > ?",
                        (username.lower(), since)).fetchone()[0]
    n_ip = db.execute("SELECT COUNT(*) FROM login_attempts WHERE ip = ? AND ok = 0 AND at > ?",
                      (client_ip(), since)).fetchone()[0]
    return n_user >= THROTTLE_MAX or n_ip >= THROTTLE_MAX


def record_attempt(username: str, ok: bool) -> None:
    db = get_db()
    db.execute("INSERT INTO login_attempts (username, ip, at, ok) VALUES (?, ?, ?, ?)",
               (username.lower(), client_ip(), time.time(), int(ok)))
    db.commit()


# ---------- access ----------
def load_user() -> None:
    g.user = None
    uid = session.get("uid")
    if uid is not None:
        row = get_db().execute("SELECT id, username FROM users WHERE id = ?", (uid,)).fetchone()
        g.user = dict(row) if row else None
        if row is None:
            session.clear()


def login_required(view):
    @functools.wraps(view)
    def wrapped(*a, **kw):
        if g.get("user") is None:
            if request.path.startswith("/api/"):
                return jsonify(error="login required"), 401
            return redirect(url_for("auth.login", next=request.path))
        return view(*a, **kw)
    return wrapped


def owned(table: str, record_id: int) -> dict:
    """The record if it belongs to the current user, else 404 (never 403: ids must not leak)."""
    assert table in ("sites", "runs")
    row = get_db().execute(f"SELECT * FROM {table} WHERE id = ? AND user_id = ?", (record_id, g.user["id"])).fetchone()
    if row is None:
        abort(404)
    return dict(row)


def security_headers(resp):
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "same-origin"
    resp.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                               "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                               "connect-src 'self'; frame-ancestors 'none'; form-action 'self'")
    return resp
