"""P7 screenshots: starts its own server on a THROWAWAY database (temp folder, port 5055), signs up a one-off user
with a random password (never stored or printed), and captures login, sites, run form, run result, explanation,
designer (server mode) and activity log to docs/screens/server_*.png. The explanation uses the real M1 model
(3 calls; keys from .env on the server).   python -m rwh_server.screenshots"""
from __future__ import annotations

import secrets
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from . import create_app

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screens"
PORT = 5055


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    app = create_app({"INSTANCE": Path(tempfile.mkdtemp()) / "instance"})
    srv = make_server("127.0.0.1", PORT, app, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}"
    user, pw = "demo_engineer", secrets.token_urlsafe(18)
    errors = []
    try:
        with sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception:
                b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": 1280, "height": 900})
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(base + "/login")
            pg.screenshot(path=str(OUT / "server_01_login.png"))
            pg.goto(base + "/register")
            pg.fill("#username", user)
            pg.fill("#password", pw)
            pg.fill("#password2", pw)
            pg.click("button[type=submit]")
            pg.wait_for_url(base + "/")
            pg.screenshot(path=str(OUT / "server_02_sites.png"), full_page=True)
            pg.click("text=Edit")
            pg.wait_for_selector("#roofTable input")
            pg.screenshot(path=str(OUT / "server_03_site_form.png"), full_page=True)
            pg.goto(base + "/")
            pg.click("text=New run")
            pg.wait_for_selector("#target_m3yr")
            pg.screenshot(path=str(OUT / "server_04_run_form.png"), full_page=True)
            pg.click("button.primary")
            pg.wait_for_selector("text=Cheapest design found", timeout=300000)
            pg.screenshot(path=str(OUT / "server_05_run_result.png"), full_page=True)
            pg.click("#explanations button.primary")
            pg.wait_for_selector("#xText p", timeout=300000)
            pg.locator("#explanations").screenshot(path=str(OUT / "server_06_explanation_ENG.png"))
            pg.click("#xPersonas button[data-p='LAY']")
            pg.locator("#explanations").screenshot(path=str(OUT / "server_07_explanation_LAY.png"))
            pg.goto(base + "/")
            pg.screenshot(path=str(OUT / "server_08_dashboard_with_run.png"), full_page=True)
            pg.click("text=Open designer")
            pg.wait_for_selector("#modeBadge")
            pg.screenshot(path=str(OUT / "server_09_designer_server_mode.png"))
            pg.goto(base + "/audit")
            pg.screenshot(path=str(OUT / "server_10_activity_log.png"), full_page=True)
            badge = pg.goto(base + "/").ok
            b.close()
    finally:
        srv.shutdown()
    if errors:
        print("PAGE ERRORS:", errors)
        return 1
    print("screenshots in", OUT, "| pages ok:", badge)
    return 0


if __name__ == "__main__":
    sys.exit(main())
