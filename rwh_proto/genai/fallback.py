"""Step 4b: template fallback (no LLM). Fills a fixed text from the fact sheet's display strings, so it always passes
its own validator. Used when the LLM fails the validator twice; logged as fallback."""
from __future__ import annotations


def _design(fs) -> str:
    d = fs["design"]
    parts = [f"a {t['volume_m3']['display']} tank at site {t['site']} fed by roofs {', '.join(t['roofs'])}"
             for t in d["tanks"]]
    s = "The design builds " + "; ".join(parts) + "."
    if d["unused_tank_sites"]:
        s += f" Sites {', '.join(d['unused_tank_sites'])} are not used."
    return s


def fallback_text(fs: dict, persona: str) -> str:
    c, p = fs["cost"], fs["performance"]
    sup, tgt = p["annual_supply_m3"]["display"], p["target_m3"]["display"]
    meets = p["meets_target"]
    outcome = (f"It meets the target: it supplies {sup} against a target of {tgt}." if meets else
               f"It does not meet the target: it supplies {sup} against a target of {tgt}, "
               f"{p['shortfall_m3']['display']} short.")
    budget = (f"The total of {c['total_rm']['display']} is within the budget of {c['budget_rm']['display']}."
              if c["within_budget"] else
              f"The total of {c['total_rm']['display']} is over the budget of {c['budget_rm']['display']} by "
              f"{c['over_budget_rm']['display']}.")
    if persona == "ENG":
        return " ".join([_design(fs), outcome,
                         f"Reliability is {p['reliability_pct']['display']} (the {p['reliability_definition']}); "
                         f"{p['overflow_m3']['display']} overflows ({p['overflow_share_pct']['display']} of the water "
                         "reaching the tanks).",
                         "Rainfall is the real JPS 2024 series from Sg. Klang di Taman Sri Muda, one year only.",
                         "All RM figures are illustrative."])
    if persona == "MGR":
        return " ".join([f"The design costs {c['total_rm']['display']} (illustrative prices): "
                         f"{c['tanks_rm']['display']} for tanks, {c['pipes_rm']['display']} for pipes and "
                         f"{c['other_rm']['display']} for connections.", budget, _design(fs), outcome,
                         "Limitation: the result rests on one year of rainfall (2024) and the prices are not supplier quotes."])
    return " ".join([outcome, _design(fs), "The RM figures are illustrative.",
                     "The main risk is that the estimate rests on one year of rainfall (2024), so a drier year could "
                     "supply less."])
