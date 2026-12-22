"""O3 validator, fact sheet, fallback and prompt tests (O3_GENAI_SPEC section 6). No LLM calls."""
import copy
import re

import pytest

from experiments import ROOT
from rwh_proto.genai import checks
from rwh_proto.genai.fact_sheet import build_fact_sheet, display_view
from rwh_proto.genai.fallback import fallback_text
from rwh_proto.genai.prompts import EXAMPLE_FACT_SHEET, EXAMPLES, build_prompt
from rwh_proto.genai.validator import extract, validate

RUN = ROOT / "runs" / "20261204-0303-jps2024"


@pytest.fixture(scope="module")
def fs():
    if not RUN.exists():
        pytest.skip("P4 run not present")
    return build_fact_sheet(RUN)


def _good(fs):
    c, p, t = fs["cost"], fs["performance"], fs["design"]["tanks"]
    parts = [f"Tank site {x['site']} holds {x['volume_m3']['display']} and takes roofs {', '.join(x['roofs'])}." for x in t]
    return (" ".join(parts) + f" It supplies {p['annual_supply_m3']['display']} against a target of "
            f"{p['target_m3']['display']} at a total of {c['total_rm']['display']} (illustrative).")


def test_correct_text_passes(fs):
    r = validate(_good(fs), fs)
    assert r["passed"], r["errors"]
    assert r["numbers_found"] > 0 and not r["invented"]


def test_invented_number_fails(fs):
    assert "4" not in fs["allowed_numbers"]
    r = validate(_good(fs) + " It pays back in about 4 years.", fs)
    assert not r["passed"] and r["invented"] == ["4"]


def test_value_matching_limitation_is_documented(fs):
    """Rule 2 matches by value: a number that IS in the sheet passes even in a wrong context (logged limitation)."""
    assert "3" in fs["allowed_numbers"]
    assert validate(_good(fs) + " It pays back in 3 years.", fs)["passed"]


def test_rounded_number_not_in_sheet_fails(fs):
    total = fs["cost"]["total_rm"]["raw"]
    rounded = f"RM{round(total, -3):,.0f}"
    assert rounded != fs["cost"]["total_rm"]["display"]
    r = validate(_good(fs) + f" Roughly {rounded} overall.", fs)
    assert not r["passed"] and any(rounded in e for e in r["errors"])


def test_number_word_not_allowed_fails(fs):
    n_built = len(fs["design"]["tanks"])
    words = {2: "eight", 3: "eight", 1: "eight"}
    assert "8" in fs["allowed_numbers"]          # 8 roofs is in the sheet, so use a number that is not: twelve
    r = validate(_good(fs) + " The site has twelve tanks.", fs)
    assert not r["passed"] and any("twelve" in e for e in r["errors"]), (n_built, words)


def test_wrong_design_claim_fails(fs):
    unused = fs["design"]["unused_tank_sites"][0]
    used = fs["design"]["tanks"][0]
    bad = _good(fs) + f" Roof {used['roofs'][0]} also feeds the big tank at {unused}."
    r = validate(bad, fs)
    assert not r["passed"] and not r["claim_ok"]
    wrong = _good(fs).replace(f"site {used['site']}", f"site {unused}", 1)
    assert not validate(wrong, fs)["claim_ok"]


def test_unused_site_with_negation_is_fine(fs):
    unused = fs["design"]["unused_tank_sites"][0]
    assert validate(_good(fs) + f" Site {unused} is not used.", fs)["passed"]


@pytest.mark.parametrize("persona", ["ENG", "MGR", "LAY"])
def test_fallback_passes_validator_and_checklist(fs, persona):
    t = fallback_text(fs, persona)
    r = validate(t, fs)
    assert r["passed"], r["errors"]
    cov, missing = checks.coverage(t, fs, persona)
    assert cov == 1.0, missing
    assert len(t.split()) <= 200


def test_units_and_ids_are_not_numbers():
    found = {e["norm"] for e in extract("T2 holds 35 m³ and 25 m3; roof R8; 14.3 m³/day")}
    assert found == {"T2", "35", "25", "R8", "14.3"}


def test_fact_sheet_display_numbers_are_all_allowed(fs):
    from rwh_proto.genai.fact_sheet import _walk
    v = display_view(fs)
    assert "raw" not in str(v) and "allowed_numbers" not in v
    assert fs["cost"]["label"] == "illustrative"
    for text in _walk(v):
        for e in extract(text):
            assert e["norm"] in fs["allowed_numbers"], (text, e)


def test_example_numbers_not_in_real_sheet(fs):
    from rwh_proto.genai.fact_sheet import allowed_numbers
    ex = set(allowed_numbers(EXAMPLE_FACT_SHEET)) - {f"R{i}" for i in range(1, 9)} - {"T1", "T2", "T3", "T4"}
    overlap = ex & set(fs["allowed_numbers"]) - {"1", "2", "3", "0"}
    assert not overlap, overlap
    for p, txt in EXAMPLES.items():
        r = validate(txt, dict(EXAMPLE_FACT_SHEET, allowed_numbers=allowed_numbers(EXAMPLE_FACT_SHEET),
                               design=EXAMPLE_FACT_SHEET["design"]))
        assert r["passed"], (p, r["errors"])


def test_prompt_contains_display_only_and_feedback(fs):
    s, u = build_prompt(fs, "MGR", "ex1", feedback=["invented number '3'"])
    assert "WORKED EXAMPLE" in u and "invented number '3'" in u and '"raw"' not in u
    assert "illustrative" in s


def test_narrow_no_break_space_thousands_and_percent(fs):
    """gpt-oss writes '1 955' and '72 %': formatting only, must not count as invented (CHANGELOG 2026-12-04)."""
    sup = fs["performance"]["annual_supply_m3"]["display"].split(" ")[0]          # e.g. '3,769'
    t = _good(fs).replace(sup, sup.replace(",", " ")) + f" Reliability is {fs['performance']['reliability_pct']['display'].replace('%', chr(0x202f) + '%')}."
    r = validate(t, fs)
    assert r["passed"], r["errors"]
    cov, missing = checks.coverage(t, fs, "ENG")
    assert "reliability" not in missing and "annual supply" not in missing


def test_chat_safe_replies_have_no_numbers():
    """The chat's fixed replies must always pass the number check for any fact sheet (they contain no numbers)."""
    from rwh_proto.genai.chat import SAFE_REPLY, UNREACHABLE_REPLY
    from rwh_proto.genai.validator import extract
    assert extract(SAFE_REPLY) == [] and extract(UNREACHABLE_REPLY) == []
