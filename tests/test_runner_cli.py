import json

from taskcheck.cli import main
from taskcheck.runner import discriminates


def test_good_task_discriminates(task_factory):
    runs = discriminates(task_factory(), repeats=2)
    assert runs["oracle"].passed and not runs["oracle"].flaky
    assert not runs["none"].passed


def test_baseline_that_passes_is_flagged(task_factory, tmp_path, capsys):
    task = task_factory()
    base = tmp_path / "baselines" / task.name
    base.mkdir(parents=True)
    (base / "solve.sh").write_text(task.joinpath("solution/solve.sh").read_text())
    code = main(["run", str(task), "--baselines", str(tmp_path / "baselines"), "--format", "json"])
    out = json.loads(capsys.readouterr().out)
    assert code == 1
    assert any(f["rule"] == "run.not-discriminating" for f in out[0]["findings"])


def test_broken_oracle_is_flagged(task_factory, capsys):
    task = task_factory(**{"solution/solve.sh": "true\n"})
    assert main(["run", str(task)]) == 1
    assert "run.oracle-fails" in capsys.readouterr().out


def test_flaky_verifier_is_detected(task_factory, capsys):
    flaky = ("import os, sys, pathlib\nsys.path.insert(0, os.environ['APP_DIR'])\n"
             "from calc import add\n"
             "STATE = pathlib.Path(os.environ['APP_DIR']).parent.parent / 'flip'\n"
             + "\n".join(f"def test_{i}():\n    assert add(1, 1) == 2\n" for i in range(4))
             + "\ndef test_flip():\n    first = not STATE.exists()\n    STATE.touch()\n    assert first\n")
    task = task_factory(**{"tests/test_outputs.py": flaky})
    import tempfile

    import taskcheck.runner as r
    shared = tempfile.mkdtemp()
    orig = tempfile.TemporaryDirectory

    class Shared(orig):
        def __init__(self, *a, **k):
            super().__init__(dir=shared)
    r.tempfile.TemporaryDirectory = Shared
    try:
        res = r.run_agent(task, "oracle", task / "solution" / "solve.sh", repeats=3)
    finally:
        r.tempfile.TemporaryDirectory = orig
    assert res.flaky


def test_markdown_report_and_folder_discovery(task_factory, tmp_path, capsys):
    task_factory("one")
    task_factory("two", **{"environment/Dockerfile": "FROM python:3.12\nCOPY solution/ /s/\n"})
    code = main(["lint", str(tmp_path), "--format", "markdown"])
    out = capsys.readouterr().out
    assert code == 1
    assert "| `one` | ✅" in out and "| `two` | ❌" in out


def test_strict_mode_fails_on_warnings(task_factory, capsys):
    t = task_factory(**{"environment/Dockerfile": "FROM python\nCOPY app/ /app/\n"})
    assert main(["lint", str(t)]) == 0
    assert main(["lint", str(t), "--strict"]) == 1


def test_no_tasks_found(tmp_path, capsys):
    assert main(["lint", str(tmp_path)]) == 2
