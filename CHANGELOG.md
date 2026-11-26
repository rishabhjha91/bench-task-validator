# Changelog

## 0.3.0
Found by running `taskcheck` against the real tasks in
[agentic-bench-tasks](https://github.com/rishabhjha91/agentic-bench-tasks):
- Task paths are resolved to absolute paths, so `taskcheck run` works from any directory.
- `leak.solution-identifier` only looks at code-like identifiers (snake_case, camelCase,
  digits, or inside `code spans`), and allows names that exist in the starting environment
  (including file and folder names) or that the hidden tests check. Plain English in
  solution comments no longer produces warnings.
- `tests.no-assert` understands module-level assertion helpers (`def check(a, b): assert ...`).

## 0.2.0
- `run` subcommand: oracle / empty-agent / baseline matrix with repeat-based flake detection.
- Markdown and JSON reports, `--strict` mode.

## 0.1.0
- Static lint: structure, `task.toml` metadata, Dockerfile leakage and pinning,
  instruction length / canary / placeholders, test quality.
