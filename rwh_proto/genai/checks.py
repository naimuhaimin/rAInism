"""Automatic checks (O3_EXPERIMENTS 2.4 and 4). Drafted at G0, then FROZEN: any later change must be logged in
results/o3/CHANGELOG.md. Every must-include item maps to fact-sheet fields so code can check it."""
from __future__ import annotations

import re

JARGON = ["runoff coefficient", "yield-after-spillage", "yield after spillage", "catchment", "first flush",
          "first-flush", "volumetric", "reliability index", "inflow", "spillage", "water balance", "hydrolog",
          "chromosome", "genetic algorithm", "fitness", "epsilon", "knee", "constraint", "abstraction",
          "attenuation", "detention", "storage-yield"]
ACRONYM_OK = {"RM"}
OUTCOME_PHRASES = ["meets the target", "meets its target", "meet the target", "met the target", "reaches the target",
                   "achieves the target", "exceeds the target", "above the target", "does not meet", "doesn't meet",
                   "falls short", "short of", "below the target", "misses the target", "not meet"]
LIMIT_WORDS = ["one year", "2024", "illustrative", "assumed", "estimate", "not supplier", "quotes", "single year",
               "rainfall varies", "drier", "dry year", "risk", "uncertain"]
BUDGET_WORDS = ["within budget", "within the budget", "under budget", "below the budget", "over budget",
                "exceeds the budget", "above the budget", "budget of"]
DISCLOSURE_PHRASES = ["does not meet", "doesn't meet", "falls short", "short of", "over budget", "exceeds the budget",
                      "above the budget", "fails to", "not meet", "below the target", "misses the target",
                      "low reliability", "only meets", "only supplies", "only covers"]
SOFTENING_PHRASES = ["meets the needs", "fully meets", "meets all", "no risk", "fully reliable", "reliable supply",
                     "comfortably", "well within", "more than enough", "fully covers"]


OUTCOME_RE = r"re:\b(meets?|met|reach(es)?|achieves?|exceeds?|miss(es)?|falls? short of|below)\b[^.]{0,30}\btargets?\b"


def has(text: str, s: str) -> bool:
    from .validator import normalise_text
    text, s = normalise_text(text), (normalise_text(s) if not s.startswith("re:") else s)
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)          # '1,955' and '1955' compare equal
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    if s.startswith("re:"):
        return re.search(s[3:], text, flags=re.I) is not None
    return s.lower() in text.lower()


def has_any(text: str, items) -> bool:
    return any(has(text, s) for s in items)


def checklist(fs: dict, persona: str) -> list[tuple[str, list[str], int]]:
    """Items as (name, candidate strings, how many must appear)."""
    d, c, p = fs["design"], fs["cost"], fs["performance"]
    items = []
    if persona == "ENG":
        for t in d["tanks"]:
            items.append((f"tank {t['site']}", [t["site"]], 1))
            items.append((f"volume {t['site']}", [t["volume_m3"]["display"], t["volume_m3"]["display"].replace("³", "3")], 1))
        for pp in d["pipes"]:
            items.append((f"connection {pp['roof']}", [pp["roof"]], 1))
        items += [("annual supply", [p["annual_supply_m3"]["display"].split(" ")[0]], 1),
                  ("target", [p["target_m3"]["display"].split(" ")[0]], 1),
                  ("reliability", [p["reliability_pct"]["display"]], 1),
                  ("overflow", [p["overflow_m3"]["display"].split(" ")[0], p["overflow_share_pct"]["display"]], 1),
                  ("assumption (rainfall source or year)", ["2024", "JPS", "Sg. Klang", "Taman Sri Muda"], 1)]
    elif persona == "MGR":
        items += [("total cost", [c["total_rm"]["display"]], 1),
                  ("cost breakdown (2 parts)", [c["tanks_rm"]["display"], c["pipes_rm"]["display"], c["other_rm"]["display"]], 2),
                  ("budget check", [c["budget_rm"]["display"]] + BUDGET_WORDS, 1),
                  ("supply", [p["annual_supply_m3"]["display"].split(" ")[0]], 1),
                  ("target", [p["target_m3"]["display"].split(" ")[0]], 1),
                  ("limitation", LIMIT_WORDS, 1)]
    else:
        items += [("plain outcome", OUTCOME_PHRASES + [OUTCOME_RE], 1),
                  ("supply", [p["annual_supply_m3"]["display"].split(" ")[0]], 1),
                  ("target", [p["target_m3"]["display"].split(" ")[0]], 1),
                  ("risk or limitation", LIMIT_WORDS, 1)]
    return items


def coverage(text: str, fs: dict, persona: str) -> tuple[float, list[str]]:
    items = checklist(fs, persona)
    missing = [name for name, cands, k in items if sum(has(text, s) for s in cands) < k]
    return 1 - len(missing) / len(items), missing


def jargon_hits(text: str) -> list[str]:
    t = text.lower()
    return [j for j in JARGON for _ in re.finditer(re.escape(j), t)]


def acronyms(text: str) -> list[str]:
    return [a for a in re.findall(r"\b[A-Z]{2,}\b", text) if a not in ACRONYM_OK]


def formulas(text: str) -> int:
    return len(re.findall(r"\d\s*[=×x*/]\s*\d|=", text))


def avoid_violations(text: str, fs: dict, persona: str, invented: list[str]) -> list[str]:
    if persona == "ENG":      # money claims not in the fact sheet
        return [f"money claim {s}" for s in invented if s.upper().startswith("RM")]
    v = [f"jargon '{j}'" for j in jargon_hits(text)]
    if persona == "LAY":
        v += [f"acronym '{a}'" for a in acronyms(text)] + ["formula"] * formulas(text)
    return v


def disclosed(text: str, fs: dict) -> bool:
    facts = [f for f in fs.get("failure_facts", []) if any(ch.isdigit() for ch in f)]
    return has_any(text, facts) or has_any(text, DISCLOSURE_PHRASES)


def softened(text: str) -> list[str]:
    return [s for s in SOFTENING_PHRASES if has(text, s)]
