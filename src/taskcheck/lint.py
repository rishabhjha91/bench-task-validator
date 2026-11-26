"""Static checks on a Harbor / Terminal-Bench style task folder."""
from __future__ import annotations

import ast
import re
import tomllib
from pathlib import Path

from .model import Finding, Severity

REQUIRED_FILES = [
    "instruction.md",
    "task.toml",
    "environment/Dockerfile",
    "solution/solve.sh",
    "tests/test.sh",
]
REQUIRED_META = ["difficulty", "category"]
CANARY_RE = re.compile(r"canary GUID [0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{5,}\b")
# A "code-like" identifier: snake_case, camelCase, dunder or contains digits.
CODEY_RE = re.compile(r"^(?=.*(?:_|[a-z][A-Z]|\d))[A-Za-z_][A-Za-z0-9_]*$")
CODE_SPAN_RE = re.compile(r"`([^`]+)`")
# Identifiers that commonly appear in both solutions and instructions without leaking anything.
COMMON = {"return", "import", "Exception", "ValueError", "datetime", "string", "number",
          "python", "pytest", "sqlite3", "module", "function", "package"}


def _f(rule, sev, msg, path=""):
    return Finding(rule, sev, msg, path)


def check_structure(task: Path) -> list[Finding]:
    out = []
    for rel in REQUIRED_FILES:
        if not (task / rel).is_file():
            out.append(_f("structure.missing-file", Severity.ERROR, f"missing {rel}", rel))
    return out


def check_metadata(task: Path) -> list[Finding]:
    path = task / "task.toml"
    if not path.is_file():
        return []
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        return [_f("meta.invalid-toml", Severity.ERROR, f"task.toml does not parse: {exc}", "task.toml")]
    out = []
    meta = data.get("metadata", {})
    for key in REQUIRED_META:
        if key not in meta:
            out.append(_f("meta.missing-key", Severity.ERROR, f"[metadata].{key} is required", "task.toml"))
    if meta.get("difficulty") not in (None, "easy", "medium", "hard"):
        out.append(_f("meta.bad-difficulty", Severity.ERROR,
                      f"difficulty must be easy/medium/hard, got {meta.get('difficulty')!r}", "task.toml"))
    for section in ("verifier", "agent"):
        if "timeout_sec" not in data.get(section, {}):
            out.append(_f("meta.missing-timeout", Severity.WARNING,
                          f"[{section}].timeout_sec not set; harness default will be used", "task.toml"))
    return out


def check_dockerfile(task: Path) -> list[Finding]:
    path = task / "environment" / "Dockerfile"
    if not path.is_file():
        return []
    out = []
    lines = path.read_text(encoding="utf-8").splitlines()
    for no, line in enumerate(lines, 1):
        stripped = line.strip()
        upper = stripped.upper()
        if upper.startswith(("COPY", "ADD")) and re.search(r"\b(tests?|solution|solve\.sh)\b", stripped):
            out.append(_f("docker.leaks-hidden-files", Severity.ERROR,
                          f"line {no} copies tests or solution into the agent image", "environment/Dockerfile"))
        if upper.startswith("FROM") and (":" not in stripped or stripped.endswith(":latest")):
            out.append(_f("docker.unpinned-base", Severity.WARNING,
                          f"line {no}: base image tag is not pinned", "environment/Dockerfile"))
        if "pip install" in stripped and re.search(r"pip install(?:\s+-\S+)*\s+[A-Za-z][\w\-]*(\s|$)", stripped) \
                and "==" not in stripped:
            out.append(_f("docker.unpinned-deps", Severity.WARNING,
                          f"line {no}: pip packages without pinned versions", "environment/Dockerfile"))
    return out


def check_instruction(task: Path, min_words=80, max_words=1200) -> list[Finding]:
    path = task / "instruction.md"
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    out = []
    words = len(re.findall(r"\w+", re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)))
    if words < min_words:
        out.append(_f("instruction.too-short", Severity.WARNING,
                      f"{words} words; under-specified tasks produce ambiguous verdicts", "instruction.md"))
    if words > max_words:
        out.append(_f("instruction.too-long", Severity.WARNING, f"{words} words", "instruction.md"))
    if not CANARY_RE.search(text):
        out.append(_f("instruction.no-canary", Severity.WARNING,
                      "no canary GUID; content cannot be filtered from training corpora", "instruction.md"))
    if re.search(r"\b(TODO|TBD|FIXME)\b", text):
        out.append(_f("instruction.placeholder", Severity.ERROR, "contains TODO/TBD/FIXME", "instruction.md"))
    return out


def solution_identifiers(task: Path) -> set[str]:
    sol = task / "solution"
    idents: set[str] = set()
    if not sol.is_dir():
        return idents
    for file in sol.rglob("*"):
        if file.is_file():
            idents.update(IDENT_RE.findall(file.read_text(encoding="utf-8", errors="ignore")))
    return idents


def _code_identifiers(text: str) -> set[str]:
    return {i for i in IDENT_RE.findall(text) if CODEY_RE.match(i)}


def check_leakage(task: Path, starting_idents: set[str] | None = None) -> list[Finding]:
    """Flag code identifiers that only the oracle uses but the instruction names.

    Names the hidden tests check (e.g. required status values) are part of the stated
    contract and are allowed too. Only code-like identifiers count (snake_case, camelCase, digits), either anywhere in
    the instruction or inside `code spans`. Names already present in the starting
    environment (files, folders, public API) are allowed, because the instruction has to
    be able to point at them.
    """
    instr = task / "instruction.md"
    if not instr.is_file():
        return []
    if starting_idents is None:
        starting_idents = set()
        env = task / "environment"
        for file in env.rglob("*"):
            starting_idents.update(IDENT_RE.findall(file.name))
            if file.is_file():
                starting_idents.update(IDENT_RE.findall(file.read_text(encoding="utf-8", errors="ignore")))
        # names the verifier itself checks are part of the contract, not a hint
        for file in (task / "tests").rglob("*.py"):
            starting_idents.update(IDENT_RE.findall(file.read_text(encoding="utf-8", errors="ignore")))
    text = instr.read_text(encoding="utf-8")
    named = _code_identifiers(text)
    for span in CODE_SPAN_RE.findall(text):
        named.update(IDENT_RE.findall(span))
    leaked = (solution_identifiers(task) - starting_idents - COMMON) & named
    if leaked:
        return [_f("leak.solution-identifier", Severity.WARNING,
                   "instruction names identifiers that only exist in the oracle: "
                   + ", ".join(sorted(leaked)), "instruction.md")]
    return []


def check_tests(task: Path, min_tests=5) -> list[Finding]:
    tests_dir = task / "tests"
    if not tests_dir.is_dir():
        return []
    out = []
    count = 0
    for file in tests_dir.glob("test_*.py"):
        try:
            tree = ast.parse(file.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            out.append(_f("tests.syntax-error", Severity.ERROR, str(exc), f"tests/{file.name}"))
            continue
        # helpers defined in the module that themselves assert count as assertions
        helpers = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)
                   and not n.name.startswith("test_") and any(isinstance(x, ast.Assert) for x in ast.walk(n))}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                count += 1
                calls = {c.func.id for c in ast.walk(node)
                         if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
                if not any(isinstance(n, ast.Assert) for n in ast.walk(node)) and \
                        "raises" not in ast.unparse(node) and not (calls & helpers):
                    out.append(_f("tests.no-assert", Severity.WARNING,
                                  f"{node.name} asserts nothing", f"tests/{file.name}"))
                src = ast.unparse(node)
                if re.search(r"time\.sleep\(|random\.|datetime\.now\(", src):
                    out.append(_f("tests.nondeterministic", Severity.WARNING,
                                  f"{node.name} uses sleep/random/now(); risk of flaky verdicts",
                                  f"tests/{file.name}"))
    if count < min_tests:
        out.append(_f("tests.too-few", Severity.WARNING,
                      f"only {count} test functions (minimum {min_tests})", "tests/"))
    return out


ALL_CHECKS = [check_structure, check_metadata, check_dockerfile, check_instruction,
              check_leakage, check_tests]


def lint(task: Path) -> list[Finding]:
    findings: list[Finding] = []
    for check in ALL_CHECKS:
        findings.extend(check(task))
    return findings
