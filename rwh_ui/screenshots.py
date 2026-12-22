"""Browser screenshots of the offline designer (Playwright + Chromium).   python rwh_ui/screenshots.py
Writes docs/screens/ui_01_inputs.png, ui_02_best_design.png, ui_03_ga_run.png."""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screens"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    page_url = (ROOT / "rwh_ui" / "index.html").as_uri()
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:                      # bundled Chromium not downloaded: use the installed Chrome
            b = p.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(page_url)
        pg.screenshot(path=str(OUT / "ui_01_inputs.png"), full_page=True)
        pg.click("#bestBtn")
        pg.wait_for_selector("#layout svg")
        pg.screenshot(path=str(OUT / "ui_02_best_design.png"), full_page=True)
        card = pg.locator("#explainCard")
        if card.is_visible():
            card.screenshot(path=str(OUT / "ui_04_explanation_gemini_ENG.png"))
            pg.click("#xPersonas button[data-p='LAY']")
            pg.select_option("#xModel", "M3")
            card.screenshot(path=str(OUT / "ui_05_explanation_gpt-oss-20b_LAY.png"))
            pg.select_option("#xModel", "M1")
        pg.fill("#runs", "3")
        pg.click("#runBtn")
        pg.wait_for_function("document.getElementById('status').textContent.includes('run(s) in')", timeout=120000)
        pg.wait_for_timeout(500)              # let the progress-bar transition finish
        pg.screenshot(path=str(OUT / "ui_03_ga_run.png"), full_page=True)
        status = pg.text_content("#status")
        b.close()
    print("status after GA run:", status)
    if errors:
        print("PAGE ERRORS:", errors)
        return 1
    print("screenshots in", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
