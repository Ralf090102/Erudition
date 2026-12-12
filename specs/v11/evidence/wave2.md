# Wave 2: merged evidence (2026-12-12)

Nine tickets (03–11), each built in its own worktree from `dd7c6ea` and judged by a fresh critic (Opus 5.5). Builders' full reports: `reports/<ticket>.md`. Merged into `refactor/v11-shrink` in the order 11, 09, 04, 05, 10, 07, 08, 06, 03 with no conflicts (`53d5a36`).

## Gates on the merged tree (`27e6e74`, then `3b6e359`)

```
env -u CLAUDE_CONFIG_DIR uv run pytest -q   → 1889 passed, 8 skipped, 1 deselected in 199.75s
uv run ruff check erudition tests scripts specs/v11 → All checks passed!
uv run mypy erudition                        → Success: no issues found in 41 source files
env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check → oracle: identical
uv run python specs/v11/measure.py
  erudition   41 files  13730 raw   9889 code   87130 tokens   2145 docstr
  tests       72 files  21914 raw  17241 code  141740 tokens    506 docstr
```

End-to-end test added by the coordinator (`tests/test_digest_hooks.py::test_stop_holds_the_commit_when_git_status_really_fails`, a corrupt index): passes on the merged tree; with `git_utils.py` from `dd7c6ea` it fails (`'⚠️ git add failed: fatal: .git/index: index file smaller than expected'`).

## Per ticket

| # | Builder | Critic | code lines before → after | tokens before → after | tests +/~/− |
|---|---|---|---|---|---|
| 03 hooks | Fable 5.2, finished by Opus 5.5 | PASS (Opus) | 1367 → 1212 | 11107 → 10253 | +32 / ~13 / 0 |
| 04 access-core | Fable 5.2 | PASS (Opus) | 1203 → 1031 | 10235 → 9384 | +2 / ~3 / −14 (A16) |
| 05 access-cli | Fable 5.2, finished by Opus 5.5 | PASS (Opus) | 1481 → 1194 | 13023 → 11351 | +1 / ~1 / 0 |
| 06 server | Fable 5.2, finished by Opus 5.5 | PASS (Opus) | 1052 → 801 | 7509 → 6379 | 0 / ~1 / 0 |
| 07 setup | Fable 5.2, finished by Opus 5.5 | PASS (Opus) | 1862 → 1628 | 16036 → 14697 | +2 / ~2 / 0 |
| 08 upgrade | Fable 5.2 | PASS (Opus) | 730 → 596 | 5700 → 4676 | 0 / ~2 / 0 |
| 09 notes | Fable 5.2, finished by Opus 5.5 | PASS (Opus) | 1551 → 1266 | 13959 → 12500 | +2 / ~1 / 0 |
| 10 digest | Fable 5.2, verified by Opus 5.5 | PASS (Opus) | 1745 → 1554 | 14010 → 12801 | +1 / ~1 / 0 |
| 11 writes | Fable 5.2 | PASS (Opus) | 708 → 607 | 5525 → 5089 | +8 / 0 / 0 |

Board lines: `orchestrated · fable→opus · 1 critic round · pass · 0 merge conflicts` for every ticket.

Every critic broke three or more behaviours per ticket and every fallback fix (each reverted alone): every fix bit. Several critics also compared old and new code directly: lock text and canonical bytes on 54 manifests (04), `current_account` over 336 combinations (04, all 60 differences are fix 4), `redact`/`scan` on 40,026 inputs (10), `insert_log_line`/`insert_pending` on 30,000 documents and the Log writers on 1,500 cases (11), lint findings, renders and every interface/automation error (09), TOML table editing on 100 cases (05).

## Coordinator follow-ups after the critics (`3b6e359`, test-first)

- `doctor.check_listed`: a non-string `[checks.commands]` hint (`git = 1`) raised TypeError after 07; it shows as written again (`f"{fix}{hints[name]}"`). Test `test_a_hint_that_is_not_a_string_is_shown_as_written`, failed then passed.
- `git_utils.conflicted_files`: a `git grep` killed by a signal (negative exit) read as "no markers" after 11; it is now a failed search. Test `test_a_git_grep_killed_by_a_signal_is_a_failed_search`, failed then passed.

## Behaviour changes no ticket named, ruled by the coordinator (see plan A23–A26)

1. 04: fix 4 also reaches the hooks' "no vault found" path (a hook that can't find a vault treats the lock as `unreadable`): same rule, fails closed. Accepted (A23).
2. 09: a broken access table raises to `load_interface`'s caller (unreachable through `load_manifest`); an unreadable, not missing, threads file fails the CURRENT render, which SessionStart already reports. Accepted as mask fixes (A24).
3. 10: a failing `git log` skips the repo with `git log failed` in the digest report's skipped list. Accepted as a mask fix (A25).
4. 11: a folder that is not a repo now gets `⚠️ git sync skipped: git grep failed: …` instead of `⚠️ git add failed: …` / `⚠️ git fetch failed: …`; both hooks check `is_git_repo` first, so only a vault whose repo breaks mid-turn sees it. Accepted as a consequence of fix 8 (A26).

## Coverage gaps the critics found (each existed at `dd7c6ea` too) → ticket 13

- 03: A7's empty-string command allowing silently for a work account; `worktree.in_projects_root` excluding the root itself; the fix-4 hook path with no vault.
- 04: work folders checked before personal folders in `current_account`.
- 05: `zone add` without `--repos`/`--remotes` writes no empty lists; `_first_approval`'s `approved_at` and "no lock found" branches.
- 06: `configured_vault_path` precedence (env before the user config file); `account_refusal`'s `--vault` with no value.
- 07: a personal `link_skills` stopping at the first failure; `_placeholders` scanning a top-level dict's keys; bootstrap's own vault fix text.
- 08: the `Vault:` line hidden when the vault check fails.
- 09: an automation int field refusing a bool.
- 10: the `aws-key` rule's `ASIA` prefix; deny terms matched longest first; approved ids not reported after a failed write; the day file's trailing newline, state `indent=1`, the 60-day prune, the merge protecting `approved`.
- 11: `insert_pending`'s blank line before the next heading; a new note from a CRLF template keeps CRLF.
- 02 (earlier): the `[accounts]` claude_md fix text (closed by 07); the mirror refusal from the live table alone.

## Ticket-12 inputs

Section 8 of each report in `reports/`. The main ones: duplicate helpers (`normalise` in access and scope; `inside`/`same_folder` rules; `_first_line`; `ALLOW`/`BLOCK` in gate and guard; `denyrules.git_output` belongs in `git_utils`; one atomic writer; one vault walk), unpassed parameters on names frozen in wave 2 (`sync_at_stop(now=)`, `hot_spots(days=, limit=)`, `read_log_lines(today=)`, `refusal_summary(now=)`, `deny_rules(windows=)`, `write_installed(home=)`), `ScopeSpec`/`Scope` collapse (A21), stale docstrings naming removed functions, and hooks' module-level imports (import time 2.8 → ~20 ms; inside the 50 ms budget, git-guard pays it on every Bash call).
