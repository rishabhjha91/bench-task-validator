from taskcheck.lint import lint
from taskcheck.model import Severity


def rules(findings, sev=None):
    return {f.rule for f in findings if sev is None or f.severity is sev}


def test_good_task_has_no_errors(task_factory):
    assert rules(lint(task_factory()), Severity.ERROR) == set()


def test_missing_files(task_factory):
    t = task_factory(**{"solution/solve.sh": None})
    assert "structure.missing-file" in rules(lint(t), Severity.ERROR)


def test_bad_toml_and_missing_keys(task_factory):
    assert "meta.invalid-toml" in rules(lint(task_factory("a", **{"task.toml": "[metadata\n"})))
    t = task_factory("b", **{"task.toml": "[metadata]\ncategory='x'\n"})
    found = rules(lint(t))
    assert "meta.missing-key" in found and "meta.missing-timeout" in found


def test_bad_difficulty(task_factory):
    t = task_factory(**{"task.toml": "[metadata]\ndifficulty='insane'\ncategory='x'\n"})
    assert "meta.bad-difficulty" in rules(lint(t), Severity.ERROR)


def test_dockerfile_leaking_tests_is_error(task_factory):
    t = task_factory(**{"environment/Dockerfile": "FROM python:3.12\nCOPY tests/ /tests/\n"})
    assert "docker.leaks-hidden-files" in rules(lint(t), Severity.ERROR)


def test_unpinned_base_and_deps(task_factory):
    t = task_factory(**{"environment/Dockerfile": "FROM python\nRUN pip install pytest requests\n"})
    found = rules(lint(t), Severity.WARNING)
    assert {"docker.unpinned-base", "docker.unpinned-deps"} <= found


def test_short_instruction_and_missing_canary(task_factory):
    t = task_factory(**{"instruction.md": "Fix it."})
    assert {"instruction.too-short", "instruction.no-canary"} <= rules(lint(t))


def test_placeholder_is_error(task_factory):
    from conftest import INSTRUCTION
    t = task_factory(**{"instruction.md": INSTRUCTION + "\nTODO: describe edge cases"})
    assert "instruction.placeholder" in rules(lint(t), Severity.ERROR)


def test_solution_identifier_leak(task_factory):
    from conftest import INSTRUCTION
    sol = "cat > \"$APP_DIR/calc.py\" <<'EOF'\ndef add(a, b):\n    return _checked_integer_sum(a, b)\nEOF\n"
    t = task_factory(**{"solution/solve.sh": sol,
                        "instruction.md": INSTRUCTION + "\nHint: use _checked_integer_sum."})
    assert "leak.solution-identifier" in rules(lint(t))


def test_public_api_named_in_instruction_is_not_a_leak(task_factory):
    assert "leak.solution-identifier" not in rules(lint(task_factory()))


def test_tests_without_asserts_and_too_few(task_factory):
    t = task_factory(**{"tests/test_outputs.py": "def test_nothing():\n    x = 1\n"})
    found = rules(lint(t))
    assert {"tests.no-assert", "tests.too-few"} <= found


def test_nondeterministic_test(task_factory):
    body = "import random\n" + "\n".join(
        f"def test_{i}():\n    assert random.random() < 2" for i in range(5))
    assert "tests.nondeterministic" in rules(lint(task_factory(**{"tests/test_outputs.py": body})))


def test_assert_helper_counts_as_assertion(task_factory):
    body = ("def check(a, b):\n    assert a == b\n\n"
            + "\n".join(f"def test_{i}():\n    check({i}, {i})\n" for i in range(5)))
    assert "tests.no-assert" not in rules(lint(task_factory(**{"tests/test_outputs.py": body})))


def test_plain_english_is_not_a_leak(task_factory):
    from conftest import INSTRUCTION
    sol = "# Rotation handling: drain the rotated file first\n" + \
        "cat > \"$APP_DIR/calc.py\" <<'EOF'\ndef add(a, b):\n    return a + b\nEOF\n"
    t = task_factory(**{"solution/solve.sh": sol,
                        "instruction.md": INSTRUCTION + "\nRotation must not lose the rotated file."})
    assert "leak.solution-identifier" not in rules(lint(t))
