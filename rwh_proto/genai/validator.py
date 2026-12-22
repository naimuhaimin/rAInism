"""Step 4: number validator. Rules fixed before any LLM run (O3_GENAI_SPEC section 6):
1. Extract every number: integers, decimals, numbers with commas, percentages, RM amounts, IDs (R3, T1) and number
   words (one..twenty, "a dozen", "half"). Units such as m³/m3/m²/m2 are removed first so their digit is not a number.
2. A number passes only if it matches an allowed_numbers entry after normalising formatting (commas, "RM", "%",
   spacing). No unit conversions.
3. Any other number is invented; one invented number fails the text.
4. Claim check: every used tank site is named; every roof-to-tank pairing stated in a sentence is correct; an unused
   tank site is only mentioned in a sentence that says it is not used.
"""
from __future__ import annotations

import re

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
         "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "dozen": 12, "half": 0.5}
UNIT_RE = re.compile(r"(?i)(?<=[\d\s/(])(m³|m²|m3|m2|km2|km²)(?![\w])|\bcubic metres?\b")
ID_RE = re.compile(r"\b([RT])(\d+)\b")
NUM_RE = re.compile(r"(?i)(RM\s?)?(?:(?<=RM)|(?<=RM\s)|(?<![\w.,]))(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\d,]*\d)(\s?%)?")
WORD_RE = re.compile(r"(?i)\b(a\s+dozen|" + "|".join(WORDS) + r")\b")
NEG_RE = re.compile(r"(?i)\b(not|unused|no|none|without|empty|isn't|is not|left out|skipped|spare)\b")


NB_SPACES = "    "          # narrow no-break, no-break, thin, figure space
NBSEP_RE = re.compile(f"(?<=\\d)[{NB_SPACES}](?=\\d{{3}}(?!\\d))")
NBPCT_RE = re.compile(f"(?<=\\d)[{NB_SPACES} ]%")


def normalise_text(text: str) -> str:
    """Formatting normalisation (spec rule 2, 'spacing'): a no-break/thin space used as a thousands separator is
    dropped ('1 955' -> '1955'); a space before '%' is dropped; other no-break spaces become plain spaces.
    Added 2026-12-04 after G3 (results/o3/CHANGELOG.md)."""
    t = NBSEP_RE.sub("", text)
    t = NBPCT_RE.sub("%", t)
    for ch in NB_SPACES:
        t = t.replace(ch, " ")
    return t


def norm_number(s: str) -> str:
    v = float(s.replace(",", "").replace("RM", "").replace("%", "").strip())
    t = f"{v:.6f}".rstrip("0").rstrip(".")
    return t if t not in ("", "-0") else "0"


def extract(text: str) -> list[dict]:
    """Every number-like token: {'text', 'norm', 'kind'} with kind id/number/word."""
    out = []
    t = UNIT_RE.sub(" ", normalise_text(text))
    for m in ID_RE.finditer(t):
        out.append({"text": m.group(0), "norm": m.group(1).upper() + str(int(m.group(2))), "kind": "id"})
    t2 = ID_RE.sub(" ", t)
    for m in NUM_RE.finditer(t2):
        out.append({"text": m.group(0).strip(), "norm": norm_number(m.group(2)), "kind": "number"})
    for m in WORD_RE.finditer(t2):
        w = m.group(1).lower()
        val = 12 if "dozen" in w else WORDS[w]
        out.append({"text": m.group(0), "norm": norm_number(str(val)), "kind": "word"})
    return out


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?;])\s+|\n+", text) if s.strip()]


def claim_errors(text: str, fs: dict) -> list[str]:
    d = fs["design"]
    used = {t["site"]: set(t["roofs"]) for t in d["tanks"]}
    unused = set(d["unused_tank_sites"])
    errs = []
    ids_in_text = {m.group(0) for m in ID_RE.finditer(text)}
    for t in used:
        if t not in ids_in_text:
            errs.append(f"used tank site {t} is not named")
    roof_of = {p["roof"]: p["tank"] for p in d["pipes"]}
    for s in sentences(text):
        tanks = sorted({m.group(0) for m in ID_RE.finditer(s) if m.group(1) == "T"})
        roofs = sorted({m.group(0) for m in ID_RE.finditer(s) if m.group(1) == "R"})
        neg = bool(NEG_RE.search(s))
        for t in tanks:
            if t in unused and not neg:
                errs.append(f"unused tank site {t} mentioned as if used: '{s.strip()[:80]}'")
            if t not in used and t not in unused:
                errs.append(f"tank site {t} does not exist")
        if len(tanks) == 1 and roofs and not neg:
            for r in roofs:
                if roof_of.get(r) != tanks[0]:
                    errs.append(f"wrong connection: {r} -> {tanks[0]} (fact sheet: {roof_of.get(r, 'not connected')})")
    return errs


def validate(text: str, fs: dict) -> dict:
    allowed = set(fs["allowed_numbers"])
    text = normalise_text(text)
    found = extract(text)
    matched = [f for f in found if f["norm"] in allowed]
    invented = [f for f in found if f["norm"] not in allowed]
    cerr = claim_errors(text, fs)
    errors = [f"invented number '{f['text']}' (not in the fact sheet)" for f in invented] + cerr
    return {"passed": not invented and not cerr, "numbers_found": len(found), "matched": [f["text"] for f in matched],
            "invented": [f["text"] for f in invented], "claim_ok": not cerr, "errors": errors}
