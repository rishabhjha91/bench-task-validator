# taskcheck — quality gates for AI-agent benchmark tasks

`taskcheck` checks a Terminal-Bench / Harbor style task folder the way a careful reviewer
would before the task is accepted into a benchmark:

* **Is it well formed?** required files, valid `task.toml`, pinned Docker image and deps.
* **Is it leak-free?** hidden tests or the solution copied into the agent image; the
  instruction naming identifiers that only the reference solution uses.
* **Is the verifier sound?** tests that assert nothing, too few tests, sleeps/randomness.
* **Does it discriminate?** the oracle must pass *every* run, the untouched environment must
  fail, and every shortcut baseline you provide must fail. Different verdicts across
  repeated runs are reported as **flaky**.

[![ci](https://github.com/rishabhjha91/bench-task-validator/actions/workflows/ci.yml/badge.svg)](https://github.com/rishabhjha91/bench-task-validator/actions/workflows/ci.yml)

## Install

```bash
pip install git+https://github.com/rishabhjha91/bench-task-validator
```

## Use

```bash
taskcheck lint path/to/tasks                       # static gates only
taskcheck run  path/to/tasks --baselines baselines --repeats 3
taskcheck run  path/to/task  --format markdown     # paste into a PR / review
taskcheck lint path/to/tasks --strict              # warnings fail CI too
```

Example on [agentic-bench-tasks](https://github.com/rishabhjha91/agentic-bench-tasks):

```
PASS  cron-next-fire-dst
      run oracle                 pass  23 passed
      run none                   fail  13 failed, 10 passed
      run baseline:solve         fail  3 failed, 20 passed
PASS  rotating-log-follower
      run oracle                 pass  13 passed
      run none                   fail  9 failed, 4 passed
      run baseline:solve         fail  4 failed, 9 passed
PASS  sqlite-migration-runner
      run oracle                 pass  14 passed
      run none                   fail  8 failed, 6 passed
      run baseline:solve         fail  4 failed, 10 passed

3/3 tasks pass all gates
```

## Rules

| Rule | Severity | Why it matters |
|------|----------|----------------|
| `structure.missing-file` | error | harness cannot run the task |
| `meta.invalid-toml`, `meta.missing-key`, `meta.bad-difficulty` | error | metadata drives scheduling and reporting |
| `meta.missing-timeout` | warning | silent harness defaults cause timeouts that look like model failures |
| `docker.leaks-hidden-files` | error | agent can read the tests or the answer |
| `docker.unpinned-base`, `docker.unpinned-deps` | warning | task results drift over time |
| `instruction.too-short` / `too-long` | warning | ambiguity vs. noise |
| `instruction.no-canary` | warning | content cannot be filtered from training data |
| `instruction.placeholder` | error | TODO/TBD left in a shipped task |
| `leak.solution-identifier` | warning | instruction hints at the technique |
| `tests.no-assert`, `tests.too-few`, `tests.nondeterministic` | warning | weak or flaky verifier |
| `tests.syntax-error` | error | verifier cannot run |
| `run.oracle-fails` | error | task is unsolvable as written |
| `run.not-discriminating` | error | a shortcut or empty agent passes |
| `run.flaky` | error | verdict depends on luck, not on the agent |

## Task layout it expects

```
<task>/instruction.md  task.toml  environment/Dockerfile  environment/app/
       solution/solve.sh  tests/test.sh  tests/test_*.py
```
`solve.sh` and `test.sh` receive `APP_DIR` pointing at a fresh copy of `environment/app`.

## Development

```bash
pip install -e ".[dev]" && pytest -q && ruff check src tests
```

## Related work

This repo is one part of a small toolkit for evaluating AI coding agents:

| Repo | Role |
|------|------|
| [agentic-bench-tasks](https://github.com/rishabhjha91/agentic-bench-tasks) | original Terminal-Bench / Harbor-format tasks with hidden tests and shortcut baselines |
| [bench-task-validator](https://github.com/rishabhjha91/bench-task-validator) | `taskcheck`: quality gates a task must pass before it enters a benchmark |
| [agent-trajectory-auditor](https://github.com/rishabhjha91/agent-trajectory-auditor) | `trajaudit`: audits what an agent actually did while solving a task |

Typical flow: author a task in **agentic-bench-tasks** → gate it with **taskcheck** → run agents →
audit their trajectories with **trajaudit**.

## Author

**Rishabh Jha** — AI Evaluation & Benchmark Task Engineer (Terminal-Bench 4.0, SWE-bench-style tasks, LLM & agent evaluation)
[LinkedIn](https://www.linkedin.com/in/rishabh-jha-bbab5445/) · [GitHub](https://github.com/rishabhjha91) · rishabhinfy91@gmail.com

License: MIT.
