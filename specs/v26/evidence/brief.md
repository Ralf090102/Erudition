# 01 brief: evidence

Run on 2027-01-02 on the Mac (macOS 27.3, arm64, 10 cores), from the work account's worktree.
Pytest always as `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n 3 …`.

## Red before the change

The tests of this ticket against `erudition/brief.py` as it was on `938bb9f4`:

```
tests/test_hooks_scope.py tests/test_doctor_brief.py
  … FAILED …::test_both_sections_moved_are_read_from_their_notes
  … FAILED …::test_what_a_brief_tells_of_moved_and_of_own_lines[both moved]
  36 failed, 148 passed in 5.07s
tests/test_canary_v6.py -k a_brief
  3 failed in 1.99s
```

Negative cases pass there, since nothing was followed at all. Each was made red by a broken variant of the new module:

| broken | red |
|---|---|
| the question to `AccountView` taken out (`may` answers yes) | 11: the six hidden-note cases, the hidden note of the same name, both `a_brief_takes_moved_lines` of the canary and both `no_account_reaches_what_it_is_not_granted` |
| `Spilled to` looked for anywhere on a line | `counts_as_moved[in a bullet]`, `[not at the start]` |
| the line read as written, and anywhere | those two and `[in inline code]` |
| fenced lines of the section read | `counts_as_moved[in a fence]` |
| a note with no bullet named too | the three `moved_note_with_nothing_in_it` |

## 1. Both moved, one moved, none moved, moved with bullets left

`-k "of_moved_and_of_own_lines or both_sections_moved"`: `5 passed in 0.55s`. The gotchas and decisions of the brief
are compared with text written out in the test.

## 2. Thirty gotchas

`-k gotchas_are_capped` (once in the note, once moved): `2 passed in 0.52s`. The shown ones are 29 downwards, and
the last line's number is 30 minus them. The test held the oldest first before and was changed on purpose, as were the
order in `test_brief_has_gotchas_after_where`, the end of `test_oversize_brief_is_capped_and_keeps_the_header` (the
decisions now newest first) and `gotcha 0` → `gotcha 39` in `test_worst_case_brief_fits_and_keeps_doctor_line_and_gotchas`.

## 3. A note of another zone

`tests/test_hooks_scope.py tests/test_canary_v6.py -k "not_told_of or hidden_note or a_brief or no_account_reaches"`:
`18 passed in 10.69s`. The brief with such a link is byte for byte the brief without the `Spilled to` line. In the
sweep, each project note links a moved note in `05-Self`, in tundra's and in acme's zone, each with a word of its
owner. Red with the question to `AccountView` taken out: the table above.

## 4. Edge cases

`tests/test_hooks_scope.py tests/test_doctor_brief.py -k "moved or newest_three or two_notes or told_twice or …"`:
`50 passed in 1.10s`.

| edge case of `prd.md` | test |
|---|---|
| two notes of one name in two folders | `test_of_two_notes_of_one_name_the_link_says_which` |
| a link to the project's own note | `test_no_bullet_is_told_twice` |
| a note of another account's folder, of an archive | `test_a_moved_note_that_isnt_the_accounts_to_read_is_not_told_of` |
| a moved section whose note is empty | `test_a_moved_note_with_nothing_in_it_is_not_named` |
| 400 gotchas of 2,000 characters | `test_400_long_gotchas_in_a_note_of_their_own` |
| a gotcha whose next lines are indented | `test_of_a_gotcha_of_several_lines_the_first_is_told` |
| bullets before and after the `Spilled to` line | `test_what_counts_as_moved[lines before and after]` |
| CRLF | `test_notes_with_windows_line_ends_and_a_mark_are_read` |
| a day that doesn't exist | `test_the_newest_three_decisions_are_by_their_day` |

All files touched, with the canary, the code rules and the hook loads: `453 passed in 200.79s`.

## 5. The time of a start

`scripts/hook_speed.py` has no way yet to compare two setups, so a script outside the repo did it: made-up vaults
of 1,500 other notes in a temp home, each start a process of its own (`python -P -m erudition hook session-start`),
one warm-up each, then 40 rounds in turns. `elsewhere` is not asked for: its moved note lies in another folder, so the
link walks the vault.

```
Darwin 27.3.0 (arm64, 10 cores), Python 3.15.2, load 4.5
40 rounds in turns, 1500 other notes in each vault
  none       median  117.3 ms,  +0.0 ms over none (median of the rounds' differences  +0.0 ms), 0 lines under Gotchas
  beside     median  122.8 ms,  +5.5 ms over none (median of the rounds' differences  +5.5 ms), 5 lines under Gotchas
  elsewhere  median  125.0 ms,  +7.7 ms over none (median of the rounds' differences  +7.5 ms), 5 lines under Gotchas
```

Within the 10 ms. `ps` showed nothing left afterwards.

## 6. On the real vault

**Not run as the bare command, on purpose.** `hook session-start` also merges the vault, rewrites the account's deny
rules and its `CLAUDE.md` and opens the page, which from unreleased code is not reading only. A script ran the
worktree's hook through `hooks.run_hook_cli` with those steps switched off (`arrived`, `refresh_deny_rules`,
`_learn_t3_project`, `_refresh_claude_md`, `page_line`, `hook_inputs.at_start`), under a Python audit hook that
refuses every write and every program but a git that only asks and `scutil --get LocalHostName`. Nothing was refused
in the run below. The brief itself is built by the code a real start runs. `before` is `brief.py` of `938bb9f4` in the
same run.

| folder | | lines of gotchas | "more" in the last line | lines of decisions | bytes |
|---|---|---|---|---|---|
| this repo (both sections moved) | before | 0 | – | 0 | 1,099 |
| | worktree | 4 and the last line | 58 | 3 | 2,360 |
| one other project (one section moved) | before | 0 | – | 3 | 2,362 |
| | worktree | 4 and the last line | 24 | 3 | 3,233 |

Both: exit 0, nothing on stderr.
