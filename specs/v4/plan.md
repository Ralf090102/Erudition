---
version: v4
status: done
build: sequential
---

# v4: deterministic checks from the bug history

**Goal:** agent-written Erudition code is held by deterministic checks derived from its own bug history, so a regression in any known bug class (swallowed exceptions, subprocess hangs, git lock and ordering races, concurrent writers losing data) fails a check before it ships.

Source: the 2026-12-06 council on poteto's "All code is slop except mine" (vault `03-Resources/Agent-Code-Quality.md`), grilled the same day (Q1–Q14, every recommendation accepted by the user, plus item h). Ruff and mypy went in beforehand as v3 polish (v3 `plan.md` Post-release, 2026-12-06).

**Freeze lifted for this version (user, 2026-12-06):** v4 is built now and ships as **0.5.3**. The Eru v2.1 4-week test window restarts on the day 0.5.3 is pinned in Eru, and the no-new-version freeze resumes then (decision in the vault's `Eru.md`). The build doesn't touch the running system: Eru uses the installed, pinned 0.5.2 until 0.5.3 is released and pinned.

**Next step (a fresh session):** run `/ticket` here for the **sign-off** (step 6): pick the build mode (orchestrated recommended: waves 1 and 3 each hold two tickets with real work), then set `build:` and `status: building`. Branch per ticket (`v4/<ticket-slug>`), PRs into `main`, merges wait for the user. 07 (mutation workflow on `main`) and the 0.5.3 PyPI publish need the user's go.

## In scope (by wave)

| Wave | Ticket | Why |
|---|---|---|
| 1 | 01 race-spike | settles in-process vs real-process testing before 03/04 are built |
| 1 | 05 code-rules | AST rules (timeouts, return codes, one git module, explicit encoding); disjoint files from 01 |
| 2 | 02 single-lock | every Erudition note writer takes one per-vault lock (item h) |
| 3 | 03 model-test | Hypothesis state machine over all writers |
| 3 | 04 stress-test | real processes and real git, every CI run |
| 4 | 08 dailynote-atomic | only if 01/03/04 show a failure the lock doesn't fix |
| 5 | 06 comment-pass | prefix rule for comments, one pass over every module (touches all files, so it runs alone) |
| 6 | 09 acceptance-bugs | the four historical bugs (five reintroductions), each must fail a check |
| 7 | 07 mutation-score | one-off measurement over the final suite, no gate |
| 8 | 10 smoke-driver | CLI + MCP-over-stdio smoke, then the real-setup smoke run |

## Non-goals

- obsidian-git and the user's own Obsidian edits under our lock (they can't take it; 04 covers the obsidian-git commit race).
- TLA+ and Lean. TLA+ only if a race we have seen escapes both 03 and 04.
- Strict typing (pyright strict, `--check-untyped-defs`); a custom lint tool or ruff plugin.
- Behavior changes beyond 02's lock and a triggered 08.
- A PyPI release, unless code behavior changes (then a 0.5.x patch).
- Kestrel's SM-2 property tests and feature-map driver (Kestrel `specs/backlog.md`).

## Decisions (user, 2026-12-06)

- Acceptance test for the version is 09: each historical bug reintroduced fails a check. CI runs every new check on Windows, macOS and Linux.
- Custom rules are AST tests in pytest (`tests/test_code_rules.py`), not a lint plugin.
- Comments in `erudition/` must start `# platform:`, `# type: ignore` or `# noqa`; MCP tool docstrings are interface, not comments, and don't change.
- One lock for Erudition's own writers; obsidian-git is a non-goal.
- The stress test runs on every CI run (8 processes × 20 writes, 60 s cap); after two flakes it moves to a `-m stress` marker by amendment.
- Mutation testing: a one-off `workflow_dispatch` Linux job over `logline`, `pending`, `git_utils`, `memory_sync`; the score is recorded, never gated.
- Smoke tests live behind a `smoke` marker and are reused as the last ticket of every later version.
- 08 (`DailyNote` + atomic writes) is built only if 03 or 04 fails on an in-place rewrite.

## Amendments

- 2026-12-06 (user): freeze lifted for v4: build now, ship 0.5.3 (02 changes behavior, decision Q5), restart the v2.1 test window on the pin date. Beat: building now and holding the release until 2027-01-02.
- 2026-12-06 (smoke run): the dev tools move from the `dev` extra to a `dev` dependency group (PEP 735), because a fresh checkout's `uv run pytest` failed on the missing `hypothesis` (an extra isn't installed by default; uv installs the `dev` group by default). CI and the README switch to `pip install -e . --group dev` after a pip upgrade (pip 25.1+). Beat: keeping the extra and documenting `--extra dev`, which leaves the failing default in place.

- 2026-12-06 (spec critic, before sign-off): 18 gaps fixed. 04 gains a competing git process, a kill-mid-write worker and a temp vault with interface and git sync (the bootstrap fixture vault has neither); 02 defines `file_lock`/`vault_lock`, the lock scope (git and the index update run after release) and the exact timeout text; 03 runs Stop sync alone and gains a reader-during-write invariant, which is now 08's trigger with 04's kill test; 05 covers `bootstrap.py:66` and `:506`; 07 merges its workflow to `main` first, skips stress and smoke, and runs after 09; 09 reintroduces the summariser's two halves separately; 10 states how the pending line is seeded, what lint checks and how smoke is excluded; R5 allows `# type: ignore` only.


- 2026-12-06 (user, sign-off): status `building`, build mode `sequential` (the user asked for a one-shot build in one session; orchestrated would have spent two builder + critic rounds per wave on waves of at most two tickets).
- 2026-12-06 (01 race spike, `specs/v4/spike.md`): 03 runs threads in one process with the interleaving forced by a monkeypatched pause inside each read-modify-write (natural interleaving lost a line in only 10–25% of runs, in both modes). 04 stays on real processes and real git. The spike found that the Stop race is three races: obsidian-git committing Stop's staged changes first (`git commit` "nothing to commit", 20/20 runs), a `HEAD` ref-lock race (`cannot lock ref 'HEAD'`, not retried), and `index.lock` held past the 3 retries (1/20). The first two make 04's no-warning assertion fail on today's `sync_at_stop`; fixing them changes `git_utils` behavior, outside the non-goals, so it waits for the user's decision.
- 2026-12-06 (03 model test): the reader-during-write invariant fails after 02, so 08 is triggered. A `read_note` running during a batch saw an empty Daily note (`a reader saw an incomplete Daily note during ['resolve_pending', 'str_replace_in_note']: ''`): writers truncate and rewrite the file in place, and the lock doesn't cover readers. Every other invariant holds with 02's lock (50 examples × 10 steps, 49 s). Hypothesis also reports the failure as flaky because shrinking can't replay the timing; the failure is still a failure. 03's steps per example are capped at 10 (Hypothesis's default of 50 took 218 s).
- 2026-12-06 (08 built, triggered by 03): `erudition/dailynote.py` owns the atomic write (temp file beside the note, fsync, `os.replace`) and newline-preserving read; `logline`, `pending` and every MCP note writer (`_write_vault_file`, the memory index) write through it. A second finding: on Windows, opening a note while `os.replace` swaps it raises `PermissionError`, so `write_atomic` retries the rename and `read_note` reads through `dailynote.read_text`, which retries for up to 5 s. The section rules (`## Log`, `## Log (pending)`) stay in `logline`/`pending`: moving them is a refactor no check needs, so it goes to the backlog. The Obsidian User-check (atomic replace with the note open) is open for the user.
- 2026-12-06 (user: "fix it"): 04 also fixes the Stop race the spike found, a `git_utils` behavior change shipped in 0.5.3 (beat: leaving `sync_at_stop` as is and letting 04 tolerate the warnings). `sync_at_stop` counts a commit that finds nothing staged (another git process committed Stop's changes first) as done, retries `cannot lock ref` like `index.lock`, and retries for up to 5 s instead of 3 × 0.5 s. 04 may touch `erudition/git_utils.py` and `tests/test_git_sync.py` for this, and keeps its no-warning assertion.
- 2026-12-06 (04 built): the stress test found two more races, both fixed here. (1) 08's temp file sat beside the note, so Stop's `git add -A` listed it and failed when the rename removed it (`open(".2026-12-05.md.erudition-….tmp"): No such file`); temp files now live in the vault's `.erudition/`, which git ignores. (2) obsidian-git can commit Stop's staged changes and stage new ones between Stop's commit and its staged-check, so Stop retries the commit up to 3 times, each either committing what is staged or finding the index clean. A writer killed while holding the lock blocks every other Erudition writer until the lock turns stale (30 s; each blocked call returns the "locked" text after 10 s), which is what the test's kill exercises: ~38 s per run on Windows, 1 flake in 4 full-suite runs (message not captured), 0 in 11 runs alone. Taking over a lock whose pid is dead at once is a backlog item.
- 2026-12-06 (09): the timeout half of the summariser hang passed R1 on the first run (any one bounded wait satisfied it, and `_run` keeps one in its timeout handler). R1 now requires every `.wait()`/`.communicate()` in a Popen function to pass `timeout=`; all five reintroductions fail a check (`specs/v4/acceptance.md`).
- 2026-12-06 (07 mutation score, local run of the workflow's exact steps in WSL Ubuntu 24.04, mutmut 3.10.0, 589 s; the `gh workflow run` needs `mutation.yml` on `main`, which waits for the user's merge): 1478 of 1856 mutants killed (79.6%), 375 survived, 3 timed out.

  | module | killed | survived | timeout | score |
  |---|---|---|---|---|
  | git_utils | 392 | 117 | 0 | 77.0% |
  | logline | 454 | 95 | 2 | 82.4% |
  | memory_sync | 59 | 4 | 0 | 93.7% |
  | pending | 573 | 159 | 1 | 78.2% |

  Survivor triage (every survivor read as a diff, grouped by function): the large majority change only message text (`XX…XX`, upper/lower case, a `None` message where callers check the status, not the text), pass `encoding`/`errors`/`text` variants that are the default on Linux, drop a `timeout=` (R1/R2 in `test_code_rules.py` pin those; that test is left out of the mutation run), or drop `--quiet`; these are equivalent for behavior or covered by a check outside the run. `_git_retrying_lock`'s `returncode != 1` is equivalent (git exits 128 on a held lock). The behaviors no test pins became one backlog entry with eight lines (`specs/backlog.md`, "Mutation-survivor tests from v4/07"); none is a v4 write-path bug, so no test is added in this version.
- 2026-12-06 (bug sweep, `/code-review high` over `main...v4/smoke-driver`): 10 findings, 5 important. Fixed, each with a test that fails before the fix (`tests/test_bug_sweep_v4.py`): the search index could pair a write's text with a later write's mtime (the index update now reads the note after the lock, mtime first); `dailynote.read` had no PermissionError retry while a rename was in flight; a failed write partway through `resolve_pending` lost the state marks of files already written (now per file, and the failed file is reported); `write_atomic` replaced a symlinked note with a plain file and failed across volumes (now resolves the target and puts the temp file beside a note on another volume); any PermissionError was reported as the writer lock; a stalled `mklink` raised an uncaught TimeoutExpired; the smoke test's date crossing midnight. Left open (backlog): the lock is never refreshed while held, the Stop commit retry on non-lock failures, and the MCP write tools' CRLF on Windows (pre-existing).
- 2026-12-06 (after the merge): `main`'s CI failed the stress test once on macOS 3.11 (HEAD ahead of the remote after the final Stop). Cause: `sync_at_stop` returned early on a clean tree, so commits obsidian-git made (or a Stop whose push failed offline) were never pushed by a later Stop. Stop now pushes when HEAD is ahead of its upstream, even with nothing to commit; `tests/test_git_sync.py` gains the failing case. The official mutation run (run 47630526510) matched the WSL run within noise: git_utils 392/117, logline 452/97/2, memory_sync 59/4, pending 588/149/1.
- 2026-12-06 (close): 0.5.3 published to PyPI and pinned in the vault's machine manifest; `erudition doctor` clean apart from the pin it then fixed. The Mac smoke run passed (user; its fresh-checkout failure became the `dev` dependency group, #15). Still open: 08's Obsidian User-check (atomic replace with the note open).

## Post-release

- 2026-12-06 (user: "finish the open v4 items"): polish on the shipped 0.5.3, each with a test that failed first. The writer lock is refreshed while held (every third of the stale age), so a slow holder is never taken over. Stop retries a failed commit only when another git process got in first ("nothing to commit" or a lock); a hook's rejection is reported after one run. The MCP write tools and the memory index keep a note's LF or CRLF line endings. The mutation-survivor gaps got tests (the `erudition pending` CLI, the pulled-commit count, both stale-takeover branches, Log line endings in bytes, links into `.obsidian`/`.erudition`, the untracked-Daily and committed-line cases of the unsafe-line scan, the pending section's removal). Mutation score in WSL, same steps as the workflow: 1567 of 1897 killed (82.6%, was 79.6%), 326 survived, 4 timed out (git_utils 427/113/0, logline 466/87/3, memory_sync 59/4/0, pending 615/122/1). 685 pass; ruff and mypy (Windows and Linux) clean.
- 2026-12-06 (user): 08's Obsidian User-check is waived. Why: a human editing a note at the same moment an agent writes it almost never happens; the case that matters, two agents writing at once, is covered by 02's lock and 03/04's tests. Beat: running the check by hand.
- 2026-12-07 (user: backlog polish): the writer lock holds `<pid> <host>`, and a waiter takes it over at once (through #21's `log.lock.takeover` guard, which now re-checks "stale or holder dead" inside) when that host is this machine and the pid is no longer running (Windows: `OpenProcess` + `GetExitCodeProcess`, since `os.kill(pid, 0)` terminates the process there). A lock from another host, a 0.5.3 lock with no host, or one whose holder isn't written yet still waits for the 30 s stale age; a reused pid counts as alive. Reading the holder exposed a Windows race: a waiter with the lock open to read it made the holder's delete fail silently, leaving the lock behind (`test_concurrent_appends_lose_no_line` timed out 8/8 runs); release now retries the delete for up to 2 s, and the heartbeat skips a touch refused that way instead of stopping. The stress test drops from ~38 s to 7.5 s. New tests in `tests/test_single_lock.py` failed first.
- 2026-12-07 (user: "fix append_to_note"): `append_to_note` joins list items appended to a note that ends in a list item with a single newline instead of a blank line, which split the list (`Eru-Decisions.md`, twice on 2026-12-07). Prose onto anything, a list onto prose, and a note that already ends in a blank line keep today's behavior. Tests in `tests/test_server.py` failed first (6 of 10 cases).
- 2026-12-07 (user: backlog polish): the Daily section rules move into `erudition/dailynote.py` (`find_heading`, `section`, `insert_log_line`, `insert_pending`, `drop_empty_pending`, `PENDING`), so `logline`, `pending` and the Stop hook's `_has_log_lines` share one copy instead of two heading regexes and a private import across modules. A pure move: the same 685 tests pass, the concurrency tests now pause in `dailynote.insert_log_line`, and the mutation run gains `dailynote.py`.
- 2026-12-07 (user: fix the failing check on PR #21): the stale-lock takeover could move a **fresh** lock. A waiter that judged the old lock stale moved whatever sat at the path aside; when another takeover had already cleared it and a writer had made a new lock, that live lock was moved, and a third writer could take the empty path, leaving two holders. Putting it back with `os.rename` also overwrote a newer lock on POSIX. `test_stress` lost one Log line on macOS CI (3.11), and the old code lost one locally in 1 of 8 runs. Takeovers now run one at a time under `log.lock.takeover`, which re-checks the age inside and only ever deletes a lock that is still stale; a guard older than 5 s belongs to a dead takeover and is cleared. Three tests failed first (a fresh lock is never moved or removed; a takeover in progress is left alone; a dead takeover's guard is cleared). Stress test 14/14 on the fix; 687 pass; ruff and mypy clean.
- 2026-12-07 (user): two open decisions from the 2026-12-05 architecture review. (1) `session_start_note` keeps its `Memory/CURRENT.md` default; beat: aligning it with the render target `CURRENT.md`, a breaking change for vaults relying on the old default. (2) Lines hand-added to `## Log (pending)` without a `^id` are linted, not supported: new rule L14 (warn) flags every line there that `list_pending` can't see, through the same `pending.pending_id` that `list_pending` uses; beat: supporting them, which would mean minting ids for hand-written lines. Test in `tests/test_lint.py` failed first; the live vault has no L14 finding.
