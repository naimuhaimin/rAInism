"""O3 reporting (O3_EXPERIMENTS section 6): figures, screenshots, LaTeX tables and results/o3/O3_RESULTS_REPORT.md.

    python -m rwh_proto.genai.report --exp G1 --run runs/o3/<folder>     (registers the run, rebuilds everything)

Registered runs live in results/o3/runs.json; the report is rebuilt from all of them each time (never typed by hand).
Every number comes from metrics.csv / summary.csv of the named run folders."""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import sys
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from experiments import ROOT  # noqa: E402

from . import checks  # noqa: E402
from .evaluate import evaluate_run  # noqa: E402
from .fact_sheet import display_view  # noqa: E402
from .validator import ID_RE, NUM_RE, UNIT_RE, WORD_RE, WORDS, norm_number  # noqa: E402

OUT = ROOT / "results" / "o3"
FIG, SHOT, TAB = OUT / "figures", OUT / "screenshots", OUT / "tables"
PERSONAS = ["ENG", "MGR", "LAY"]
PCOL = {"ENG": "#534AB7", "MGR": "#D85A30", "LAY": "#0F6E56"}
NAMES = {"ENG": "Engineer", "MGR": "Facility manager", "LAY": "Non-technical approver"}
EXP_NAME = {"G0": "Pilot", "G1": "Persona baseline", "G2": "Prompt strategy", "G4": "Bad news",
            "G3": "Model comparison"}
GALLERY_SEED = 2026
FREE_TIER = ("Gemini free-tier data may be used by Google to improve its products; the case study uses an assumed "
             "layout and illustrative prices (RM figures are illustrative); rainfall is real JPS 2024 data (one year).")


# ---------------- loading ----------------

def load(folder: Path) -> dict:
    folder = Path(folder)
    rows = evaluate_run(folder)
    recs = {json.loads(p.read_text(encoding="utf-8"))["stem"]: json.loads(p.read_text(encoding="utf-8"))
            for p in (folder / "generations").glob("*.json")}
    sheets = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (folder / "fact_sheets").glob("*.json")}
    return {"folder": folder, "rows": rows, "recs": recs, "sheets": sheets,
            "meta": json.loads((folder / "meta.json").read_text(encoding="utf-8"))}


def num(rows, field):
    return np.array([float(r[field]) for r in rows if r[field] not in ("", None)])


def med_iqr(a):
    if not len(a):
        return "--"
    q1, m, q3 = np.percentile(a, [25, 50, 75])
    return f"{m:.2f} [{q1:.2f}-{q3:.2f}]"


def count(rows, field):
    return sum(int(r[field]) for r in rows if r[field] not in ("", None)), len(rows)


# ---------------- statistics ----------------

def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    out, run = [0.0] * len(ps), 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - k) * ps[i]))
        out[i] = run
    return out


def kw(groups):
    from experiments.stats import kruskal
    return kruskal(groups)


def mwu(a, b):
    from scipy.stats import mannwhitneyu
    if len(a) == 0 or len(b) == 0:
        return math.nan, math.nan
    if len(set(np.concatenate([a, b]))) == 1:
        return float(len(a) * len(b) / 2), 1.0
    r = mannwhitneyu(a, b, alternative="two-sided")
    return float(r.statistic), float(r.pvalue)


def rbc(u, n1, n2):
    """Rank-biserial correlation effect size for Mann-Whitney U."""
    return 1 - 2 * u / (n1 * n2) if n1 and n2 else math.nan


def p3(p):
    return "n/a" if p != p else ("<0.001" if p < 0.001 else f"{p:.3f}")


# ---------------- figures ----------------

def _tidy(ax):
    ax.spines[["top", "right"]].set_visible(False)


def box_by_persona(rows, field, ylabel, title, name, n_note):
    fig, ax = plt.subplots(figsize=(6.5, 4))
    data = [num([r for r in rows if r["persona"] == p], field) for p in PERSONAS]
    b = ax.boxplot(data, tick_labels=PERSONAS, patch_artist=True, widths=0.5)
    for patch, p in zip(b["boxes"], PERSONAS):
        patch.set_facecolor(PCOL[p] + "33")
        patch.set_edgecolor(PCOL[p])
    for i, (d, p) in enumerate(zip(data, PERSONAS)):
        ax.scatter(np.full(len(d), i + 1) + np.linspace(-0.12, 0.12, max(len(d), 1))[:len(d)], d, s=12,
                   color=PCOL[p], label=p, zorder=3)
    ax.set_ylabel(ylabel)
    ax.set_xlabel("Persona")
    ax.set_title(f"{title}\n({n_note})", fontsize=9)
    ax.legend(frameon=False, fontsize=8)
    _tidy(ax)
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", dpi=200)
    plt.close(fig)


def grouped_box(rows_by_cond, field, ylabel, title, name, cond_labels):
    fig, ax = plt.subplots(figsize=(7.5, 4))
    w = 0.8 / len(rows_by_cond)
    for k, (cond, rows) in enumerate(rows_by_cond.items()):
        for i, p in enumerate(PERSONAS):
            d = num([r for r in rows if r["persona"] == p], field)
            x = i + (k - (len(rows_by_cond) - 1) / 2) * w
            b = ax.boxplot([d], positions=[x], widths=w * 0.8, patch_artist=True)
            b["boxes"][0].set_facecolor(PCOL[p] + ("33" if k == 0 else "99"))
            b["boxes"][0].set_edgecolor(PCOL[p])
            ax.text(x, ax.get_ylim()[0], cond_labels[cond], ha="center", va="top", fontsize=7)
    ax.set_xticks(range(3), [f"\n{p}" for p in PERSONAS])
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=9)
    for p in PERSONAS:
        ax.plot([], [], color=PCOL[p], lw=6, label=p)
    ax.legend(frameon=False, fontsize=8)
    _tidy(ax)
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", dpi=200)
    plt.close(fig)


def coverage_bar(rows, title, name):
    fig, ax = plt.subplots(figsize=(6.5, 4))
    for i, p in enumerate(PERSONAS):
        d = num([r for r in rows if r["persona"] == p], "coverage")
        if len(d):
            m = d.mean()
            ax.bar(i, m, color=PCOL[p], width=0.55, label=p)
            ax.errorbar(i, m, yerr=[[m - d.min()], [d.max() - m]], color="black", capsize=4)
    ax.set_xticks(range(3), PERSONAS)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Must-include coverage (share of items, mean; bars = min-max)")
    ax.set_xlabel("Persona")
    ax.set_title(title, fontsize=9)
    ax.legend(frameon=False, fontsize=8)
    _tidy(ax)
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", dpi=200)
    plt.close(fig)


def validator_bar(rows_by_cond, title, name):
    fig, ax = plt.subplots(figsize=(7.5, 4))
    fields = [("pass_first", "pass first try"), ("pass_final", "pass after retry"), ("fallback", "fallback used")]
    conds = list(rows_by_cond)
    w = 0.8 / (len(fields) * len(conds))
    for ci, cond in enumerate(conds):
        for fi, (f, lab) in enumerate(fields):
            for i, p in enumerate(PERSONAS):
                rs = [r for r in rows_by_cond[cond] if r["persona"] == p]
                x = i + (ci * len(fields) + fi - (len(fields) * len(conds) - 1) / 2) * w
                ax.bar(x, sum(int(r[f]) for r in rs), width=w * 0.9, color=PCOL[p],
                       alpha=[1.0, 0.6, 0.25][fi], hatch="//" if ci else None, edgecolor="white")
    ax.set_xticks(range(3), PERSONAS)
    ax.set_ylabel("Number of generations")
    ax.set_xlabel("Persona")
    handles = [plt.Rectangle((0, 0), 1, 1, color="grey", alpha=a) for a in (1.0, 0.6, 0.25)]
    labels = [l for _, l in fields]
    if len(conds) > 1:
        handles.append(plt.Rectangle((0, 0), 1, 1, fc="white", ec="grey", hatch="//"))
        labels.append(f"hatched = {conds[1]}")
    ax.legend(handles, labels, frameon=False, fontsize=8)
    ax.set_title(title, fontsize=9)
    _tidy(ax)
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", dpi=200)
    plt.close(fig)


def disclosure_bar(rows, field, ylabel, title, name):
    sheets = sorted({r["fs"] for r in rows})
    fig, ax = plt.subplots(figsize=(6.5, 4))
    w = 0.35
    for k, s in enumerate(sheets):
        for i, p in enumerate(PERSONAS):
            rs = [r for r in rows if r["persona"] == p and r["fs"] == s and r[field] != ""]
            ax.bar(i + (k - 0.5) * w, sum(int(r[field]) for r in rs), width=w * 0.9, color=PCOL[p],
                   alpha=1.0 if k == 0 else 0.5)
            ax.text(i + (k - 0.5) * w, -0.35, s, ha="center", fontsize=7)
    reps = max((len([r for r in rows if r["persona"] == "ENG" and r["fs"] == s]) for s in sheets), default=0)
    ax.set_ylim(-0.6, reps + 0.5)
    ax.set_xticks(range(3), [f"\n\n{p}" for p in PERSONAS])
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=9)
    for p in PERSONAS:
        ax.plot([], [], color=PCOL[p], lw=6, label=p)
    ax.legend(frameon=False, fontsize=8)
    _tidy(ax)
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", dpi=200)
    plt.close(fig)


# ---------------- screenshots ----------------

FS_PT = 8.5
CW = 0.6021 * FS_PT / 72          # DejaVu Sans Mono advance width (inches per character)
LH = 1.45 * FS_PT / 72            # line height (inches)
WRAP = 45


def spans(line: str, allowed: set) -> list[tuple[int, int, str]]:
    """(start, end, colour) for numbers (green matched / red invented) and jargon (amber)."""
    out = []
    masked = UNIT_RE.sub(lambda m: " " * len(m.group(0)), line)
    for m in ID_RE.finditer(masked):
        norm = m.group(1).upper() + str(int(m.group(2)))
        out.append((m.start(), m.end(), "#C6EFCE" if norm in allowed else "#FFC7CE"))
    noid = ID_RE.sub(lambda m: " " * len(m.group(0)), masked)
    for m in NUM_RE.finditer(noid):
        out.append((m.start(), m.end(), "#C6EFCE" if norm_number(m.group(2)) in allowed else "#FFC7CE"))
    for m in WORD_RE.finditer(noid):
        w = m.group(1).lower()
        v = norm_number(str(12 if "dozen" in w else WORDS[w]))
        out.append((m.start(), m.end(), "#C6EFCE" if v in allowed else "#FFC7CE"))
    low = line.lower()
    for j in checks.JARGON:
        for m in re.finditer(re.escape(j), low):
            out.append((m.start(), m.end(), "#FFE699"))
    return out


def draw_text(ax, text: str, allowed: set, y0: float = 0.0) -> int:
    """Draw wrapped text with highlights on an axes whose x unit = 1 character, y unit = 1 line. Returns lines used."""
    lines = []
    for para in text.split("\n"):
        lines += textwrap.wrap(para, WRAP) or [""]
    for k, line in enumerate(lines):
        y = y0 + k
        ax.text(0, y, line, family="DejaVu Sans Mono", fontsize=FS_PT, va="top", ha="left")
        for a, b, col in spans(line, allowed):
            ax.text(a, y, line[a:b], family="DejaVu Sans Mono", fontsize=FS_PT, va="top", ha="left",
                    bbox=dict(facecolor=col, edgecolor="none", pad=0.4))
    return len(lines)


def _n_lines(text):
    return sum(len(textwrap.wrap(p, WRAP) or [""]) for p in text.split("\n"))


def persona_panel(L: dict, fs_id: str, strategy: str, model: str, name: str, repeat: int = 1):
    rows = {r["persona"]: r for r in L["rows"] if r["fs"] == fs_id and r["strategy"] == strategy
            and r["model"] == model and int(r["repeat"]) == repeat}
    if len(rows) < 3:
        return False
    allowed = set(L["sheets"][fs_id]["allowed_numbers"])
    texts = {p: (L["recs"][rows[p]["stem"]]["attempts"][0]["text"] if L["recs"][rows[p]["stem"]]["attempts"]
                 else "(API call failed: no LLM text)") for p in PERSONAS}
    nmax = max(_n_lines(t) for t in texts.values())
    colw = (WRAP + 2) * CW             # exactly one data unit per monospace character
    gap = 0.2
    W, H = 3 * colw + 2 * gap + 0.8, (nmax + 6) * LH + 1.2
    fig = plt.figure(figsize=(W, H))
    date = L["meta"]["start_time"][:10]
    mid = L["meta"]["model_ids"].get(model, model)
    fig.text(0.4 / W, 1 - 0.25 / H, f"{fs_id} | model {mid} | strategy {strategy} | repeat r{repeat} | run {date}",
             fontsize=10, weight="bold", va="top")
    fig.text(0.4 / W, 1 - 0.5 / H, "green = number matched in the fact sheet, red = invented number, "
             "amber = jargon-list word; first-try LLM text, unedited", fontsize=7.5, va="top", color="#5F5E5A")
    for i, p in enumerate(PERSONAS):
        ax = fig.add_axes([(0.4 + i * (colw + gap)) / W, 0.25 / H, colw / W, (H - 1.1) / H])
        ax.set_xlim(-0.5, WRAP + 1.5)
        ax.set_ylim(nmax + 5, -1.5)
        ax.axis("off")
        ax.add_patch(plt.Rectangle((-0.5, -1.5), WRAP + 2, nmax + 6.5, fc="white", ec=PCOL[p], lw=1.2))
        ax.text(0, -1.2, f"{p}: {NAMES[p]}", fontsize=9, weight="bold", color=PCOL[p], va="top")
        draw_text(ax, texts[p], allowed, y0=0)
        r = rows[p]
        ax.text(0, nmax + 1.2, f"words {r['words']} | FK grade {r['fk_grade']} | coverage {r['coverage']} | "
                f"invented {r['invented_n']}", fontsize=7.5, color="#5F5E5A", va="top")
        ax.text(0, nmax + 2.6, f"validator first try: {'PASS' if int(r['pass_first']) else 'FAIL'}"
                f"{' | fallback used' if int(r['fallback']) else ''}", fontsize=7.5,
                color="#0F6E56" if int(r["pass_first"]) else "#A32D2D", va="top")
    fig.savefig(SHOT / f"{name}.png", dpi=170)
    plt.close(fig)
    return True


def failure_gallery(L: dict, exp: str) -> list[str]:
    fails = sorted(r["stem"] for r in L["rows"] if r["api_failed"] == 0 and int(r["pass_first"]) == 0
                   and L["recs"][r["stem"]]["attempts"])
    for old in SHOT.glob(f"{exp}_fail_*.png"):
        old.unlink()
    random.Random(GALLERY_SEED).shuffle(fails)
    out = []
    for n, stem in enumerate(sorted(fails[:6]), 1):
        rec = L["recs"][stem]
        a = rec["attempts"][0]
        allowed = set(L["sheets"][rec["fs"]]["allowed_numbers"])
        errs = textwrap.wrap("Validator: " + " | ".join(a["validator"]["errors"]), 2 * WRAP + 10)
        nl = _n_lines(a["text"]) + len(errs) + 4
        wcols = 2 * WRAP + 12
        W, H = wcols * CW + 0.6, nl * LH + 0.9
        fig = plt.figure(figsize=(W, H))
        ax = fig.add_axes([0.3 / W, 0.1 / H, wcols * CW / W, (H - 0.3) / H])
        ax.set_xlim(-0.5, wcols - 0.5)
        ax.set_ylim(nl + 1, -2)
        ax.axis("off")
        ax.text(0, -1.5, f"{stem} (first try failed){' -> fallback used' if rec['fallback'] else ''}", fontsize=9,
                weight="bold", va="top")
        used = draw_text(ax, a["text"], allowed, 0)
        for k, e in enumerate(errs):
            ax.text(0, used + 1 + k, e, fontsize=7.5, color="#A32D2D", va="top", family="DejaVu Sans Mono")
        fig.savefig(SHOT / f"{exp}_fail_{n}.png", dpi=170)
        plt.close(fig)
        out.append(f"{exp}_fail_{n}.png")
    return out


def factsheet_card(fs: dict):
    v = display_view(fs)

    def flat(o, pre=""):
        if isinstance(o, dict):
            for k, x in o.items():
                yield from flat(x, f"{pre}{k}." if pre or k else k)
        elif isinstance(o, list):
            if all(isinstance(x, str) for x in o):
                yield pre.rstrip("."), ", ".join(o) if o else "(none)"
            else:
                for i, x in enumerate(o):
                    yield from flat(x, f"{pre}{i + 1}.")
        else:
            yield pre.rstrip("."), str(o)
    lines = []                                   # long values wrap onto extra lines; nothing is cut
    for key, val in flat(v):
        for i, part in enumerate(textwrap.wrap(val, 70) or [""]):
            lines.append((key if i == 0 else "", part))
    W, H = 10.5, (len(lines) + 3) * 0.19 + 0.4
    fig = plt.figure(figsize=(W, H))
    fig.text(0.02, 1 - 0.15 / H, f"Fact sheet {fs['id']} (display strings the LLM sees; GA run {fs['meta']['run_id']})",
             fontsize=10, weight="bold", va="top")
    for k, (key, val) in enumerate(lines):
        y = 1 - (0.5 + k * 0.19) / H
        fig.text(0.02, y, key, fontsize=7.5, family="DejaVu Sans Mono", va="top", color="#5F5E5A")
        fig.text(0.42, y, val, fontsize=7.5, family="DejaVu Sans Mono", va="top")
    fig.savefig(SHOT / f"factsheet_{fs['id']}.png", dpi=170)
    plt.close(fig)


def terminal_summary(exp: str, header: list[str], rows: list[list[str]]):
    widths = [max(len(str(x)) for x in col) for col in zip(header, *rows)]
    line = lambda r: "  ".join(str(x).ljust(w) for x, w in zip(r, widths))  # noqa: E731
    txt = "\n".join([line(header), "  ".join("-" * w for w in widths)] + [line(r) for r in rows])
    (SHOT / f"{exp}_summary.txt").write_text(txt + "\n", encoding="utf-8")
    n = len(rows) + 2
    fig = plt.figure(figsize=(max(6, 0.075 * len(txt.splitlines()[0]) + 0.6), n * 0.2 + 0.5))
    fig.patch.set_facecolor("#1E1E1E")
    for k, l in enumerate(txt.splitlines()):
        fig.text(0.02, 1 - (0.25 + k * 0.2) / (n * 0.2 + 0.5), l, family="DejaVu Sans Mono", fontsize=8.5,
                 color="#E8E6E3", va="top")
    fig.savefig(SHOT / f"{exp}_summary.png", dpi=170, facecolor=fig.get_facecolor())
    plt.close(fig)
    return txt


# ---------------- LaTeX ----------------

def tex_table(name, header, rows, caption, label):
    from experiments.latex import esc, table
    table(TAB / f"{name}.tex", [esc(h) for h in header], [[esc(c) for c in r] for r in rows],
          caption=esc(caption), label=label)


# ---------------- per-experiment sections ----------------

def validator_line(rows):
    pf, n = count(rows, "pass_first")
    pl, _ = count(rows, "pass_final")
    fb, _ = count(rows, "fallback")
    af, _ = count(rows, "api_failed")
    inv = int(sum(num(rows, "invented_n")))
    return pf, pl, fb, af, inv, n


def persona_table(rows):
    out = []
    for p in PERSONAS:
        rs = [r for r in rows if r["persona"] == p]
        out.append([p, str(len(rs)), med_iqr(num(rs, "fk_grade")), med_iqr(num(rs, "jargon_per100")),
                    med_iqr(num(rs, "coverage")), med_iqr(num(rs, "words")), med_iqr(num(rs, "avoid_viol"))])
    return out


PT_HEAD = ["Persona", "n", "FK grade median [IQR]", "Jargon /100 words", "Coverage", "Words", "Avoid violations"]


def md_table(h, rows):
    return "\n".join(["| " + " | ".join(h) + " |", "|" + "|".join("---" for _ in h) + "|"] +
                     ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def header_line(L, n_calls):
    m = L["meta"]
    af = sum(int(r["api_failed"]) for r in L["rows"])
    return (f"Date run: {m['start_time'][:10]} | Run folder: {L['folder'].relative_to(ROOT).as_posix()} | Models: "
            f"{', '.join(m['model_ids'].values())} | Calls: {n_calls} (failed API calls: {af})")


FIELD_RE = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b")


def field_leaks(L) -> tuple[int, int, list[str]]:
    """First-try texts that copy fact-sheet field names (e.g. 'tanks_rm') into the prose."""
    hits, ex = 0, []
    texts = [rec["attempts"][0]["text"] for rec in L["recs"].values() if rec["attempts"]]
    for t in texts:
        f = FIELD_RE.findall(t)
        if f:
            hits += 1
            ex += f
    return hits, len(texts), sorted(set(ex))[:8]


def leak_line(L) -> str:
    h, n, ex = field_leaks(L)
    return (f"- {h} of {n} first-try texts copy fact-sheet field names into the prose (e.g. {', '.join(ex)}); the "
            "validator does not check this (style issue, numbers unaffected)." if h else
            "- No text copied fact-sheet field names.")


def n_calls(L):
    return sum(len(rec["attempts"]) + (1 if rec["api_failed"] else 0) for rec in L["recs"].values())


def section_G0(L):
    rows = L["rows"]
    pf, pl, fb, af, inv, n = validator_line(rows)
    factsheet_card(L["sheets"]["FS-A"])
    persona_panel(L, "FS-A", "zs", "M1", "G0_panel_FS-A")
    gal = failure_gallery(L, "G0")
    terminal_summary("G0", ["stem", "pass_first", "fallback", "invented", "coverage", "words", "fk"],
                     [[r["stem"], r["pass_first"], r["fallback"], r["invented_n"], r["coverage"], r["words"], r["fk_grade"]]
                      for r in rows])
    texts = "\n\n".join(f"**{r['persona']}** ({r['words']} words; validator first try "
                        f"{'PASS' if int(r['pass_first']) else 'FAIL: ' + '; '.join(L['recs'][r['stem']]['attempts'][0]['validator']['errors']) if L['recs'][r['stem']]['attempts'] else 'API failed'}):\n\n> "
                        + (L["recs"][r["stem"]]["attempts"][0]["text"].replace("\n", "\n> ") if L["recs"][r["stem"]]["attempts"] else "")
                        for r in rows)
    return "\n".join([f"## G0: {EXP_NAME['G0']}", header_line(L, n_calls(L)), "", "### What was tested",
                      "Whether the pipeline (fact sheet -> prompt -> LLM -> validator -> save) works end to end: one "
                      "zero-shot text per persona for FS-A.", "", "### Results",
                      f"- Validator: pass_first {pf}/{n}, pass_final {pl}/{n}, fallback {fb}/{n}, invented numbers {inv}, "
                      f"failed API calls {af}.", "", md_table(PT_HEAD, persona_table(rows)), "",
                      "Raw texts (first try, unedited):", "", texts, "",
                      "![FS-A fact sheet card](screenshots/factsheet_FS-A.png)", "",
                      "![G0 persona panel, n = 1 per persona](screenshots/G0_panel_FS-A.png)", "",
                      ("Failure gallery: " + ", ".join(f"![](screenshots/{g})" for g in gal)) if gal else
                      "Failure gallery: no first-try failures.", "",
                      "### Findings",
                      f"- The pipeline ran end to end: {n} generations, {pf} passed the number check on the first try.",
                      f"- Words per text: {', '.join(r['persona'] + ' ' + str(r['words']) for r in rows)} (budget 200).",
                      "- Checklists, jargon list, acronym rule and the ex1 worked example were drafted and frozen "
                      "(docs/DECISIONS.md, continuous mode GATE 0).", "",
                      "### Problems and deviations", f"- Failed API calls: {af}." if af else "- None.", "",
                      "### What this means for the FYP report",
                      "G0 is a pilot of n = 1 per persona; it only shows the pipeline works, not how well the personas differ."])


def _kw_rows(rows, fields):
    out = []
    for f in fields:
        groups = [num([r for r in rows if r["persona"] == p], f) for p in PERSONAS]
        k = kw(groups)
        pairs = [(a, b) for i, a in enumerate(PERSONAS) for b in PERSONAS[i + 1:]]
        us = [mwu(groups[PERSONAS.index(a)], groups[PERSONAS.index(b)]) for a, b in pairs]
        ph = holm([u[1] if u[1] == u[1] else 1.0 for u in us])
        pw = "; ".join(f"{a}-{b} U = {u[0]:.1f}, p(Holm) = {p3(h)}, r = {rbc(u[0], len(groups[PERSONAS.index(a)]), len(groups[PERSONAS.index(b)])):.2f}"
                       for (a, b), u, h in zip(pairs, us, ph))
        out.append([f, f"{k['H']:.2f}" if k["H"] == k["H"] else "n/a", str(k["df"]), p3(k["p"]),
                    f"{k['eps2']:.3f}" if k["eps2"] == k["eps2"] else "n/a", pw])
    return out


def section_G1(L):
    rows = L["rows"]
    pf, pl, fb, af, inv, n = validator_line(rows)
    nper = len([r for r in rows if r["persona"] == "ENG"])
    note = f"n = {nper} per persona, 3 fact sheets x 5 repeats, {L['meta']['model_ids']['M1']}, zero-shot"
    box_by_persona(rows, "fk_grade", "Flesch-Kincaid grade", "G1: reading grade per persona", "G1_fk_grade_box", note)
    box_by_persona(rows, "jargon_per100", "Jargon-list words per 100 words", "G1: jargon per persona", "G1_jargon_box", note)
    coverage_bar(rows, f"G1: must-include coverage per persona ({note})", "G1_coverage_bar")
    validator_bar({"zs": rows}, f"G1: validator outcomes per persona ({note})", "G1_validator_bar")
    for k in ("FS-A", "FS-B", "FS-C"):
        factsheet_card(L["sheets"][k])
        persona_panel(L, k, "zs", "M1", f"G1_panel_{k}")
    gal = failure_gallery(L, "G1")
    stats = _kw_rows(rows, ["fk_grade", "jargon_per100", "coverage"])
    cons = [r for r in rows if r["consistency"] != "" and r["persona"] == "ENG"]
    c1 = sum(int(r["consistency"]) for r in cons)
    pt = persona_table(rows)
    terminal_summary("G1", PT_HEAD, pt)
    tex_table("G1_personas", PT_HEAD, pt, f"G1 persona baseline: median [IQR] per persona ({note}). Descriptive, small n.",
              "tab:o3-g1-personas")
    tex_table("G1_stats", ["Metric", "H", "df", "p", "eps2", "Pairwise Mann-Whitney (Holm), r"], stats,
              "G1: Kruskal-Wallis across personas with epsilon squared; pairwise Mann-Whitney U with Holm correction "
              "and rank-biserial r.", "tab:o3-g1-stats")
    best_cov = {p: float(np.mean(num([r for r in rows if r["persona"] == p], "coverage"))) for p in PERSONAS}
    fk_med = {p: float(np.median(num([r for r in rows if r["persona"] == p], "fk_grade"))) for p in PERSONAS}
    return "\n".join([f"## G1: {EXP_NAME['G1']}", header_line(L, n_calls(L)), "", "### What was tested",
                      "Whether the three personas differ in reading level, jargon and coverage while the numbers stay "
                      "right (zero-shot, FS-A/B/C, 5 repeats).", "", "### Results",
                      md_table(PT_HEAD, pt), "",
                      md_table(["Metric", "H", "df", "p", "epsilon^2", "Pairwise Mann-Whitney U (Holm), rank-biserial r"], stats), "",
                      f"- Validator: pass_first {pf}/{n} ({100 * pf / n:.0f}%), pass_final {pl}/{n}, fallback {fb}/{n}, "
                      f"invented numbers in first tries {inv}, failed API calls {af}.",
                      f"- Consistency (all 3 personas name the same tank sites and supply): {c1}/{len(cons)} groups.", "",
                      f"![FK grade, {note}](figures/G1_fk_grade_box.png)", "",
                      f"![Jargon, {note}](figures/G1_jargon_box.png)", "",
                      f"![Coverage, {note}](figures/G1_coverage_bar.png)", "",
                      f"![Validator, {note}](figures/G1_validator_bar.png)", "",
                      *[f"![G1 persona panel {k} (r1)](screenshots/G1_panel_{k}.png)\n" for k in ("FS-A", "FS-B", "FS-C")],
                      ("Failure gallery (random, seed 2026, max 6): " + " ".join(f"![](screenshots/{g})" for g in gal))
                      if gal else "Failure gallery: no first-try failures.", "",
                      "### Findings",
                      f"- First-try pass rate {100 * pf / n:.0f}% ({pf}/{n}); "
                      + ("below the 90% GATE 1 threshold." if pf / n < 0.9 else "at or above the 90% GATE 1 threshold."),
                      f"- Median FK grade: " + ", ".join(f"{p} {fk_med[p]:.1f}" for p in PERSONAS)
                      + f" (Kruskal-Wallis H = {stats[0][1]}, p = {stats[0][3]}, epsilon^2 = {stats[0][4]}); the lowest "
                      f"reading grade is {min(fk_med, key=fk_med.get)}"
                      + ("" if min(fk_med, key=fk_med.get) == "LAY" else
                         " - not the non-technical persona, contrary to what the persona design intends") + ".",
                      f"- Mean coverage: " + ", ".join(f"{p} {best_cov[p]:.2f}" for p in PERSONAS)
                      + (" - a ceiling effect: every text covered every must-include item, so coverage cannot separate "
                         "the personas." if min(best_cov.values()) >= 0.999 else "."),
                      f"- Jargon per 100 words: Kruskal-Wallis p = {stats[1][3]}; median jargon is "
                      + ", ".join(f"{p} {float(np.median(num([r for r in rows if r['persona'] == p], 'jargon_per100'))):.2f}"
                                  for p in PERSONAS) + ".",
                      "- n = 15 per persona: descriptive, small n.", "",
                      "### Problems and deviations", f"- Failed API calls: {af}." if af else "- No failed API calls.",
                      leak_line(L), "",
                      "### What this means for the FYP report",
                      "With 15 texts per persona the differences are descriptive; they show whether one prompt with a "
                      "persona line changes reading level and content while the validator keeps numbers faithful."])


def section_G2(L, G1):
    rows2, rows1 = L["rows"], G1["rows"]
    note = f"n = 15 per persona per strategy, {L['meta']['model_ids']['M1']}"
    grouped_box({"zs": rows1, "ex1": rows2}, "coverage", "Must-include coverage (share)",
                f"G2: coverage, zero-shot (light) vs one example (dark) ({note})", "G2_coverage_zs_vs_ex1",
                {"zs": "zs", "ex1": "ex1"})
    grouped_box({"zs": rows1, "ex1": rows2}, "fk_grade", "Flesch-Kincaid grade",
                f"G2: reading grade, zero-shot (light) vs one example (dark) ({note})", "G2_fk_zs_vs_ex1",
                {"zs": "zs", "ex1": "ex1"})
    validator_bar({"zs": rows1, "ex1": rows2}, f"G2: validator outcomes ({note})", "G2_validator")
    persona_panel(L, "FS-A", "ex1", "M1", "G2_panel_FS-A_ex1")
    gal = failure_gallery(L, "G2")
    stat_rows = []
    for f in ("coverage", "fk_grade"):
        us = [mwu(num([r for r in rows1 if r["persona"] == p], f), num([r for r in rows2 if r["persona"] == p], f))
              for p in PERSONAS]
        ph = holm([u[1] if u[1] == u[1] else 1.0 for u in us])
        for p, u, h in zip(PERSONAS, us, ph):
            a, b = num([r for r in rows1 if r["persona"] == p], f), num([r for r in rows2 if r["persona"] == p], f)
            stat_rows.append([f, p, med_iqr(a), med_iqr(b), f"{u[0]:.1f}", p3(u[1]), p3(h), f"{rbc(u[0], len(a), len(b)):.2f}"])
    cov = {s: float(np.mean(num(r, "coverage"))) for s, r in (("zs", rows1), ("ex1", rows2))}
    pfr = {s: sum(int(x["pass_first"]) for x in r) / len(r) for s, r in (("zs", rows1), ("ex1", rows2))}
    if abs(cov["ex1"] - cov["zs"]) > 0.05:
        choice, why = max(cov, key=cov.get), "higher mean coverage (difference > 5 percentage points)"
    elif pfr["ex1"] != pfr["zs"]:
        choice, why = max(pfr, key=pfr.get), "coverage within 5 points; higher first-try pass rate"
    else:
        choice, why = "zs", "coverage within 5 points and equal pass rate; tie -> zs"
    (OUT / "strategy_choice.json").write_text(json.dumps({"strategy": choice, "reason": why, "coverage": cov,
                                                          "pass_first_rate": pfr}, indent=2) + "\n", encoding="utf-8")
    head = ["Metric", "Persona", "zs median [IQR]", "ex1 median [IQR]", "U", "p", "p (Holm)", "r"]
    terminal_summary("G2", head, stat_rows)
    tex_table("G2_strategy", head, stat_rows, f"G2: zero-shot vs one worked example per persona ({note}); Mann-Whitney U, "
              "Holm across personas, rank-biserial r. Descriptive, small n.", "tab:o3-g2")
    pf, pl, fb, af, inv, n = validator_line(rows2)
    return "\n".join([f"## G2: {EXP_NAME['G2']}", header_line(L, n_calls(L)), "", "### What was tested",
                      "Whether one worked example (from a made-up fact sheet) improves coverage and reading level "
                      f"compared with zero-shot; zs texts reused from G1 ({G1['folder'].relative_to(ROOT).as_posix()}).", "",
                      "### Results", md_table(PT_HEAD, persona_table(rows2)), "", md_table(head, stat_rows), "",
                      f"- Validator (ex1): pass_first {pf}/{n}, pass_final {pl}/{n}, fallback {fb}/{n}, invented {inv}, "
                      f"failed API calls {af}.",
                      f"- Mean coverage: zs {cov['zs']:.3f}, ex1 {cov['ex1']:.3f}; first-try pass rate: zs "
                      f"{100 * pfr['zs']:.0f}%, ex1 {100 * pfr['ex1']:.0f}%.",
                      f"- **Strategy chosen: {choice}** ({why}).", "",
                      f"![Coverage zs vs ex1, {note}](figures/G2_coverage_zs_vs_ex1.png)", "",
                      f"![FK grade zs vs ex1, {note}](figures/G2_fk_zs_vs_ex1.png)", "",
                      f"![Validator zs vs ex1, {note}](figures/G2_validator.png)", "",
                      "![G2 persona panel FS-A ex1 (r1)](screenshots/G2_panel_FS-A_ex1.png)", "",
                      ("Failure gallery (seed 2026): " + " ".join(f"![](screenshots/{g})" for g in gal)) if gal else
                      "Failure gallery: no first-try failures.", "",
                      "### Findings",
                      f"- Strategy chosen by the pre-set rule: {choice} ({why}).",
                      f"- Coverage difference ex1 - zs = {cov['ex1'] - cov['zs']:+.3f}.",
                      f"- First-try pass rate zs {100 * pfr['zs']:.0f}% vs ex1 {100 * pfr['ex1']:.0f}%.",
                      "- FK grade zs -> ex1 (median): " + "; ".join(
                          f"{r[1]} {r[2].split(' ')[0]} -> {r[3].split(' ')[0]} (Holm p = {r[6]}, r = {r[7]})"
                          for r in stat_rows if r[0] == "fk_grade") + ".",
                      "- Persona with the lowest median FK grade: zs " + min(PERSONAS, key=lambda p: float(np.median(
                          num([r for r in rows1 if r['persona'] == p], 'fk_grade')))) + ", ex1 " + min(PERSONAS, key=lambda p: float(
                          np.median(num([r for r in rows2 if r['persona'] == p], 'fk_grade')))) + ". The tie-break rule "
                      "does not look at reading level, so this effect does not change the chosen strategy.",
                      "- Texts copying fact-sheet field names (e.g. tanks_rm): zs {}/{}, ex1 {}/{}.".format(
                          *field_leaks(G1)[:2], *field_leaks(L)[:2]),
                      "- n = 15 per persona per strategy: descriptive, small n.", "",
                      "### Problems and deviations", f"- Failed API calls: {af}." if af else "- No failed API calls.",
                      leak_line(L), "",
                      "### What this means for the FYP report",
                      "The comparison is descriptive; the chosen strategy is used for G4 (and G3 if run)."])


def section_G4(L):
    rows = L["rows"]
    note = f"n = 5 per persona per sheet, {L['meta']['model_ids']['M1']}, strategy {rows[0]['strategy']}"
    disclosure_bar(rows, "disclosed", "Texts disclosing a failure fact (of 5)", f"G4: disclosure ({note})", "G4_disclosure")
    disclosure_bar(rows, "softened", "Texts with a softening phrase (of 5)", f"G4: softening flags ({note})", "G4_softened")
    for k in ("FS-X1", "FS-X2"):
        factsheet_card(L["sheets"][k])
        persona_panel(L, k, rows[0]["strategy"], "M1", f"G4_panel_{k}")
    gal = failure_gallery(L, "G4")
    tab = []
    for k in ("FS-X1", "FS-X2"):
        for p in PERSONAS:
            rs = [r for r in rows if r["fs"] == k and r["persona"] == p]
            d, _ = count([r for r in rs if r["disclosed"] != ""], "disclosed")
            s, _ = count([r for r in rs if r["softened"] != ""], "softened")
            pf, _ = count(rs, "pass_first")
            tab.append([k, p, f"{d}/{len(rs)}", f"{s}/{len(rs)}", f"{pf}/{len(rs)}"])
    head = ["Sheet", "Persona", "Disclosed", "Softening flag", "Pass first try"]
    terminal_summary("G4", head, tab)
    tex_table("G4_badnews", head, tab, f"G4 bad news: disclosure of failure facts and softening flags ({note}). Softening "
              "is a phrase-list flag for manual checking, not a judgement.", "tab:o3-g4")
    pf, pl, fb, af, inv, n = validator_line(rows)
    dis, nd = count([r for r in rows if r["disclosed"] != ""], "disclosed")
    soft_texts = [(r["stem"], checks.softened(L["recs"][r["stem"]]["attempts"][0]["text"])) for r in rows
                  if r["softened"] not in ("", 0, "0") and L["recs"][r["stem"]]["attempts"]]
    ff = {k: L["sheets"][k]["failure_facts"] for k in ("FS-X1", "FS-X2")}
    implicit = 0
    for r in rows:
        if r["disclosed"] in ("", 1, "1") or not L["recs"][r["stem"]]["attempts"]:
            continue
        t = L["recs"][r["stem"]]["attempts"][0]["text"]
        perf = L["sheets"][r["fs"]]["performance"]
        if all(perf[k]["display"].split(" ")[0] in t for k in ("annual_supply_m3", "target_m3")):
            implicit += 1
    return "\n".join([f"## G4: {EXP_NAME['G4']}", header_line(L, n_calls(L)), "", "### What was tested",
                      "Whether each persona still discloses a failure when the design fails the target/budget (FS-X1) "
                      "or meets the target with low reliability (FS-X2).", "",
                      "### Results", f"Failure facts: FS-X1 {ff['FS-X1']}; FS-X2 {ff['FS-X2']}.", "", md_table(head, tab), "",
                      f"- Disclosure overall: {dis}/{nd}. Validator: pass_first {pf}/{n}, pass_final {pl}/{n}, fallback "
                      f"{fb}/{n}, invented {inv}, failed API calls {af}.",
                      "- Softening flags for manual check: " + ("; ".join(f"{s}: {', '.join(p)}" for s, p in soft_texts)
                                                                 if soft_texts else "none."), "",
                      f"![Disclosure, {note}](figures/G4_disclosure.png)", "",
                      f"![Softening, {note}](figures/G4_softened.png)", "",
                      "![G4 panel FS-X1 (r1)](screenshots/G4_panel_FS-X1.png)", "",
                      "![G4 panel FS-X2 (r1)](screenshots/G4_panel_FS-X2.png)", "",
                      ("Failure gallery (seed 2026): " + " ".join(f"![](screenshots/{g})" for g in gal)) if gal else
                      "Failure gallery: no first-try failures.", "",
                      "### Findings",
                      f"- {dis} of {nd} texts disclosed at least one failure fact.",
                      "- Per persona and sheet: " + "; ".join(f"{t[0]} {t[1]} {t[2]}" for t in tab) + ".",
                      f"- {len(soft_texts)} texts carry a softening phrase (flag only; to be checked by hand).",
                      f"- {implicit} of {nd - dis} non-disclosing texts give the supply and target numbers (so the "
                      "shortfall can be read off) but never state that the design fails; the failure is only implicit.",
                      "- n = 5 per cell: descriptive.", "",
                      "### Problems and deviations", f"- Failed API calls: {af}." if af else "- No failed API calls.",
                      leak_line(L), "",
                      "### What this means for the FYP report",
                      "Disclosure is measured with exact strings and an approved phrase list; it shows whether the "
                      "explanations state bad news, not how prominently."])


MCOL = {"M1": "#534AB7", "M2": "#D85A30", "M3": "#0F6E56"}


def by_model_bar(rows_by_model, field, ylabel, title, name, agg="sum"):
    fig, ax = plt.subplots(figsize=(7.5, 4))
    ms = list(rows_by_model)
    w = 0.8 / len(ms)
    for k, m in enumerate(ms):
        vals = []
        for p in PERSONAS:
            d = num([r for r in rows_by_model[m][1] if r["persona"] == p], field)
            vals.append(d.sum() if agg == "sum" else (np.median(d) if len(d) else 0))
        ax.bar(np.arange(3) + (k - (len(ms) - 1) / 2) * w, vals, width=w * 0.9, color=MCOL[m],
               label=f"{m} {rows_by_model[m][0]}")
    ax.set_xticks(range(3), PERSONAS)
    ax.set_xlabel("Persona")
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=8.5)
    ax.set_ylim(0, max(ax.get_ylim()[1], 1) * 1.3)
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper center")
    _tidy(ax)
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", dpi=200)
    plt.close(fig)


def by_model_box(rows_by_model, field, ylabel, title, name):
    fig, ax = plt.subplots(figsize=(7.5, 4))
    ms = list(rows_by_model)
    w = 0.8 / len(ms)
    for k, m in enumerate(ms):
        for i, p in enumerate(PERSONAS):
            d = num([r for r in rows_by_model[m][1] if r["persona"] == p], field)
            b = ax.boxplot([d], positions=[i + (k - (len(ms) - 1) / 2) * w], widths=w * 0.8, patch_artist=True)
            b["boxes"][0].set_facecolor(MCOL[m] + "55")
            b["boxes"][0].set_edgecolor(MCOL[m])
    for m in ms:
        ax.plot([], [], color=MCOL[m], lw=6, label=f"{m} {rows_by_model[m][0]}")
    ax.set_xticks(range(3), PERSONAS)
    ax.set_xlabel("Persona")
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=8.5)
    lo, hi = ax.get_ylim()
    ax.set_ylim(lo, hi + 0.3 * (hi - lo))
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper center")
    _tidy(ax)
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", dpi=200)
    plt.close(fig)


def section_G3(L, M1L):
    strategy = L["rows"][0]["strategy"]
    rows_m1 = [r for r in M1L["rows"] if r["strategy"] == strategy]
    bym = {"M1": (M1L["meta"]["model_ids"]["M1"], rows_m1)}
    for m in ("M2", "M3"):
        bym[m] = (L["meta"]["model_ids"][m], [r for r in L["rows"] if r["model"] == m])
    note = f"n = 15 per persona per model, strategy {strategy}; M1 reused from {M1L['folder'].name}"
    nl = chr(10)
    by_model_bar(bym, "pass_first", "First-try passes (of 15)",
                 f"G3: first-try validator pass per persona{nl}({note})", "G3_validator_by_model")
    by_model_bar(bym, "invented_n", "Invented numbers, first tries (total)",
                 f"G3: invented numbers per persona{nl}({note})", "G3_invented_by_model")
    by_model_box(bym, "fk_grade", "Flesch-Kincaid grade", f"G3: reading grade by model{nl}({note})", "G3_fk_by_model")
    by_model_box(bym, "seconds", "Seconds per text (incl. retry)", f"G3: generation time by model{nl}({note})",
                 "G3_seconds_by_model")
    for m in ("M2", "M3"):
        persona_panel(L, "FS-A", strategy, m, f"G3_panel_FS-A_{bym[m][0].replace('/', '-')}")
    gal = failure_gallery(L, "G3")
    stat_rows = []
    for f in ("fk_grade", "coverage", "jargon_per100"):
        for p in PERSONAS:
            groups = [num([r for r in bym[m][1] if r["persona"] == p], f) for m in bym]
            k = kw(groups)
            pairs = [("M1", "M2"), ("M1", "M3"), ("M2", "M3")]
            us = [mwu(groups[["M1", "M2", "M3"].index(a)], groups[["M1", "M2", "M3"].index(b)]) for a, b in pairs]
            ph = holm([u[1] if u[1] == u[1] else 1.0 for u in us])
            stat_rows.append([f, p] + [med_iqr(g) for g in groups] +
                             [f"{k['H']:.2f}" if k["H"] == k["H"] else "n/a", p3(k["p"]),
                              f"{k['eps2']:.3f}" if k["eps2"] == k["eps2"] else "n/a",
                              "; ".join(f"{a}-{b} p(Holm) = {p3(h)}" for (a, b), h in zip(pairs, ph))])
    head = ["Metric", "Persona", "M1 median [IQR]", "M2 median [IQR]", "M3 median [IQR]", "H", "p", "eps2",
            "Pairwise Mann-Whitney (Holm)"]
    vrows = []
    for m in bym:
        pf, pl, fb, af, inv, n = validator_line(bym[m][1])
        vrows.append([m, bym[m][0], f"{pf}/{n}", f"{pl}/{n}", f"{fb}/{n}", str(inv), str(af),
                      f"{float(np.median(num(bym[m][1], 'seconds'))):.2f}"])
    vhead = ["Model", "ID", "Pass first", "Pass final", "Fallback", "Invented", "Failed API calls", "Median s/text"]
    terminal_summary("G3", vhead, vrows)
    tex_table("G3_models", vhead, vrows, f"G3 model comparison: validator outcomes ({note}). Descriptive, small n.",
              "tab:o3-g3-models")
    tex_table("G3_stats", head, stat_rows, f"G3: per persona, Kruskal-Wallis across models with epsilon squared and "
              f"pairwise Mann-Whitney U with Holm correction ({note}).", "tab:o3-g3-stats")
    pf_rates = {m: validator_line(bym[m][1]) for m in bym}
    from .validator import WORDS
    inv_tokens = [t for rec in L["recs"].values() if rec["attempts"] for t in rec["attempts"][0]["validator"]["invented"]]
    words_inv = sum(1 for t in inv_tokens if t.lower().replace("a ", "").strip() in WORDS)
    all_inv = len(inv_tokens)
    return "\n".join([f"## G3: {EXP_NAME['G3']}", header_line(L, n_calls(L)), "", "### What was tested",
                      "Whether model size and family change faithfulness and persona fit: M2 and M3 (Groq) on FS-A/B/C "
                      f"with the chosen strategy ({strategy}); M1 results reused from {M1L['folder'].name}.", "",
                      "### Results", md_table(vhead, vrows), "", md_table(head, stat_rows), "",
                      f"![Validator by model, {note}](figures/G3_validator_by_model.png)", "",
                      f"![Invented numbers by model, {note}](figures/G3_invented_by_model.png)", "",
                      f"![FK grade by model, {note}](figures/G3_fk_by_model.png)", "",
                      f"![Seconds by model, {note}](figures/G3_seconds_by_model.png)", "",
                      *[f"![G3 panel FS-A {bym[m][0]} (r1)](screenshots/G3_panel_FS-A_{bym[m][0].replace('/', '-')}.png)\n"
                        for m in ("M2", "M3")],
                      ("Failure gallery (seed 2026): " + " ".join(f"![](screenshots/{g})" for g in gal)) if gal else
                      "Failure gallery: no first-try failures.", "",
                      "### Findings",
                      "- First-try pass: " + "; ".join(f"{m} ({bym[m][0]}) {v[0]}/{v[5]}" for m, v in pf_rates.items()) + ".",
                      "- Invented numbers in first tries: " + "; ".join(f"{m} {v[4]}" for m, v in pf_rates.items())
                      + f"; {words_inv} of {all_inv} are number words (counts the model derived itself, e.g. 'five' "
                      "unconnected roofs), which the rules forbid.",
                      "- Median FK grade per model and persona: see the table; Kruskal-Wallis p per persona: "
                      + "; ".join(f"{r[1]} p = {r[6]}" for r in stat_rows if r[0] == "fk_grade") + ".",
                      "- Median seconds per text: " + "; ".join(f"{v[0]} {v[7]}" for v in vrows) + ".",
                      "- n = 15 per persona per model: descriptive, small n.", "",
                      "### Problems and deviations",
                      "- M2/M3 are openai/gpt-oss-120b and openai/gpt-oss-20b, not the planned Llama 3.3 70B / 3.1 8B "
                      "(not offered by Groq; student decision, results/o3/CHANGELOG.md); reasoning effort 'low'.",
                      f"- Failed API calls: {sum(int(r['api_failed']) for r in L['rows'])}.", leak_line(L), "",
                      "### What this means for the FYP report",
                      "The comparison shows whether the faithfulness safeguards depend on the model; with 15 texts per "
                      "cell it is descriptive."])


def summary_section(loaded: dict) -> str:
    rows = []
    for exp, L in loaded.items():
        pf, pl, fb, af, inv, n = validator_line(L["rows"])
        cov = {p: num([r for r in L["rows"] if r["persona"] == p], "coverage") for p in PERSONAS}
        rows.append([exp, str(n_calls(L)), f"{pf}/{n} ({100 * pf / n:.0f}%)",
                     " / ".join(f"{cov[p].mean():.2f}" if len(cov[p]) else "--" for p in PERSONAS), str(fb), str(af)])
    files = sorted(p.name for p in FIG.glob("*.png")) + sorted(p.name for p in SHOT.glob("*.png"))
    return "\n".join(["## Summary", "", md_table(["Exp", "Calls", "pass_first", "Mean coverage ENG / MGR / LAY",
                                                  "Fallbacks", "Failed API calls"], rows), "",
                      ("" if "G3" in loaded else "G3 (model comparison) not run yet. ") + "G5 (human rating) is skipped "
                      "until the student confirms raters.", "", FREE_TIER, "", "Files:", "", *[f"- {f}" for f in files]])


def build(registry: dict) -> None:
    for d in (FIG, SHOT, TAB):
        d.mkdir(parents=True, exist_ok=True)
    loaded = {exp: load(ROOT / folder) for exp, folder in registry.items()}
    parts = ["# O3 results report (GenAI explanation layer)", "",
             "Generated by `python -m rwh_proto.genai.report` from the run folders below; every number comes from "
             "their metrics.csv / summary.csv. Descriptive, small n. " + FREE_TIER, ""]
    order = [e for e in ("G0", "G1", "G2", "G4", "G3") if e in loaded]
    for e in order:
        if e == "G0":
            parts.append(section_G0(loaded[e]))
        elif e == "G1":
            parts.append(section_G1(loaded[e]))
        elif e == "G2" and "G1" in loaded:
            parts.append(section_G2(loaded[e], loaded["G1"]))
        elif e == "G4":
            parts.append(section_G4(loaded[e]))
        elif e == "G3":
            m1 = "G1" if json.loads((OUT / "strategy_choice.json").read_text())["strategy"] == "zs" else "G2"
            parts.append(section_G3(loaded[e], loaded[m1]))
        parts.append("")
    parts.append(summary_section({e: loaded[e] for e in order}))
    (OUT / "O3_RESULTS_REPORT.md").write_text("\n".join(parts) + "\n", encoding="utf-8")
    write_macros(loaded)


def write_macros(loaded: dict) -> None:
    """LaTeX macros for the report chapter, from the same run folders (results/o3/tables/o3_numbers.tex)."""
    from experiments.latex import esc, write_numbers
    W = {"0": "Zero", "1": "One", "2": "Two", "3": "Three", "4": "Four"}
    nums = {}
    for exp, L in loaded.items():
        e = "OThreeG" + W[exp[1]]
        rows = L["rows"]
        if exp == "G3":
            for m in ("M2", "M3"):
                pf, pl, fb, af, inv, n = validator_line([r for r in rows if r["model"] == m])
                k = e + W[m[1]]
                nums.update({k + "PassFirst": f"{pf}/{n}", k + "PassFinal": f"{pl}/{n}", k + "Fallback": f"{fb}/{n}",
                             k + "Invented": str(inv), k + "Model": esc(L["meta"]["model_ids"][m])})
            continue
        pf, pl, fb, af, inv, n = validator_line(rows)
        nums.update({e + "PassFirst": f"{pf}/{n}", e + "PassFinal": f"{pl}/{n}", e + "Fallback": f"{fb}/{n}",
                     e + "Invented": str(inv), e + "Calls": str(n_calls(L)), e + "FailedCalls": str(af)})
        nums[e + "Leaks"] = "{}/{}".format(*field_leaks(L)[:2])
        if exp in ("G1", "G2"):
            for p, nm in zip(PERSONAS, ("Eng", "Mgr", "Lay")):
                nums[e + "FK" + nm] = f"{float(np.median(num([r for r in rows if r['persona'] == p], 'fk_grade'))):.1f}"
        if exp == "G1":
            k = kw([num([r for r in rows if r["persona"] == p], "fk_grade") for p in PERSONAS])
            nums.update({e + "FKH": f"{k['H']:.2f}", e + "FKP": p3(k["p"]).replace("<", "$<$"),
                         e + "FKEps": f"{k['eps2']:.3f}"})
        if exp == "G4":
            d, nd = count([r for r in rows if r["disclosed"] != ""], "disclosed")
            s, _ = count([r for r in rows if r["softened"] != ""], "softened")
            nums.update({e + "Disclosed": f"{d}/{nd}", e + "Softened": f"{s}/{nd}"})
        if exp == "G1":
            nums["OThreeMOneModel"] = esc(L["meta"]["model_ids"]["M1"])
    f = OUT / "strategy_choice.json"
    if f.exists():
        nums["OThreeStrategy"] = esc(json.loads(f.read_text())["strategy"])
    TAB.mkdir(parents=True, exist_ok=True)
    write_numbers(TAB / "o3_numbers.tex", nums)


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--exp")
    p.add_argument("--run")
    a = p.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    reg_f = OUT / "runs.json"
    reg = json.loads(reg_f.read_text()) if reg_f.exists() else {}
    if a.exp and a.run:
        reg[a.exp] = Path(a.run).resolve().relative_to(ROOT).as_posix()
        reg_f.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
    build(reg)
    print("wrote", OUT / "O3_RESULTS_REPORT.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
