"""Command line interface: ``taskcheck lint|run|report``."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .lint import lint
from .model import Finding, Severity, TaskReport
from .runner import discriminates

ICON = {Severity.ERROR: "✗", Severity.WARNING: "!", Severity.INFO: "·"}


def _task_dirs(paths: list[str]) -> list[Path]:
    out = []
    for p in (Path(x).resolve() for x in paths):
        if (p / "instruction.md").exists() or (p / "task.toml").exists():
            out.append(p)
        elif p.is_dir():
            out.extend(sorted(c for c in p.iterdir() if (c / "instruction.md").exists()))
    return out


def _baselines_for(task: Path, root: Path | None) -> list[Path]:
    found = sorted((task / "baselines").glob("*.sh")) if (task / "baselines").is_dir() else []
    if root is not None:
        cand = root.resolve() / task.name / "solve.sh"
        if cand.is_file():
            found.append(cand)
    return found


def build_report(task: Path, run: bool, baselines_root: Path | None, repeats: int) -> TaskReport:
    report = TaskReport(task.name, lint(task))
    if run and not any(f.rule == "structure.missing-file" for f in report.findings):
        runs = discriminates(task, _baselines_for(task, baselines_root), repeats=repeats)
        report.runs = {k: v.as_dict() for k, v in runs.items()}
        for name, res in runs.items():
            if res.flaky:
                report.findings.append(Finding("run.flaky", Severity.ERROR,
                                               f"{name} gives different verdicts across runs"))
            elif name == "oracle" and not res.passed:
                report.findings.append(Finding("run.oracle-fails", Severity.ERROR,
                                               f"oracle does not pass: {res.summary}"))
            elif name != "oracle" and res.passed:
                report.findings.append(Finding("run.not-discriminating", Severity.ERROR,
                                               f"{name} passes the verifier: {res.summary}"))
    return report


def render_text(reports: list[TaskReport]) -> str:
    lines = []
    for r in reports:
        lines.append(f"{'PASS' if r.ok else 'FAIL'}  {r.task}")
        for name, res in r.runs.items():
            lines.append(f"      run {name:<22} {'pass' if res['passed'] else 'fail'}  {res['summary']}")
        for f in r.findings:
            lines.append(f"      {ICON[f.severity]} [{f.rule}] {f.message}")
    ok = sum(r.ok for r in reports)
    lines.append(f"\n{ok}/{len(reports)} tasks pass all gates")
    return "\n".join(lines)


def render_markdown(reports: list[TaskReport]) -> str:
    rows = ["| Task | Verdict | Errors | Warnings | Oracle | Shortcuts rejected |", "|---|---|---:|---:|---|---|"]
    for r in reports:
        warns = sum(f.severity is Severity.WARNING for f in r.findings)
        oracle = r.runs.get("oracle", {}).get("passed")
        others = [v["passed"] for k, v in r.runs.items() if k != "oracle"]
        rows.append(f"| `{r.task}` | {'✅' if r.ok else '❌'} | {len(r.errors)} | {warns} | "
                    f"{'—' if oracle is None else ('pass' if oracle else 'FAIL')} | "
                    f"{'—' if not others else f'{sum(not p for p in others)}/{len(others)}'} |")
    detail = []
    for r in reports:
        if r.findings:
            detail.append(f"\n### {r.task}\n")
            detail += [f"- **{f.severity.value}** `{f.rule}` — {f.message}" for f in r.findings]
    return "\n".join(rows + detail) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="taskcheck", description="Quality gates for agent benchmark tasks.")
    ap.add_argument("--version", action="version", version=f"taskcheck {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, helptext in (("lint", "static checks only"), ("run", "static checks + verifier runs")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("paths", nargs="+", help="task folders or a folder of tasks")
        p.add_argument("--format", choices=["text", "json", "markdown"], default="text")
        p.add_argument("--strict", action="store_true", help="treat warnings as errors")
        if name == "run":
            p.add_argument("--baselines", type=Path, help="folder with <task>/solve.sh shortcut agents")
            p.add_argument("--repeats", type=int, default=2, help="oracle/baseline repeats for flake detection")
    args = ap.parse_args(argv)

    tasks = _task_dirs(args.paths)
    if not tasks:
        print("no task folders found", file=sys.stderr)
        return 2
    reports = [build_report(t, args.cmd == "run", getattr(args, "baselines", None),
                            getattr(args, "repeats", 1)) for t in tasks]
    if args.format == "json":
        print(json.dumps([r.as_dict() for r in reports], indent=2))
    elif args.format == "markdown":
        print(render_markdown(reports))
    else:
        print(render_text(reports))
    failed = [r for r in reports if not r.ok or (args.strict and r.findings)]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
