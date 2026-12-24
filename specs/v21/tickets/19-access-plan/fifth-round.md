# 19 access-plan: what the fifth round closes

Written 2026-12-24 from the fourth review and the second run on Windows, both on `68c2ba5`. What held there: the rules matched the lock when a second approval landed at any step of the first (11 functions, before and after); no deny rule was lost while the manifest was held, gone or empty; no work account's push, commit or merge got through; a writer killed at 27 steps left no lock behind and none cut short.

The user answered on 2026-12-24: one bar for all reviews (`plan.md`, amendments), so this round is the last that goes through rarer forms, and point 12 below.

## To close

1. **Rules lost without a word on Python 3.14 and later.** A projects folder that can be listed and not entered: `is_dir()` answers "no" for its entries there, and all repo rules go. So do those of a repo that links into a shut folder, and of T3 Code's worktrees when their folder can only be listed or a checkout is shut. Ask the entries and `.git` as the root is asked, a loop of links counting as "not there" (`denyrules.py`).
2. **An older CLAUDE.md that stands without a word** when a second approval lands whole between the first one's render and its write: compare after a write too, and take the "re-rendered" line from the file's text before and after (`access_plan.py`).
3. **A config folder that shuts while the rules are made:** its CLAUDE.md is named as well. Stay silent only when the reason is the same text.
4. **A hook that writes older rules over a revoke** (it was paused between its read of the lock and its write): `denyrules.refresh` looks at the lock again afterwards and repeats, as `_bring_rules_in_line` does.
5. **A taken-away repo stays readable to Claude Code's own tools** while the settings are held, and for up to 5 s when the lock or the manifest is held right after the lock was written: write the new denials before the lock, and what is allowed again after it. Untried; whatever isn't written is named, as now.
6. **Only the written spelling of a folder is denied** (older than this ticket): where a repo, the projects folder or a config folder is reached by a link or a junction, or by a short name of Windows', the place it leads to gets a rule too. Raise `RULES_VERSION`.
7. **A held CLAUDE.md or template:** waiting for it is counted for the file itself and not for the lock beside it (`when_free(step, folder)`), and a template that is held is waited for and not called missing.
8. **A held file's 5 s start again at each failed try:** set the time only after a full wait. The tests' clock hides it, because it stands still between two sleeps.
9. **Temporary files that a killed run left** (`.write-*.erudition.tmp`) are removed once they are older than an hour.
10. **A file named twice** under two entries that differ only in case: key by `same_path_key`.
11. **`zone grant` with the manifest held right after its write** says "Permission denied" alone; it says that the grant is in the manifest and waits for the approval.

12. **A repo that only the manifest's list of automated projects calls personal counts as personal** (decided by the user on 2026-12-24): today it loses its two deny rules when its project note is missing at the moment another rule change is written. About four lines in `denyrules.py`. An outdated entry then closes its repo to a work account; the plan names such a repo's rules with the reason, so that a person sees where they come from.

## The tests' own faults on Windows

- `…lands_while_the_lock_is_held_is_not_passed_over` and `…rules_were_skipped_is_named_though_its_file_is_free_again` refuse one read, and Windows reads again after its wait: `HELD_SECONDS` to `-1.0` in both.
- Three tests of `test_guard_files.py` make links to files, which needs a special right: a real junction for the folder, a skip for the two file links.

## Not in this round

- A personal repo whose link leads nowhere during one hook loses its rule until the next hook; a config folder whose link leads nowhere is skipped without a word (backlog).
- A manifest that can be read and has lost its accounts and its project map (backlog).

## Then

A fresh reviewer for these fixes, a run on Windows (the tests of runs 1 and 2, the held files, a junction as projects folder), and the security review that the eval asks for.
