"""Run folders: runs/<YYYYMMDD-HHMM>-<label>/ with config.yaml, meta.json, raw/, fig/, tex/, REPORT.md, log.txt.
A folder is never overwritten (a suffix is added if the name exists). runs/latest names the newest."""
from __future__ import annotations

import csv
import datetime as dt
import json
import platform
import re
import subprocess
import sys
from pathlib import Path

import yaml

from . import ROOT


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def git_state() -> tuple[str, bool]:
    """(commit hash, dirty). The run outputs (runs/) never count as dirty."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=ROOT, capture_output=True, text=True,
                             timeout=20)
        if top.returncode != 0 or Path(top.stdout.strip()).resolve() != ROOT.resolve():
            return "not a git repo", True
        h = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=20)
        if h.returncode != 0:
            return "no commits", True
        st = subprocess.run(["git", "status", "--porcelain", "--", ".", ":(exclude)runs"], cwd=ROOT,
                            capture_output=True, text=True, timeout=20).stdout.strip()
        return h.stdout.strip(), bool(st)
    except (OSError, subprocess.SubprocessError):
        return "not a git repo", True


def package_versions() -> dict:
    out = {}
    for name in ("numpy", "pandas", "scipy", "matplotlib", "yaml", "openpyxl"):
        try:
            out[name] = __import__(name).__version__
        except Exception:      # noqa: BLE001
            out[name] = "not installed"
    return out


class RunFolder:
    def __init__(self, path):
        self.path = Path(path)
        self.raw, self.tex, self.fig = self.path / "raw", self.path / "tex", self.path / "fig"

    @classmethod
    def create(cls, runs_dir, cfg: dict, label: str | None = None, latest_name: str = "latest") -> "RunFolder":
        runs_dir = Path(runs_dir)
        runs_dir.mkdir(parents=True, exist_ok=True)
        short = re.sub(r"[^A-Za-z0-9]+", "-", label or cfg["data"]["label"]).strip("-")
        if cfg.get("_quick"):
            short += "-quick"
        stem = f"{dt.datetime.now():%Y%m%d-%H%M}-{short}"
        path, n = runs_dir / stem, 2
        while path.exists():
            path, n = runs_dir / f"{stem}-{n}", n + 1
        rf = cls(path)
        path.mkdir(parents=True)
        for p in (rf.raw, rf.tex, rf.fig):
            p.mkdir()
        (path / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
        commit, dirty = git_state()
        rf.write_meta({"run_id": path.name, "git_commit": commit, "git_dirty": dirty,
                       "python": sys.version.split()[0], "packages": package_versions(),
                       "platform": platform.platform(), "start_time": now(), "end_time": None,
                       "data_label": cfg["data"]["label"], "quick": bool(cfg.get("_quick")),
                       "experiments": [], "resumed": []})
        (runs_dir / latest_name).write_text(path.name + "\n", encoding="utf-8")
        return rf

    @classmethod
    def open(cls, path) -> "RunFolder":
        rf = cls(path)
        if not (rf.path / "config.yaml").exists():
            raise FileNotFoundError(f"not a run folder (no config.yaml): {rf.path}")
        for p in (rf.raw, rf.tex, rf.fig):
            p.mkdir(exist_ok=True)
        return rf

    def config(self) -> dict:
        return yaml.safe_load((self.path / "config.yaml").read_text(encoding="utf-8"))

    def meta(self) -> dict:
        return json.loads((self.path / "meta.json").read_text(encoding="utf-8"))

    def write_meta(self, m: dict) -> None:
        (self.path / "meta.json").write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")

    def update_meta(self, **kv) -> None:
        m = self.meta()
        m.update(kv)
        self.write_meta(m)

    def log(self, msg: str, echo: bool = True) -> None:
        line = f"[{dt.datetime.now():%H:%M:%S}] {msg}"
        if echo:
            print(line, flush=True)
        with open(self.path / "log.txt", "a", encoding="utf-8") as f:
            f.write(line + "\n")

    # raw CSVs: every value stored as text exactly as written, so resumed runs are byte-identical
    def raw_path(self, name: str) -> Path:
        return self.raw / f"{name}.csv"

    def read_raw(self, name: str) -> list[dict]:
        p = self.raw_path(name)
        if not p.exists():
            return []
        with open(p, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def append_raw(self, name: str, fields: list[str], row: dict) -> None:
        p = self.raw_path(name)
        new = not p.exists()
        with open(p, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
            if new:
                w.writeheader()
            w.writerow(row)

    def write_raw(self, name: str, fields: list[str], rows: list[dict]) -> None:
        tmp = self.raw_path(name).with_suffix(".tmp")
        with open(tmp, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        tmp.replace(self.raw_path(name))
