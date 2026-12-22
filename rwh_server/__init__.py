"""rAInism web system (P7, docs/USER_SYSTEM.md). create_app() -> Flask app.   python -m rwh_server"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from . import db
from .security import check_csrf, csrf_token, load_user, security_headers

ROOT = Path(__file__).resolve().parent.parent


def _secret_key(instance: Path) -> str:
    f = instance / "secret_key"
    if not f.exists():
        instance.mkdir(parents=True, exist_ok=True)
        f.write_text(secrets.token_hex(32), encoding="utf-8")       # never printed or logged
    return f.read_text(encoding="utf-8").strip()


def _git_build() -> str:
    """Short commit hash for the footer, '' when unknown (never fails the app)."""
    try:
        from experiments.runfolder import git_state
        h, dirty = git_state()
    except Exception:                                      # noqa: BLE001
        return ""
    ok = len(h) == 40 and all(c in "0123456789abcdef" for c in h)
    return (h[:7] + (" (uncommitted changes)" if dirty else "")) if ok else ""


def hosted_config(env=os.environ) -> dict:
    """Settings for a hosted deployment (Vercel + Supabase), from environment variables. Empty on one machine.
    VERCEL is set by Vercel itself; DATABASE_URL and SECRET_KEY are set by you in the Vercel project."""
    if not env.get("VERCEL"):
        return {}
    missing = [k for k in ("DATABASE_URL", "SECRET_KEY") if not env.get(k)]
    if missing:
        raise RuntimeError(f"hosted deployment needs these environment variables: {', '.join(missing)}")
    return {"DATABASE": env["DATABASE_URL"], "SECRET_KEY": env["SECRET_KEY"],
            "RUN_IN_BACKGROUND": False,      # a serverless function stops when the response is sent: run inside it
            "SESSION_COOKIE_SECURE": True,   # https only
            "TRUST_PROXY": True,             # client IP from Vercel's X-Forwarded-For (login throttling, audit)
            "PDF_MODE": "print",             # no Chrome on Vercel: the browser prints the report page itself
            "BUILD": (env.get("VERCEL_GIT_COMMIT_SHA") or "")[:7]}


def create_app(test_config: dict | None = None) -> Flask:
    hosted = hosted_config() if test_config is None else {}
    instance = Path((test_config or {}).get("INSTANCE", ROOT / "instance"))
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=1_000_000,
                      RUN_IN_BACKGROUND=True, TRUST_PROXY=False, PDF_MODE="file")
    if hosted:
        app.config.update(hosted)            # no instance folder: the deployment's disk is read-only
    else:
        app.config.update(SECRET_KEY=_secret_key(instance), DATABASE=str(instance / "rwh.db"))
    if test_config:
        app.config.update({k: v for k, v in test_config.items() if k != "INSTANCE"})
    db.init(app.config["DATABASE"])
    app.teardown_appcontext(db.close_db)
    app.before_request(load_user)
    app.before_request(check_csrf)
    app.after_request(security_headers)
    app.jinja_env.globals["csrf_token"] = csrf_token
    from markupsafe import Markup
    app.jinja_env.globals["pdf_direct"] = app.config["PDF_MODE"] == "file"
    app.jinja_env.globals["pdf_attr"] = Markup("download" if app.config["PDF_MODE"] == "file"
                                               else 'target="_blank" rel="noopener"')
    app.jinja_env.globals["build"] = app.config.get("BUILD") or _git_build()

    from .api import bp as api_bp
    from .auth import bp as auth_bp
    from .pages import bp as pages_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp)

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(405)
    @app.errorhandler(409)
    @app.errorhandler(429)
    def _err(e):
        if request.path.startswith("/api/"):
            return jsonify(error=e.description), e.code
        return render_template("error.html", code=e.code, message=e.description), e.code
    return app
