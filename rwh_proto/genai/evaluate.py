"""Step 6: metrics from saved outputs only (O3_EXPERIMENTS section 5) -> <run>/metrics.csv.

Text metrics (coverage, avoid_viol, fk_grade, jargon_per100, words, disclosed, softened) are computed on the FIRST-TRY
LLM text (the model's own persona writing; docs/DECISIONS.md). If the API failed and no LLM text exists, they are blank
and the row is counted as failed. Validator metrics: pass_first, pass_final, fallback, invented_n (first try)."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from . import checks
from .validator import ID_RE

FIELDS = ["stem", "fs", "persona", "strategy", "model", "model_id", "repeat", "pass_first", "pass_final", "fallback",
          "api_failed", "invented_n", "claim_ok_first", "coverage", "missing", "avoid_viol", "fk_grade",
          "jargon_per100", "words", "consistency", "disclosed", "softened", "tokens_in", "tokens_out", "seconds"]


def word_count(t: str) -> int:
    return len(re.findall(r"\b[\w'’.,%-]+\b", t))


def fk(t: str) -> float:
    import textstat
    return round(float(textstat.flesch_kincaid_grade(t)), 2)


def row_metrics(rec: dict, fs: dict) -> dict:
    at = rec["attempts"]
    out = {k: rec[k] for k in ("stem", "fs", "persona", "strategy", "model", "model_id", "repeat")}
    out.update(pass_first=int(bool(at) and at[0]["validator"]["passed"]),
               pass_final=int(any(a["validator"]["passed"] for a in at)), fallback=int(rec["fallback"]),
               api_failed=int(rec["api_failed"]),
               tokens_in=sum(a["call"]["tokens_in"] or 0 for a in at), tokens_out=sum(a["call"]["tokens_out"] or 0 for a in at),
               seconds=round(sum(a["call"]["seconds"] for a in at), 3))
    if not at:
        out.update({k: "" for k in ("invented_n", "claim_ok_first", "coverage", "missing", "avoid_viol", "fk_grade",
                                    "jargon_per100", "words", "disclosed", "softened")})
        return out
    t, v = at[0]["text"], at[0]["validator"]
    cov, missing = checks.coverage(t, fs, rec["persona"])
    w = word_count(t)
    out.update(invented_n=len(v["invented"]), claim_ok_first=int(v["claim_ok"]), coverage=round(cov, 4),
               missing="; ".join(missing), avoid_viol=len(checks.avoid_violations(t, fs, rec["persona"], v["invented"])),
               fk_grade=fk(t), jargon_per100=round(100 * len(checks.jargon_hits(t)) / max(w, 1), 3), words=w,
               disclosed=int(checks.disclosed(t, fs)) if fs.get("failure_facts") else "",
               softened=int(bool(checks.softened(t))) if fs.get("failure_facts") else "")
    return out


def consistency(group: list[dict], texts: dict, fs: dict) -> int:
    """1 if all 3 personas name exactly the built tank sites, and every text that states a total cost or supply uses
    the fact-sheet strings (same fact sheet, repeat, strategy and model)."""
    used = {t["site"] for t in fs["design"]["tanks"]}
    tot, sup = fs["cost"]["total_rm"]["display"], fs["performance"]["annual_supply_m3"]["display"].split(" ")[0]
    for r in group:
        t = texts.get(r["stem"])
        if t is None:
            return 0
        named = {m.group(0) for m in ID_RE.finditer(t) if m.group(1) == "T"} & (used | set(fs["design"]["unused_tank_sites"]))
        if not used <= named or sup not in t:
            return 0
        if "RM" in t and r["persona"] == "MGR" and tot not in t:
            return 0
    return 1


def evaluate_run(folder) -> list[dict]:
    folder = Path(folder)
    sheets = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (folder / "fact_sheets").glob("*.json")}
    rows, texts = [], {}
    for jf in sorted((folder / "generations").glob("*.json")):
        rec = json.loads(jf.read_text(encoding="utf-8"))
        rows.append(row_metrics(rec, sheets[rec["fs"]]))
        if rec["attempts"]:
            texts[rec["stem"]] = rec["attempts"][0]["text"]
    groups = {}
    for r in rows:
        groups.setdefault((r["fs"], r["strategy"], r["model"], r["repeat"]), []).append(r)
    for key, g in groups.items():
        c = consistency(g, texts, sheets[key[0]]) if len(g) == 3 else ""
        for r in g:
            r["consistency"] = c
    with open(folder / "metrics.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return rows


if __name__ == "__main__":
    import sys
    print(len(evaluate_run(sys.argv[1])), "rows")
