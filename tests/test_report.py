"""P9 static checks of report/chapter4.tex (no LaTeX installation needed): every \\input and figure exists,
every macro used is defined in numbers.tex or by LaTeX/the chapter, braces balance, no typed RM figures."""
import re

import pytest

from experiments import ROOT

CH = ROOT / "report" / "chapter4.tex"
DIRS = {"RunDir": "../runs/20261204-0303-jps2024", "ScaleDir": "../runs/20261204-0319-scaling",
        "FigDir": "../docs/figures"}
LATEX = {"providecommand", "input", "chapter", "label", "section", "subsection", "textbf", "textsuperscript",
         "emph", "texttt", "ref", "begin", "end", "centering", "includegraphics", "textwidth", "caption", "item",
         "times", "varepsilon", "RunDir", "ScaleDir", "FigDir", "paragraph"}


def _text():
    if not CH.exists():
        pytest.skip("report/ not present (kept out of the public repository)")
    if not (ROOT / "runs" / "20261204-0303-jps2024").exists():
        pytest.skip("run folders not present")
    t = CH.read_text(encoding="utf-8")
    return "\n".join(l.split("%")[0] if not l.lstrip().startswith("%") else "" for l in t.splitlines())


def _resolve(p: str) -> str:
    for k, v in DIRS.items():
        p = p.replace("\\" + k, v)
    return p


def test_inputs_and_figures_exist():
    t = _text()
    paths = re.findall(r"\\input\{([^}]*)\}", t) + re.findall(r"\\includegraphics(?:\[[^]]*\])?\{([^}]*)\}", t)
    assert paths
    for p in paths:
        assert (ROOT / "report" / _resolve(p)).resolve().exists(), p


def test_macros_defined():
    t = _text()
    nums = (ROOT / "runs" / "20261204-0303-jps2024" / "tex" / "numbers.tex").read_text(encoding="utf-8")
    o3 = ROOT / "results" / "o3" / "tables" / "o3_numbers.tex"
    if o3.exists():
        nums += o3.read_text(encoding="utf-8")
    defined = set(re.findall(r"\\newcommand\{\\([A-Za-z]+)\}", nums)) | LATEX
    used = set(re.findall(r"\\([A-Za-z]+)", t))
    assert not (used - defined), sorted(used - defined)


def test_braces_balance_and_no_typed_money():
    t = _text()
    assert t.count("{") == t.count("}")
    assert not re.search(r"RM\s?\d", t), "a cost was typed by hand; use a numbers.tex macro"


def test_labels_referenced_exist():
    t = _text()
    tex = "".join(p.read_text(encoding="utf-8") for d in DIRS.values() if (ROOT / "report" / d / "tex").exists()
                  for p in (ROOT / "report" / d / "tex").resolve().glob("*.tex"))
    tex += "".join(p.read_text(encoding="utf-8") for p in (ROOT / "results" / "o3" / "tables").glob("*.tex"))
    labels = set(re.findall(r"\\label\{([^}]*)\}", t + tex))
    for ref in re.findall(r"\\ref\{([^}]*)\}", t):
        assert ref in labels, ref
