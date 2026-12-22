"""Per-run PDF design report, in the website's look (templates/report.html, printed by headless Chrome).

Every number comes from the run record or from engine_bridge.design_visual (the engine's own day-by-day water
balance); this module only arranges, sums and draws them. Charts are server-drawn SVG; the 3D picture of the design
is drawn in the print page by static/scene3d.js (reduced motion, one still frame). Browser: Playwright's bundled
Chromium if installed, else the installed Chrome, else Edge (same fallback as screenshots.py)."""
from __future__ import annotations

import datetime as dt
from html import escape
from pathlib import Path

from flask import render_template
from markupsafe import Markup

STATIC = Path(__file__).resolve().parent / "static"
COLORS = ["#1B6FC2", "#0F8A6A", "#C2571B", "#7A4FC2", "#B8326E", "#4E7A16", "#8A6D0F", "#2A8C9E"]   # as siteviz.js
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
PERSONAS = [("ENG", "Engineer"), ("MGR", "Facility manager"), ("LAY", "Non-technical approver")]


def _f(v, d=0):
    return f"{v:,.{d}f}"


# ---------------- data ----------------

def monthly(vis: dict) -> list[dict]:
    """Per calendar month: rainfall (mm), inflow, rainwater used, overflow and demand (m3), from the daily balance."""
    out: dict = {}
    for k, day in enumerate(vis["dates"]):
        m = out.setdefault(day[:7], {"key": day[:7], "rain": 0.0, "inflow": 0.0, "supply": 0.0, "overflow": 0.0, "days": 0})
        m["rain"] += vis["rain"][k]
        m["days"] += 1
        for t in vis["tanks"]:
            if t["built"]:
                m["inflow"] += t["inflow"][k]; m["supply"] += t["supply"][k]; m["overflow"] += t["overflow"][k]
    rows = list(out.values())
    for m in rows:
        m["demand"] = m["days"] * vis["demand_m3d"]
        m["label"] = MONTHS[int(m["key"][5:7]) - 1]
    return rows


def summary_sentence(run: dict) -> str:
    """One plain sentence built only from the run's numbers (no language model)."""
    res, e = run["results"], run["results"]["evaluation"]
    cb = e["cost_breakdown"]
    built = [t for t in e["tanks"] if t["built"]]
    tanks = ", ".join(f"{t['tank']} ({_f(t['volume_m3'])} m³)" for t in built) or "no tank"
    met = "meets" if e["supply_m3yr"] >= res["target_m3yr"] else "does NOT meet"
    return (f"The cheapest design found connects {cb['n_connected']} roofs to {len(built)} tank"
            f"{'s' if len(built) != 1 else ''} ({tanks}) for RM{_f(cb['total'])}. It supplies "
            f"{_f(e['supply_m3yr'])} m³ of rainwater a year and {met} the target of {_f(res['target_m3yr'])} m³/yr; "
            f"that covers {round(e['reliability'] * 100)}% of the year's demand, and "
            f"{round(e['overflow_share'] * 100)}% of the water reaching the tanks overflows.")


# ---------------- charts (SVG) ----------------

def _svg(w, h, body, label):
    return Markup(f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{escape(label)}" '
                  f'xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, system-ui, sans-serif">{body}</svg>')


def _nice(v):
    import math
    if v <= 0:
        return 1.0
    p = 10 ** math.floor(math.log10(v))
    for s in (1, 2, 2.5, 5, 10):
        if v <= s * p:
            return s * p
    return 10 * p


def chart_monthly_rain(rows) -> Markup:
    W, H, L, R, T, B = 340, 150, 40, 8, 14, 24
    top = _nice(max(m["rain"] for m in rows) or 1)
    bw = (W - L - R) / len(rows)
    s = []
    for p in (0, 0.5, 1):
        y = H - B - (H - B - T) * p
        s.append(f'<line x1="{L}" x2="{W - R}" y1="{y:.1f}" y2="{y:.1f}" stroke="#E4E2DA"/>'
                 f'<text x="{L - 5}" y="{y + 3:.1f}" font-size="9" fill="#76746C" text-anchor="end">{_f(top * p)}</text>')
    for i, m in enumerate(rows):
        h = (H - B - T) * m["rain"] / top
        x = L + i * bw
        s.append(f'<rect x="{x + bw * 0.18:.1f}" y="{H - B - h:.1f}" width="{bw * 0.64:.1f}" height="{h:.1f}" rx="2" fill="#4A90D9"/>'
                 f'<text x="{x + bw / 2:.1f}" y="{H - B + 13}" font-size="9" fill="#5F5E5A" text-anchor="middle">{m["label"]}</text>')
    s.append(f'<text x="{L}" y="9" font-size="9" fill="#76746C">mm per month</text>')
    return _svg(W, H, "".join(s), "Monthly rainfall")


def chart_monthly_supply(rows) -> Markup:
    W, H, L, R, T, B = 340, 150, 40, 8, 14, 24
    top = _nice(max(max(m["demand"], m["supply"]) for m in rows) or 1)
    bw = (W - L - R) / len(rows)
    s = []
    for p in (0, 0.5, 1):
        y = H - B - (H - B - T) * p
        s.append(f'<line x1="{L}" x2="{W - R}" y1="{y:.1f}" y2="{y:.1f}" stroke="#E4E2DA"/>'
                 f'<text x="{L - 5}" y="{y + 3:.1f}" font-size="9" fill="#76746C" text-anchor="end">{_f(top * p)}</text>')
    for i, m in enumerate(rows):
        x = L + i * bw
        hd = (H - B - T) * m["demand"] / top
        hs = (H - B - T) * m["supply"] / top
        s.append(f'<rect x="{x + bw * 0.14:.1f}" y="{H - B - hd:.1f}" width="{bw * 0.72:.1f}" height="{hd:.1f}" rx="2" fill="#E6EEF9"/>'
                 f'<rect x="{x + bw * 0.26:.1f}" y="{H - B - hs:.1f}" width="{bw * 0.48:.1f}" height="{hs:.1f}" rx="2" fill="#0F8A6A"/>'
                 f'<text x="{x + bw / 2:.1f}" y="{H - B + 13}" font-size="9" fill="#5F5E5A" text-anchor="middle">{m["label"]}</text>')
    s.append(f'<text x="{L}" y="9" font-size="9" fill="#76746C">m³ per month</text>')
    return _svg(W, H, "".join(s), "Monthly rainwater used against demand")


def chart_storage(vis) -> Markup:
    W, H, L, R = 700, 172, 40, 8
    RT, RB, ST, SB = 8, 50, 62, 146
    T = len(vis["rain"])
    xd = lambda k: L + (W - L - R) * (k + 0.5) / T
    maxr = max(vis["rain"]) or 1
    bw = max(1.0, (W - L - R) / T - 0.3)
    s = [f'<line x1="{L}" x2="{W - R}" y1="{RB}" y2="{RB}" stroke="#E4E2DA"/>',
         f'<text x="{L - 5}" y="{RT + 7}" font-size="9" fill="#76746C" text-anchor="end">{_f(maxr)} mm</text>',
         f'<text x="{L - 5}" y="{RB}" font-size="9" fill="#76746C" text-anchor="end">0</text>']
    ff = vis["first_flush_mm"]
    for k, r in enumerate(vis["rain"]):
        if r > 0:
            h = (RB - RT) * r / maxr
            s.append(f'<rect x="{xd(k) - bw / 2:.2f}" y="{RB - h:.2f}" width="{bw:.2f}" height="{h:.2f}" fill="{"#4A90D9" if r > ff else "#B9D3EE"}"/>')
    for p in (0, 50, 100):
        y = SB - (SB - ST) * p / 100
        s.append(f'<line x1="{L}" x2="{W - R}" y1="{y:.1f}" y2="{y:.1f}" stroke="#E4E2DA"/>'
                 f'<text x="{L - 5}" y="{y + 3:.1f}" font-size="9" fill="#76746C" text-anchor="end">{p}%</text>')
    for j, t in enumerate(vis["tanks"]):
        if t["built"] and t["volume"] > 0:
            pts = " ".join(f"{xd(k):.1f},{SB - (SB - ST) * v / t['volume']:.1f}" for k, v in enumerate(t["storage"]))
            s.append(f'<polyline points="{pts}" fill="none" stroke="{COLORS[j % len(COLORS)]}" stroke-width="1.2"/>')
    last = ""
    for k, d in enumerate(vis["dates"]):
        if d[5:7] != last:
            last = d[5:7]
            s.append(f'<text x="{xd(k):.1f}" y="{H - 8}" font-size="9" fill="#76746C">{MONTHS[int(last) - 1]}</text>')
    return _svg(W, H, "".join(s), "Daily rainfall and how full each tank was through the year")


def chart_cost(cb) -> Markup:
    W, H = 700, 46
    parts = [("Tanks", cb["tank"], "#2F6BE0"), ("Pipes", cb["pipe"], "#7FB2F5"), ("Connections", cb["connection"], "#0F8A6A")]
    tot = sum(p[1] for p in parts) or 1
    x, s = 0.0, []
    for name, v, col in parts:
        w = W * v / tot
        if w > 0:
            s.append(f'<rect x="{x:.1f}" y="4" width="{w:.1f}" height="22" fill="{col}"/>')
            txt = f"{name} {round(100 * v / tot)}%" if w > 95 else f"{round(100 * v / tot)}%"
            if w > 34:
                s.append(f'<text x="{x + 8:.1f}" y="19" font-size="11" font-weight="600" fill="{"#0B2A5B" if col == "#7FB2F5" else "#fff"}">{txt}</text>')
        x += w
    s.insert(0, f'<clipPath id="cc"><rect x="0" y="4" width="{W}" height="22" rx="11"/></clipPath><g clip-path="url(#cc)">')
    s.append("</g>")
    return _svg(W, H, "".join(s), "Share of cost by item")


# ---------------- page + PDF ----------------

def report_html(run: dict, vis: dict, explanations: dict, models: dict, labels: dict) -> str:
    rows = monthly(vis)
    tank_rows = []
    for j, t in enumerate(vis["tanks"]):
        fill = (sum(t["storage"]) / len(t["storage"]) / t["volume"]) if t["built"] and t["volume"] > 0 and t["storage"] else 0.0
        full_days = sum(1 for v in t["storage"] if t["built"] and t["volume"] > 0 and v >= t["volume"] - 1e-9)
        empty_days = sum(1 for v in t["storage"] if t["built"] and v <= 1e-9)
        tank_rows.append(dict(t, color=COLORS[j % len(COLORS)], mean_fill=fill, full_days=full_days, empty_days=empty_days))
    order = [m for m in ("M1", "M2", "M3") if m in explanations] + [m for m in explanations if m not in ("M1", "M2", "M3")]
    three = {"vis": vis, "levels": [t["mean_fill"] for t in tank_rows], "colors": COLORS}
    return render_template(
        "report.html", run=run, vis=vis, res=run["results"], e=run["results"]["evaluation"],
        cb=run["results"]["evaluation"]["cost_breakdown"], s=run["settings"], labels=labels,
        months=rows, tanks=tank_rows, summary=summary_sentence(run),
        year_rain=sum(vis["rain"]), wet_days=sum(1 for r in vis["rain"] if r > vis["first_flush_mm"]),
        charts={"rain": chart_monthly_rain(rows), "supply": chart_monthly_supply(rows),
                "storage": chart_storage(vis), "cost": chart_cost(run["results"]["evaluation"]["cost_breakdown"])},
        expl=[(m, models.get(m, {}).get("id", m), explanations[m]) for m in order], personas=PERSONAS,
        three=three, scene_js=Markup((STATIC / "scene3d.js").read_text(encoding="utf-8")),
        generated=dt.datetime.now().strftime("%d %b %Y, %H:%M"))


FOOTER = ('<div style="width:100%;font:8px Segoe UI,system-ui,sans-serif;color:#76746C;padding:0 14mm;'
          'display:flex;justify-content:space-between"><span>{left}</span>'
          '<span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>')


def html_to_pdf(html: str, run_id: int | None, label: str, footer: str | None = None) -> bytes:
    """Print `html` to an A4 PDF. The page must set window.__reportReady = true once drawn.
    Footer: "rAInism · Run #N · label", or `footer` when given (for documents that are not run reports)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser, err = None, None
        for kw in ({}, {"channel": "chrome"}, {"channel": "msedge"}):
            try:
                browser = p.chromium.launch(**kw)
                break
            except Exception as ex:                      # noqa: BLE001 - try the next browser
                err = ex
        if browser is None:
            raise RuntimeError(f"no browser available to print the report: {err}")
        try:
            page = browser.new_page(viewport={"width": 900, "height": 1200}, device_scale_factor=2,
                                    reduced_motion="reduce")
            page.set_content(html, wait_until="load")
            page.wait_for_function("window.__reportReady === true", timeout=15000)
            return page.pdf(format="A4", print_background=True, display_header_footer=True,
                            header_template="<span></span>",
                            footer_template=FOOTER.format(left=escape(footer) if footer is not None
                                                          else f"rAInism · Run #{run_id} · {escape(label)}"),
                            margin={"top": "12mm", "bottom": "16mm", "left": "0", "right": "0"})
        finally:
            browser.close()


# ---------- MSMA reference sheet (values the system takes from MSMA 2nd ed., DID 2012) ----------
MSMA_PAGE = "https://wplb.water.gov.my/en/resources/manuals-and-guidelines/stormwater-management"
MSMA_PDF = "https://wplb.water.gov.my/assets/msma-2nd-edition.pdf"
MSMA_ISBN = "978-983-9304-24-4"


def msma_facts(params: dict, area: list, roof_ids: list, rain_csv) -> dict:
    """Every number on the MSMA sheet, computed from the case-study settings and the rainfall file (never typed)."""
    import csv
    from rwh_proto.inputs import msma_demand_m3d
    d = params["demand"]
    toilet = d["workers"] * d["flushes_per_worker_day"] * d["litres_per_flush"] / 1000.0
    garden = d["garden_minutes_per_day"] * d["garden_litres_per_minute"] / 1000.0
    total = msma_demand_m3d(**d)
    assert abs(total - (toilet + garden)) < 1e-9                       # sheet arithmetic = engine
    with open(rain_csv, encoding="utf-8") as f:
        days = [(r["date"], float(r["rain_mm"])) for r in csv.DictReader(f)]
    ff = params["first_flush_mm"]
    wet_date, wet_mm = max(days, key=lambda t: t[1])
    k = max(range(len(area)), key=lambda i: area[i])
    return {"d": d, "toilet": toilet, "garden": garden, "total": total, "year": total * 365,
            "ff": ff, "runoff": params["runoff"], "n_days": len(days),
            "lost_days": sum(0 < mm <= ff for _, mm in days), "rain_total": sum(mm for _, mm in days),
            "rain_lost": sum(min(mm, ff) for _, mm in days),
            "ex": {"roof": roof_ids[k], "area": area[k], "date": wet_date, "mm": wet_mm,
                   "q": area[k] * params["runoff"] * max(0.0, wet_mm - ff) / 1000.0},
            "page": MSMA_PAGE, "pdf": MSMA_PDF, "isbn": MSMA_ISBN}
