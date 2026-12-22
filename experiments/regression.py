"""Read-only comparison with the OLD-RESEARCH run (its numbers.tex). Never writes there."""
from __future__ import annotations

import re
from pathlib import Path

_MAC = re.compile(r"\\newcommand\{\\([A-Za-z]+)\}\{(.*)\}\s*$")


def plain(s: str) -> str:
    return (s.replace("{,}", ",").replace("\\%", "%").replace("$<$", "<").replace("$\\times$", "x")
            .replace("\\textsuperscript{3}", "3").replace("$", ""))


def old_numbers(cfg: dict) -> dict:
    """Macros of the old run, as plain text; {} if the old run is not available."""
    p = (cfg.get("regression") or {}).get("old_run")
    if not p:
        return {}
    f = Path(p) / "tex" / "numbers.tex"
    if not f.exists():
        return {}
    out = {}
    for line in f.read_text(encoding="utf-8").splitlines():
        m = _MAC.match(line)
        if m:
            out[m.group(1)] = plain(m.group(2))
    return out


def old_run_id(cfg: dict) -> str:
    p = (cfg.get("regression") or {}).get("old_run")
    return Path(p).name if p else "none"


def compare_rows(pairs: list[tuple[str, str, str]]) -> list[list[str]]:
    """pairs: (quantity, new, old) -> rows with a 'same?' column."""
    return [[q, n, o if o else "not available", "same" if o and n == o else "DIFFERENT" if o else "--"]
            for q, n, o in pairs]
