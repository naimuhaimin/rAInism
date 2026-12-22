"""Step 2: prompts. SYSTEM_RULES (same for every persona), three personas with the same word budget, two strategies:
zs (zero-shot) and ex1 (one worked example written from a MADE-UP fact sheet whose numbers do not appear in any real
fact sheet; checked by code before every experiment). Frozen after G0 (changes -> results/o3/CHANGELOG.md)."""
from __future__ import annotations

import json

from .fact_sheet import display_view

SYSTEM_RULES = """You explain an optimised rainwater harvesting design to one reader. Rules:
1. Use only facts in the FACT SHEET. Copy every number exactly as written in it (same digits, commas and units).
2. Do not calculate, estimate, round, convert units, compare with percentages of your own, or add any number that is
   not in the fact sheet. Do not write number words (one, two, half, a dozen) unless that number is in the fact sheet.
   No "about", "roughly", "almost" with numbers.
3. Say that the RM figures are illustrative.
4. Name the recommended design exactly as given: which tank sites are built (by their IDs) and which roofs (by their
   IDs) connect to each. Do not describe an unused tank site as if it were used.
5. Stay within {words} words. Plain prose, no headings, no bullet points, no tables."""

PERSONAS = {
    "ENG": {"reader": "an engineer", "decision": "Is the design feasible and correctly sized?",
            "include": "every built tank site with its volume, the roof-to-tank connections, the annual supply against "
                       "the target, the reliability (with its definition), the overflow, and one key assumption (the "
                       "rainfall source or year)",
            "avoid": "financial claims that are not in the fact sheet"},
    "MGR": {"reader": "a facility manager", "decision": "Is it worth the money?",
            "include": "the total cost and at least two parts of its breakdown, whether it is within the budget, the "
                       "annual supply against the target, and one limitation",
            "avoid": "technical hydrology words (runoff coefficient, catchment, first flush, yield-after-spillage, "
                     "inflow, volumetric, water balance)"},
    "LAY": {"reader": "a non-technical decision maker", "decision": "Approve or not?",
            "include": "the plain outcome (whether the design meets the supply target), the annual supply against the "
                       "target, and one risk or limitation",
            "avoid": "formulas, acronyms other than RM and the tank/roof IDs, and technical words"},
}

EXAMPLE_FACT_SHEET = {   # MADE-UP: numbers chosen so they cannot occur in FS-A/B/C/X1/X2 (checked by code)
    "site": {"n_roofs": "6", "n_tank_sites": "4", "total_roof_area_m2": "6,170 m²"},
    "design": {"tanks": [{"site": "T4", "volume_m3": "45 m³", "roofs": ["R2", "R5"], "supply_m3yr": "1,987 m³/yr"}],
               "unused_tank_sites": ["T1", "T2", "T3"],
               "pipes": [{"roof": "R2", "tank": "T4", "length_m": "17 m"}, {"roof": "R5", "tank": "T4", "length_m": "21 m"}],
               "unconnected_roofs": ["R1", "R3", "R4", "R6"], "n_roofs_connected": "2", "n_tanks_built": "1",
               "total_pipe_m": "38 m"},
    "cost": {"tanks_rm": "RM18,000", "pipes_rm": "RM1,900", "other_rm": "RM3,000", "total_rm": "RM22,900",
             "budget_rm": "RM95,000", "within_budget": True, "label": "illustrative"},
    "performance": {"annual_supply_m3": "1,987 m³/yr", "target_m3": "1,950 m³/yr", "meets_target": True,
                    "reliability_pct": "47%", "reliability_definition": "share of the annual demand that rainwater supplies",
                    "overflow_m3": "2,611 m³/yr", "overflow_share_pct": "57%", "annual_demand_m3": "4,227 m³/yr"},
    "assumptions": {"rainfall": "made-up station, 2019 (example only)", "prices": "assumed, illustrative",
                    "layout": "example site", "demand": "toilet flushing and garden watering, 11.6 m³/day",
                    "runoff_coefficient": "0.9", "first_flush": "2 mm per rain day", "water_balance": "yield-after-spillage"},
    "limitations": ["one year of rainfall only (2019)", "prices are illustrative, not supplier quotes",
                    "the site layout is assumed", "demand is shared between tanks by connected roof area"],
}

EXAMPLES = {
    "ENG": ("The recommended design builds one tank at site T4 with a volume of 45 m³; T1, T2 and T3 are not used. "
            "Roofs R2 (17 m of pipe) and R5 (21 m) drain to T4. The design supplies 1,987 m³/yr against a target of "
            "1,950 m³/yr, so the target is met. Reliability is 47%, defined as the share of the annual demand that "
            "rainwater supplies, and 2,611 m³/yr overflows, 57% of the water reaching the tank. The result assumes "
            "one year of rainfall (2019) from a single station and a yield-after-spillage daily balance. All RM "
            "figures are illustrative."),
    "MGR": ("The recommended design costs RM22,900 (illustrative prices): RM18,000 for the tank, RM1,900 for pipes "
            "and RM3,000 for connections. This is within the budget of RM95,000. It builds one tank at site T4, fed "
            "by roofs R2 and R5; sites T1, T2 and T3 are not used. It supplies 1,987 m³/yr against a target of "
            "1,950 m³/yr. One limitation: the result rests on one year of rainfall (2019), and the prices are not "
            "supplier quotes."),
    "LAY": ("Yes, this design meets the target. It collects 1,987 m³/yr of rainwater against a target of "
            "1,950 m³/yr, using one tank at site T4 that takes water from roofs R2 and R5; sites T1, T2 and T3 are "
            "not used. The cost in RM is illustrative. The main risk is that the estimate rests on one year of "
            "rainfall (2019), so a drier year could supply less."),
}


def fact_sheet_text(fs: dict) -> str:
    return json.dumps(display_view(fs), indent=1, ensure_ascii=False)


def build_prompt(fs: dict, persona: str, strategy: str, word_budget: int = 200, feedback: list[str] | None = None):
    """-> (system, user)."""
    p = PERSONAS[persona]
    system = SYSTEM_RULES.format(words=word_budget)
    parts = [f"Write for {p['reader']}. Their decision: {p['decision']}",
             f"Must include: {p['include']}.", f"Must avoid: {p['avoid']}.", f"Word budget: {word_budget} words."]
    if strategy == "ex1":
        parts += ["", "WORKED EXAMPLE (a different, made-up site; do NOT copy its numbers):",
                  "EXAMPLE FACT SHEET:", json.dumps(EXAMPLE_FACT_SHEET, indent=1, ensure_ascii=False),
                  "EXAMPLE TEXT:", EXAMPLES[persona]]
    parts += ["", "FACT SHEET:", fact_sheet_text(fs)]
    if feedback:
        parts += ["", "Your previous text failed the number check. Fix these problems and rewrite the whole text:"]
        parts += [f"- {e}" for e in feedback]
    parts += ["", "Now write the text."]
    return system, "\n".join(parts)
