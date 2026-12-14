# v11 builder rules

Every v11 ticket is built under these rules. Read `specs/v11/plan.md` first: its **Amendments** override any ticket or rule text they contradict, and its "Shared interfaces" section binds wave 2. The ticket's `prd.md` names your files; this file says what "smaller and the same" means and how you prove it.

## The job

Make your modules as small as they can be while every behaviour stays. Size is measured by `uv run python specs/v11/measure.py`: code lines after `ruff format` at 120 columns, and tokens. Both must go down. A change that lowers lines and raises tokens is reverted.

Ways that count, most valuable first:

1. **Delete what nothing reaches**: dead branches, parameters no caller passes, options no test or doc names, a wrapper with one caller, a constant used once, a re-export nobody imports. Prove "nothing reaches it" with a grep over `erudition/`, `scripts/`, `specs/v11/*.py` and `README.md`, not by reading one file. Code only tests reach is dead too (plan A16).
2. **Remove a mask** (a `try/except` or default that turns a failure into a normal-looking value with nobody told) when the failure cannot happen or should surface. The 12 open sites in `docs/fallback-audit.md` are assigned to tickets; you may find more in your files. A mask that the "Settled: keep" table lists stays.
3. **Merge duplicates**: two functions doing one thing, the same five lines in three places, parallel personal/scoped code paths that differ in one value.
4. **Replace hand-written machinery** with the standard library or an approved dependency (below) when the replacement is smaller and behaves the same on every input the tests and the docs name.
5. **Simplify the shape**: a data table instead of an if-chain, a dataclass instead of parallel dicts, one pass instead of three.

What does not count: joining statements, shortening names, deleting or trimming docstrings (they are outside the metric; plan A18), removing a `# platform:` comment whose behaviour is still handled, moving code to another ticket's file.

## What must not change

- **User-visible behaviour**: every message text, exit code, stdout/stderr split, JSON envelope, file written to a vault (bytes and path), MCP tool name, description, schema and return text. The only exceptions are the changes your `prd.md` lists by name.
- **MCP tool docstrings** in `erudition/server.py`: byte for byte.
- **Frozen by D8**: in `erudition/summarise.py`, `PROMPT`, its sha256 lock and `DEFAULT_SUMMARIZER`; every `specs/**/eval.md` outside v11; all of `specs/v10/`.
- **Windows and Linux paths**: a `sys.platform`/`os.name` branch and its `# platform:` comment stay unless you can show the branch is unreachable on that platform. You cannot run Windows here; CI does. When unsure, leave it.
- **Names other tickets use** (wave 2 only): the names listed under your ticket in `specs/v11/frozen-names.md` keep their name, signature, return shape and exceptions. A name only tests (or your own modules) use is yours to change; retarget the tests. Two names are frozen although only tests use them: `hooks.scope_skips_mirror` and `hooks._launch` (canary and digest tests patch them).
- **The repo's code rules** (`tests/test_code_rules.py`): every subprocess has a timeout and a checked result, git runs only through `git_utils.run_git`, text mode names its encoding, comments in `erudition/` start with `# platform:`, `# type: ignore` or `# noqa`.
- **Hook rules** (`CLAUDE.md`): hooks fail open and say so; every hook and command survives running twice and a crash at any step; concurrent writers are merged where read.

## Tests

Load the `tdd` skill before writing or changing a test.

- The suite at the wave's starting commit is the oracle. It must pass on your result: `env -u CLAUDE_CONFIG_DIR uv run pytest -q` (about 200 s; run it once at the end and once more if a timing test flakes; use `-k`/a file path while you work).
- You do not delete, skip, loosen or rewrite the assertion of an existing test. Two exceptions, each listed in your report with the reason:
  1. **Retarget**: a test reaches a private name you renamed, merged or removed (an import, a `monkeypatch.setattr` target, a direct call to a helper). Point it at the new name, or at the public behaviour the helper served. The values asserted stay the same.
  2. **A change your `prd.md` names** (a fallback fix, a legacy removal): the test of the old behaviour is replaced by a test of the new one, written first and seen failing.
- A test that only exercised code you deleted as dead (plan A16) goes with it; name it in the report with the grep that shows no caller.
- Test diffs are minimal: no reordering, reformatting or renaming. Other tickets edit the same test files in parallel and the coordinator merges them.
- The canary tests (`tests/test_canary*.py`, `tests/fixtures/canary_snapshot/`) and `tests/test_code_rules.py`, `tests/test_stress.py`, `tests/test_model_concurrency.py`, `tests/test_smoke.py` are never edited except for a retarget; a snapshot file never changes unless your PRD names the output change.
- Do not prune or merge tests to make the suite smaller. That is ticket 13.
- Every fallback fix is test-first: the test triggers the named failure and asserts the new signal. Paste the failing run, then the passing run, in your report.

## Dependencies

Approved without asking, each only if it removes more code than it adds and the tests stay green: `filelock`, `tomli-w`, `tomlkit`, `pyyaml`, `python-frontmatter`, `packaging`, `platformdirs`. Add one with `uv add <name>` (this edits `pyproject.toml` and `uv.lock`; touch nothing else in `pyproject.toml`). Name each added dependency in your report with the lines it removed. Anything else: do not add it; describe it in your report as a proposal.

A dependency that changes a message, a parse result on an input the tests or README name, or the import time of `erudition.hooks` by more than 50 ms is not "the same". Measure before and after when you add one to a module a hook imports: `uv run python -X importtime -c "import erudition.hooks" 2>&1 | tail -1`, median of 5.

**Never run `erudition hook …`, `bootstrap`, `doctor`, `lint`, `digest` or `upgrade` by hand** (plan A14): outside the test suite they act on the user's real vault.

## Gates (all run in the foreground; wait for each)

```
env -u CLAUDE_CONFIG_DIR uv run pytest -q
uv run ruff check erudition tests scripts specs/v11
uv run mypy erudition
env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check
uv run python specs/v11/oracle.py strings
uv run python specs/v11/measure.py --files
```

`oracle.py check` must print `oracle: identical` unless your `prd.md` names a surface change; then paste its diff in the report and do not rewrite `specs/v11/oracle/` yourself. `oracle.py strings` always exits 0: paste its output and account for every line (plan A13).

## Shell constraints in this account

- A guard hook reads every Bash command's text. It blocks a command that contains the name of the vault's access lock file or machine manifest file, an `erudition access …`/`zone …`/`scope add|show|export` invocation, a force push, `reset --hard`, `clean -f`, `branch -D`, `checkout .` or `restore .`, even inside a quoted string, a heredoc or a commit message. To grep for such text or run such a script, put it in a file with the Write tool and run the file.
- Tests run as the personal account: always `env -u CLAUDE_CONFIG_DIR uv run pytest …`.
- **Python 3.11.** A fresh worktree's `uv sync` may pick a newer Python, on which docstrings are dedented and `oracle.py check` reports every MCP tool as changed. Start with `uv sync --python 3.11` and confirm `.venv/bin/python --version` says 3.11.
- Never push, never switch the main checkout's branch, never touch another worktree. Commit on your worktree's branch with short messages and no co-author or "generated with" trailers.
- A PostToolUse hook runs `ruff check` on every `.py` file you write and blocks on a finding; fix it and go on.

## Your report (the final message)

1. `measure.py --files` rows for your modules, before and after (code lines and tokens per file).
2. What you removed or merged, grouped by the five ways above, each with `file:line` at the starting commit and one line of evidence (the grep, the test, the reason).
3. Every test you changed, added or removed, with which exception applies.
4. Each fallback fix: the failing run and the passing run.
5. Dependencies added.
6. Every gate's command and its last lines of output.
7. What you looked at and left, and why (a behaviour that needs it). This list is the input to the floor proof, so be specific: "`_place` keeps its Windows branch: `tests/test_guard_repos.py::test_git_bash_drive` needs it".
8. Anything outside your files that should change (for ticket 12).
