"""python -m experiments <command>

  clean-rain                      clean the raw JPS workbook into data/clean/
  run [--quick] [--workers N] [--resume runs/<id>] [--only e2,e3] [--config PATH] [--runs-dir DIR]
  report --run runs/<id>          rebuild fig/, tex/, numbers.tex and REPORT.md from raw/
  scaling [...]                   scaling test (P5), see experiments/scaling.py
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import ROOT
from . import config as C
from .latex import esc, n0, write_numbers
from .runfolder import RunFolder, git_state, now

MODULES = {"e0": "e0_checks", "kn": "kn_target", "e2": "e2_tuning", "e3": "e3_final", "ec": "ec_convergence",
           "e1": "e1_validation", "e4": "e4_front", "e5": "e5_sensitivity"}


@dataclass
class Context:
    cfg: dict
    rf: RunFolder
    workers: int = 1
    shared: dict = field(default_factory=dict)

    def log(self, msg: str) -> None:
        self.rf.log(msg)


def modules() -> dict:
    return {e: importlib.import_module(f"{__package__}.{m}") for e, m in MODULES.items()}


def select(arg, cfg) -> list[str]:
    if not arg:
        return list(cfg["experiments"])
    ids = [s.strip().lower() for s in arg.split(",") if s.strip()]
    bad = [i for i in ids if i not in C.ALL_EXPERIMENTS]
    if bad:
        raise C.ConfigError(f"--only: unknown experiment(s) {bad}")
    return [e for e in C.ALL_EXPERIMENTS if e in ids]


def preflight(ids, cfg, resumed: bool) -> None:
    if resumed:
        return
    for e in C.FROM_E2:
        if e in ids and cfg[e]["ga"] == "from_e2" and "e2" not in ids:
            raise C.ConfigError(f"{e}.ga is 'from_e2' but e2 is not in this run (add e2 or --resume a run with e2)")
    if cfg["target_m3yr"] == "knee" and any(e in ids for e in ("e2", "e3", "ec")) and "kn" not in ids:
        raise C.ConfigError("target_m3yr is 'knee' but kn is not in this run")


def cmd_run(a) -> int:
    if a.resume:
        rf = RunFolder.open(a.resume)
        cfg = rf.config()
        C.validate(cfg)
        rf.update_meta(resumed=rf.meta().get("resumed", []) + [now()])
        rf.log(f"resuming {rf.path.name}")
    else:
        cfg = C.load(a.config, quick=a.quick)
        ids = select(a.only, cfg)
        preflight(ids, cfg, False)
        commit, dirty = git_state()
        if not cfg["_quick"] and dirty and not a.allow_dirty:
            print("error: refusing a full run with a dirty git tree (commit first so the run records a clean "
                  "commit hash); quick runs are allowed", file=sys.stderr)
            return 2
        rf = RunFolder.create(Path(a.runs_dir), cfg)
        rf.log(f"new run {rf.path.name} ({cfg['data']['description']}); commit {commit}{' (dirty)' if dirty else ''}")
    ids = select(a.only, cfg)
    ctx = Context(cfg=cfg, rf=rf, workers=max(1, a.workers))
    mods = modules()
    t0 = time.time()
    for e in ids:
        t = time.time()
        ctx.log(f"{e}: {mods[e].TITLE}")
        try:
            mods[e].run(ctx)
        except Exception as err:
            ctx.log(f"{e}: STOPPED: {type(err).__name__}: {err}")
            ctx.log(f"resume with: python -m experiments run --resume {rf.path}")
            raise
        ctx.log(f"{e}: done in {time.time() - t:.1f}s")
        m = rf.meta()
        if e not in m["experiments"]:
            rf.update_meta(experiments=m["experiments"] + [e])
        rf.update_meta(**{f"seconds_{e}": round(time.time() - t, 1)})
    rf.update_meta(end_time=now())
    build_report(ctx)
    ctx.log(f"finished in {time.time() - t0:.1f}s -> {rf.path}")
    return 0


def build_report(ctx: Context) -> dict:
    """Rebuild every table, figure, numbers.tex and REPORT.md from raw/ (never from memory)."""
    mods = modules()
    from .core import target
    try:
        T = target(ctx)
    except C.ConfigError:
        T = float("nan")
    from .latex import thousands
    numbers = {"DataLabel": esc(ctx.cfg["data"]["description"]), "HonestyLabel": esc(C.HONESTY),
               "TargetMThree": thousands(T)}
    sections = []
    for e in C.ALL_EXPERIMENTS:
        if ctx.rf.raw_path(mods[e].RAW).exists():
            nums, md = mods[e].report(ctx)
            numbers.update(nums)
            sections.append(md)
    write_numbers(ctx.rf.tex / "numbers.tex", numbers)
    compile_check(ctx.rf.tex, numbers)
    meta = ctx.rf.meta()
    head = [f"# Experiment report: {ctx.rf.path.name}", "",
            f"**All results: {C.HONESTY}.** Prices are not supplier quotes; the 8-roof x 3-tank layout is assumed; "
            "rainfall is one real year (2024) from JPS station Sg. Klang di Taman Sri Muda (3015084).", "",
            f"- Git commit: `{meta['git_commit']}`{' (DIRTY tree)' if meta.get('git_dirty') else ' (clean tree)'}",
            f"- Quick (smoke) run: {meta.get('quick')}",
            f"- Started {meta['start_time']}, finished {meta.get('end_time')}; Python {meta['python']}; "
            + ", ".join(f"{k} {v}" for k, v in meta.get("packages", {}).items()),
            f"- Experiments in this folder: {', '.join(meta.get('experiments', []))}",
            f"- Supply target used by e2/e3/ec: {n0(T)} m3/yr"
            + (" (knee from kn, decision D2)" if ctx.cfg["target_m3yr"] == "knee" else " (set in config)"),
            "- Every number in this file is generated from `raw/*.csv` by `python -m experiments report`.",
            "- The cost-supply curve (kn, e4) is an epsilon-constraint sweep of a single-objective GA, not a "
            "multi-objective GA. 'Best known' is not 'proven optimal'.", ""]
    (ctx.rf.path / "REPORT.md").write_text("\n".join(head) + "\n" + "\n\n".join(sections) + "\n", encoding="utf-8")
    ctx.log(f"report: {len(numbers)} macros in tex/numbers.tex, REPORT.md with {len(sections)} sections")
    return numbers


def compile_check(tex_dir: Path, numbers: dict) -> None:
    tables = sorted(p.name for p in tex_dir.glob("*.tex") if p.name not in ("numbers.tex", "compile_check.tex"))
    lines = [r"\documentclass{article}", r"\usepackage{booktabs}", r"\usepackage{graphicx}", r"\usepackage{amsmath}",
             r"\input{numbers.tex}", r"\begin{document}", r"\section*{Macros}", r"\begin{description}"]
    lines += [f"\\item[\\texttt{{\\textbackslash {n}}}] \\{n}" for n in sorted(numbers)]
    lines += [r"\end{description}", r"\section*{Tables}"] + [f"\\input{{{t}}}" for t in tables]
    lines += [r"\end{document}"]
    (tex_dir / "compile_check.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_report(a) -> int:
    rf = RunFolder.open(a.run)
    cfg = rf.config()
    C.validate(cfg)
    build_report(Context(cfg=cfg, rf=rf))
    return 0


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "clean-rain":
        from .rainfall import main as m
        return m(args[1:])
    if args and args[0] == "scaling":
        from .scaling import main as m
        return m(args[1:])
    p = argparse.ArgumentParser(prog="python -m experiments", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--config", default=str(ROOT / "configs" / "case_study.yaml"))
    r.add_argument("--only")
    r.add_argument("--quick", action="store_true")
    r.add_argument("--resume", metavar="RUN_DIR")
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--runs-dir", default=str(ROOT / "runs"))
    r.add_argument("--allow-dirty", action="store_true", help=argparse.SUPPRESS)   # tests only
    r.set_defaults(fn=cmd_run)
    q = sub.add_parser("report")
    q.add_argument("--run", required=True)
    q.set_defaults(fn=cmd_report)
    a = p.parse_args(args)
    try:
        return a.fn(a)
    except (C.ConfigError, FileNotFoundError, NotImplementedError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
