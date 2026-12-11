---
version: v11
status: planning
build: orchestrated
---

# v11: the floor (Erudition 0.12.0)

**Goal:** the smallest `erudition/` and the smallest test suite that still do everything 0.11.0 does, with the evidence that neither can go lower without losing a behaviour.

The user asked for a 100x cut (15,805 lines to about 158). That is not reachable: the MCP tool descriptions alone, which are the tools' interface, are longer. So the version's deliverable is the floor, the proof of it, and a before/after comparison against `5a35ca2`.

Scope source: the user's brief and answers in the planning thread, 2026-12-12 (Q1–Q8 and the five follow-ups). The user signed the plan off in advance in that thread ("Sign off the plan", "You have my go") and left for the build, so the spec critic's findings are fixed or rejected by the coordinator and logged under Amendments.

## Baseline (`5a35ca2`, measured 2026-12-12 with `specs/v11/measure.py`)

| Area | Files | Raw lines | Code lines | Tokens |
|---|---|---|---|---|
| `erudition/` | 41 | 15,805 | 14,050 | 99,613 |
| `tests/` | 73 | 21,670 | 17,603 | 140,713 |
| `scripts/` | 3 | 1,110 | 1,050 | 7,087 |

Tests: `1878 passed, 8 skipped, 2 deselected in 197.80s`. Black-box surface: `specs/v11/oracle/` (MCP tools and every command's `--help`).

## Decisions (the user's, 2026-12-12)

| # | Decision |
|---|---|
| D1 | "The same" means functionality is 1-to-1 with 0.11.0, or better. The Python import surface is not frozen; the CLI, the hooks' output and exit codes, the MCP tools, the files written to a vault and the user-visible messages are. |
| D2 | Legacy goes: the 0.6.x `[scopes]` and `scope_config_dir` readers and `access migrate`; the 0.7.3 lock compatibility test; upgrade steps for versions before 0.10; and anything that exists only to serve those. |
| D3 | New dependencies are allowed where they remove code and keep behaviour. |
| D4 | The metric is code lines after `ruff format` at 120 columns, with tokens beside it. Tokens decide a tie: a change that lowers lines and raises tokens is not a win. |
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

## Amendments

(empty at sign-off)
