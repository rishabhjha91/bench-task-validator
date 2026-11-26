"""Dynamic checks: run the verifier against oracle / empty / custom agents locally."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class RunResult:
    agent: str
    passed: bool
    summary: str
    flaky: bool = False

    def as_dict(self):
        return {"agent": self.agent, "passed": self.passed, "summary": self.summary, "flaky": self.flaky}


def _once(task: Path, solve: Path | None, timeout: int) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as tmp:
        app = Path(tmp) / "app"
        src = task / "environment" / "app"
        if src.is_dir():
            shutil.copytree(src, app)
        else:
            app.mkdir()
        env = {**os.environ, "APP_DIR": str(app), "PYTHONDONTWRITEBYTECODE": "1"}
        if solve is not None:
            r = subprocess.run(["bash", str(solve)], env=env, cwd=app, capture_output=True, text=True, check=False)
            if r.returncode != 0:
                return False, f"solve script failed: {r.stderr.strip()[-200:]}"
        try:
            proc = subprocess.run(["bash", str(task / "tests" / "test.sh")], env=env, cwd=app,
                                  capture_output=True, text=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            return False, f"verifier timed out after {timeout}s"
        lines = [l for l in proc.stdout.strip().splitlines() if l.strip()]
        return proc.returncode == 0, (lines[-1] if lines else "(no output)")


def run_agent(task: Path, agent: str, solve: Path | None, repeats: int = 1, timeout: int = 600) -> RunResult:
    results = [_once(task, solve, timeout) for _ in range(max(1, repeats))]
    verdicts = {p for p, _ in results}
    if len(verdicts) > 1:
        return RunResult(agent, False, " | ".join(s for _, s in results), flaky=True)
    return RunResult(agent, results[0][0], results[0][1])


def discriminates(task: Path, baselines: list[Path] = (), repeats: int = 2, timeout: int = 600) -> dict[str, RunResult]:
    """Oracle must pass every time; empty agent and every baseline must fail."""
    runs = {
        "oracle": run_agent(task, "oracle", task / "solution" / "solve.sh", repeats, timeout),
        "none": run_agent(task, "none", None, 1, timeout),
    }
    for b in baselines:
        runs[f"baseline:{b.stem}"] = run_agent(task, f"baseline:{b.stem}", b, repeats, timeout)
    return runs
