---
version: v11
status: building
signed_off: 2026-12-12
build: orchestrated
---

# v11: the floor (Erudition 0.12.0)

**Goal:** the smallest `erudition/` and the smallest test suite that still do everything 0.11.0 does, with the evidence that neither can go lower without losing a behaviour.

The user asked for a 100x cut (15,805 lines to about 158). That is not reachable: the MCP tool descriptions alone, which are the tools' interface, are longer. So the version's deliverable is the floor, the proof of it, and a before/after comparison against `5a35ca2`.

Scope source: the user's brief and answers in the planning thread, 2026-12-12 (Q1–Q8 and the five follow-ups). The user signed the plan off in advance in that thread ("Sign off the plan", "You have my go") and left for the build, so the spec critic's findings are fixed or rejected by the coordinator and logged under Amendments.

## Baseline (`5a35ca2`, measured 2026-12-12 with `specs/v11/measure.py`)

| Area | Files | Raw lines | Code lines | Tokens | Docstring lines |
|---|---|---|---|---|---|
| `erudition/` | 41 | 15,805 | 11,917 | 99,062 | 2,133 |
| `tests/` | 73 | 21,670 | 17,116 | 140,531 | 487 |
| `scripts/` | 3 | 1,110 | 952 | 7,061 | 98 |

Code lines and tokens leave out blank lines, comments and docstrings.

Tests: `1878 passed, 8 skipped, 2 deselected in 197.80s`. Black-box surface: `specs/v11/oracle/` (MCP tools and every command's `--help`) and `specs/v11/strings.txt` (every string constant in `erudition/`).

## Decisions (the user's, 2026-12-12)

| # | Decision |
|---|---|
| D1 | "The same" means functionality is 1-to-1 with 0.11.0, or better. The Python import surface is not frozen; the CLI, the hooks' output and exit codes, the MCP tools, the files written to a vault and the user-visible messages are. |
| D2 | Legacy goes: the 0.6.x `[scopes]` and `scope_config_dir` readers and `access migrate`; the 0.7.3 lock compatibility test; upgrade steps for versions before 0.10; and anything that exists only to serve those. |
| D3 | New dependencies are allowed where they remove code and keep behaviour. |
| D4 | The metric is code lines after `ruff format` at 120 columns (docstrings, comments and blanks left out), with tokens beside it. Tokens decide a tie: a change that lowers lines and raises tokens is not a win. |
| D5 | The test floor: every mutant the full suite kills on the final code is still killed by the smaller suite. |
| D6 | Scope is the whole repo, with nothing broken. |
| D7 | Windows support stays and CI tests it; nothing is verified on Windows locally. A red Windows job stops the merge. |
| D8 | Frozen: every `specs/**/eval.md` outside v11, all of `specs/v10/`, and in `erudition/summarise.py` the `PROMPT` text, its sha256 lock and `DEFAULT_SUMMARIZER`. |
| D9 | One release, 0.12.0, at the end, only with every gate green. A red gate leaves the PR open and releases nothing. |
| D10 | The 12 open sites in `docs/fallback-audit.md` are fixed here, test-first, each in the ticket that owns its file. They are the sanctioned behaviour changes ("or better"). |
| D11 | Build mode orchestrated: one builder per ticket in its own worktree, a fresh critic each, Claude models. |

Coordinator's rulings where the brief was silent:

- `specs/` history (v1–v10 plans and tickets) is a record, not code. It is left as it is; cutting it removes no behaviour and loses the reasons. `README.md` and `WHY.md` change only where a removed feature is described.
- `erudition scope` (the v5 aliases) goes with D2 only if every subcommand is a pure alias of an `access`/`zone` command. The `--scope <name>` flag on hooks, `bootstrap`, `doctor` and `digest` is current and stays.
- A vault still in the 0.6.x shape gets one clear error naming 0.11.0 as the last version that can migrate it. It is never read as "no access table".

## In scope

| # | Ticket | Wave |
|---|---|---|
| 01 | baseline: metric, oracle, mutation baseline, the fallback record | 0 (done inline) |
| 02 | legacy-removal (D2) | 1 |
| 03 | hooks: `hooks`, `gate`, `guard`, `worktree`, `launch`, `memory_sync` | 2 |
| 04 | access-core: `access`, `refusals`, `suggest`, `terms` | 2 |
| 05 | access-cli: `access_cli`, `scope_cli`, `scope`, `denyrules` | 2 |
| 06 | server: `server`, `cli`, `search_index`, `taxonomy`, `config`, `__main__` | 2 |
| 07 | setup: `bootstrap`, `installed`, `doctor` | 2 |
| 08 | upgrade: `upgrade` | 2 |
| 09 | notes: `lint`, `render`, `interface`, `manifest` | 2 |
| 10 | digest: `digest`, `transcript`, `gitsource`, `summarise`, `redact`, `pending`, `state`, `verdicts` | 2 |
| 11 | writes: `logline`, `dailynote`, `git_utils`, `workdir` | 2 |
| 12 | consolidate: what only shows across modules (duplicate helpers, modules that should merge, `scripts/`) | 3 |
| 13 | test-floor: the smallest suite that kills the same mutants (D5) | 4 |
| 14 | floor-report: the proof and the before/after comparison | 5 |
| 15 | release-smoke: 0.12.0 and the smoke run on the real setup | 6 |

Every builder follows `specs/v11/rules.md`.

## Shared interfaces between wave-2 tickets

Wave 2 runs in parallel on disjoint files. A name one ticket's module exports and another ticket's module imports is **frozen in wave 2**: same name, same signature, same return shape, same exceptions. Ticket 12 may change them afterwards, alone. Two contracts change on purpose, and both sides are written against the text here:

- **`git_utils.unsafe_daily_lines`** (ticket 11 defines, ticket 03 calls): returns the list of problems as today when the scan ran; raises `git_utils.ScanFailed(RuntimeError)` when `git status` or `git diff` fails or can't be run. Ticket 03 treats **any** exception from the call as "scan could not run": the Stop holds the commit and says so. Ticket 03 does not import `ScanFailed`.
- **`git_utils.conflicted_files`** (ticket 11): `git grep` exit 1 means none; a higher exit raises `OSError`, which `sync_at_stop` and `sync_at_session_start` already turn into a "git sync skipped" warning. No caller changes.

## Non-goals

- Dropping Windows, or any feature, to reach a number.
- Changing a user-visible message, exit code, tool description or file format, except the D10 fixes and the D2 removals.
- Rewriting `specs/` history, the summariser prompt or its eval material (D8).
- Golfing: denser lines that the metric counts the same.

## Coordinator steps between waves

After every wave the coordinator, on `refactor/v11-shrink`:

1. checks each worktree's `git diff --name-only` against the ticket's may-touch list;
2. merges the passing tickets in this order: 11, 09, 04, 05, 10, 07, 08, 06, 03 (definers before users), resolving `pyproject.toml` by taking the union of dependencies and regenerating `uv.lock` with `uv lock`;
3. runs every gate in `rules.md` on the merged tree;
4. after wave 2, adds one end-to-end test that only exists once 03 and 11 are both in: a personal Stop on a vault where `git status` fails holds the commit and says so in `systemMessage`;
5. regenerates `specs/v11/frozen-names.md` (after wave 1) and re-records the oracle when a ticket's PRD named the surface change and the diff is exactly that;
6. pastes the evidence on the board.

The coordinator owns `specs/v11/*.py` (`measure.py`, `oracle.py`, `frozen_names.py`, `compare_mutants.py`, `delete_probe.py`), the `[tool.mutmut]` table in `pyproject.toml` and `.gitignore`.

## Amendments

**These override any ticket or rule text they contradict.**

### 2026-12-12: spec critic (fresh context, 25 items; all fixed here, none rejected)

**A1. Ticket 02, tests and fixtures in the legacy format.** A test whose subject is current behaviour keeps every assertion; only its manifest setup is rewritten as the v6 tables (`[access]`, `[accounts]`, `[zones]`, `account_config_dir`) that 0.11.0's migrate produces for the same `[scopes]` input. This applies to the scoped worlds in `tests/test_hooks_scope.py`, `tests/test_server_scope.py`, `tests/test_bootstrap_scope.py`, `tests/test_bug_sweep_v7.py`, `tests/test_readme_examples.py`, `tests/access_world.py`, and to the CI fixture under `tests/fixtures/vault/System/` (the manifest the `bootstrap-smoke` job uses). To get the v6 text for a fixture, run 0.11.0's migration function on it in a scratch script **before** deleting the reader, and commit the result. Only tests of the v5 reader itself, of the migrate command and of v5-only lookups are removed. New eval check: replay the `bootstrap-smoke` job's steps from `.github/workflows/tests.yml` against a temp `HOME` and a copy of the fixture vault; every step exits as the job expects. `compat` is a job in `tests.yml` (remove the job) and `README.md` names it (remove the mention).

**A2. Ticket 02, where the refusal is raised.** `access.load_access` raises the message without the path when its data holds `[scopes]` (or a host section holds `scope_config_dir`); `load_manifest` prefixes the path. The branches in the access commands that today tell the user to run migrate before a v6 command can work become unreachable once the manifest load raises: delete them. The guard's admin pattern in `guard.py` keeps `migrate` in its list (a work account must still not be able to run 0.11.0's migrate). Eval check 3's grep is `access migrate|def migrate|_v5_|parse_scopes|scope_config_dir|JSON_DOCTOR_SINCE|\[scopes\]`, and the allowed hits are the refusal, its message and the guard pattern. `render.py`'s "Not migrated:" Dashboard line and `lint.py`'s use of the word are current and stay.

**A3. Ticket 02, what stays (the keep-list).** `ScopeSpec`, `Scope` (`name`, `spec`), `AccountView`, `approved_scope`, `shell_scope`, `bootstrap.scope_config_dir` (the function: check which part reads the legacy host key and remove only that), `scope.scope_config_dirs` if anything current still calls it after the reader goes. Collapsing what is left of `Scope`/`ScopeSpec` is ticket 12's.

**A4. Ticket 02, downgrades.** `erudition upgrade --to <x>` with `x` below 0.10.0 is refused before anything is installed: `❌ upgrade: 0.12 can't install versions before 0.10.0; run uv tool install --force erudition-mcp==<x>`. `JSON_DOCTOR_SINCE` and the branch it guards go; the downgrade tests that target older versions are rewritten to target 0.10.x or to assert the refusal.

**A5. Ticket 03, the dead branch stays.** `tests/test_canary.py` patches `hooks.scope_skips_mirror` to prove the canary sweep catches a mirror write. Do not remove the function or the branch at the scoped Stop.

**A6. Ticket 03, exact Stop behaviour (fixes 1 and 7).** A personal Stop's `systemMessage` is these lines, in this order, each present only when its condition holds, joined by newlines; each is also printed to stderr as today:

1. the memory-sync refusal text, or `memory sync failed: <error>`;
2. the lint message (as today), or `lint skipped: <error>`;
3. `dashboard render skipped: <error>`;
4. `deny rules not refreshed: <error>`;
5. one of: `git sync skipped: <manifest error>`; the scan-hit lines (as today); `⚠️ Daily scan could not run (<error>); not committed. The next Stop retries.`; or each `sync_at_stop` warning.

If the catch-all fires, the lines gathered so far are kept and `erudition hook stop failed: <error>` is appended. "Could not run" in a personal Stop: `automation.enabled` is true and either `_load_interface` raises or `unsafe_daily_lines` raises anything. A vault that declares no interface (returns `None` without raising) has no scan and syncs as today. In a scoped Stop: `automation.enabled` is true and either the interface load raised (today that sets `interface = None` and skips the scan silently; keep the two cases apart) or the scan raised; the Stop is held with `SCOPE_STATUS["held"]`. `stop_payload`'s signature may change; retarget its tests to the same observable payload and stderr.

**A7. Ticket 03, fix 2.** An empty-string `command` allows silently, as today. "Unreadable" is: stdin is not a JSON object, `tool_input` is not an object, or `command` is missing or not a string. Eval check 8 is replaced by the tests; no builder runs `erudition hook …` by hand (A14).

**A8. Ticket 03, fix 3.** The scoped Stop held for a missing upstream uses a new fixed line: `SCOPE_STATUS["upstream"] = "Vault commit held: the branch has no upstream; open a personal session."`

**A9. Ticket 03, fix 9.** `session_start_payload` (or its caller) treats `FileNotFoundError`/`NotADirectoryError` as today (no note, no line). Any other `OSError` on the note adds the line `⚠️ <note path>: <error>` and the payload still goes out with every other line; it must not fall into the catch-all that empties the payload.

**A10. Ticket 04, fix 4.** The fix applies when the lock is a `LockProblem` whose kind is not `missing`. A vault with no lock has never approved an account, so there is no work account to mistake; it behaves as today. This keeps `tests/test_digest_hooks.py` and `tests/test_portable_hooks.py` (no lock, transcripts outside `~/.claude`) passing unchanged.

**A11. Ticket 11, fix 1.** When `HEAD` does not resolve (a repo with no commit), a non-`??` Daily in the status is read whole from the working tree. `ScanFailed` is raised when `git status` fails, or when `HEAD` resolves and the `git diff` fails.

**A12. Tickets 03, 04, 11: Done covers every check in the eval table**, the fallback-fix checks included. The owed keep test in 03 asserts existing behaviour, so it only has to pass, and to fail when the `except` it covers is removed (show that once).

**A13. Strings.** `oracle.py strings` lists every string constant gone or new since the recording. Every builder pastes its output in the report and accounts for each line (moved, merged duplicate, removed with dead code, named change). The critic reads it. A message that changed and is not a named change fails the ticket.

**A14. No hook runs by hand.** No builder or critic runs `erudition hook …`, `erudition bootstrap`, `erudition doctor`, `erudition lint`, `erudition digest` or `erudition upgrade` outside the test suite: without a temp vault they act on whatever vault the user's config resolves to (a personal Stop commits and pushes it). The start-up check in `rules.md` and ticket 12 is an import-time measurement instead: `uv run python -X importtime -c "import erudition.hooks" 2>&1 | tail -1` (cumulative microseconds), median of 5, before and after; more than 50 ms slower fails.

**A15. Dependencies.** `click` and `pydantic` are not approved (`click` changes every `--help`; `pydantic` in a hook's import path breaks A14's budget). The list is `filelock`, `tomli-w`, `tomlkit`, `pyyaml`, `python-frontmatter`, `packaging`, `platformdirs`.

**A16. One rule for code only tests reach.** A function, method, parameter or class reached from `tests/` but from nothing in `erudition/`, `scripts/`, `README.md` or an entry point (a CLI runner, an MCP tool, a hook) is dead: remove it with the tests that only exercised it, and name both in the report. (`rules.md` way 1 said "no hit in tests"; this replaces it.)

**A17. Frozen names.** `specs/v11/frozen-names.md` lists, per ticket, the names another ticket's module uses. Those are frozen in wave 2. A name only tests use is the owning ticket's to change. Test diffs are minimal: no reordering, no reformatting, no renames of tests.

**A18. Docstrings** are outside the metric. Change one only when a code change makes it false; a function that goes takes its docstring with it. MCP tool docstrings never change.

**A19. Mutation config (ticket 13).** The coordinator commits the `[tool.mutmut]` change (no `only_mutate`; `also_copy` for what the tests read outside `tests/`) and ignores `mutants/`. The command is `env -u CLAUDE_CONFIG_DIR uv run --with mutmut==3.10.0 mutmut run --max-children 4`, from an empty `mutants/` for every comparison run (mutmut keeps cached verdicts when only `conftest.py` or a helper changes). `K` = mutants whose status is `killed` or `timeout` with the full suite. With the reduced suite, a mutant of `K` must be `killed` or `timeout`; one that reads `survived` is first rerun alone with the full suite (`mutmut run <name>`) to rule out a flake before its cluster is sent back. The bite (check 6) reruns one named mutant, not the whole package. Coverage check 3 runs as `env -u CLAUDE_CONFIG_DIR uv run --with pytest-cov pytest …`. Check 4 compares against the tests that exist at ticket 13's starting commit: a test an older eval names and ticket 02 removed is not "missing".

**A20. The deletion probe (ticket 14) runs before ticket 13**, on the tree ticket 12 left, with the full suite, using per-test coverage (`pytest-cov --cov-context=test`) to pick the tests that cover each statement. A deletion that passes is **applied only when the statement is unreachable** (shown by grep or by the control flow). Every other passing deletion is listed in `specs/v11/evidence/deletions.md` as a coverage gap (a behaviour no test pins), and ticket 13 adds one test for each gap that is user-visible. Statements no test covers are listed separately, not counted as passing. Order of the last waves: 12, then the probe, then 13, then the report.

**A21. Ticket 12 also collapses** what ticket 02 left of `Scope`/`ScopeSpec` (built only from the lock in `bootstrap` and `doctor`).

**A22. Ticket 01** is complete when `specs/v11/evidence/baseline.md` exists with the test run and the measure table; the mutation table is appended when its run finishes.

### 2026-12-12: wave-2 rulings (coordinator, from the critics' reports; evidence in `evidence/wave2.md`)

**A23.** Fix 4 applies on the hooks' "no vault found" path too (the hook passes an `unreadable` lock): it is the same rule and fails closed.

**A24.** Ticket 09's two mask fixes stand: a broken access table raises to `load_interface`'s caller instead of reading as "no accounts" (which silently disabled lint L15), and an unreadable (not missing) threads file fails the CURRENT render, which SessionStart already reports as a ⚠️ line.

**A25.** Ticket 10's mask fix stands: a failing `git log` skips the repo with `git log failed` in the digest report's skipped list instead of counting zero commits.

**A26.** After fix 8, a vault whose repo stops being one mid-turn gets `⚠️ git sync skipped: git grep failed: …` from either sync, instead of the `git add`/`git fetch` failure line. Accepted as a consequence of fix 8.

**A27.** The mutation runs leave out the MCP-over-stdio tests (`tests/test_canary.py::test_tools_over_stdio_never_output_a_canary`, `tests/test_concurrency_accounts.py::test_two_accounts_and_the_stop_loop_lose_nothing`; the smoke test is already out) and `tests/test_upgrade.py::test_the_child_script_runs_alone_on_a_bare_interpreter` (`pyproject.toml`): under mutmut the MCP client's stderr is closed and the bare interpreter can't import the mutated package. Both run in every normal suite run.

**A25. Ticket 13 deferred (user, 2026-12-14).** After about 40 hours, most of it 17-hour mutation runs, the user stopped the version and chose to ship 0.12.0 with the full suite. The reduced suite stays on `v11/13-integration`, unmerged, and the A19 check moves to `specs/backlog.md`. The reduced run's verdicts are not trusted: it gave false kills (23 of 24 sampled "killed" mutants survived alone). The floor report states the full-suite mutation score as an upper bound for the same reason.
