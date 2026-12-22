# 05 read-or-not: eval

## Checks

1. **Claude-runs.** `tests/test_inputsread.py` over eight fixture sessions with known prompts and reads: the whole answer written out by hand: matched and read counts for `always:`, a `when` with two words, `vN` over v18 and v19, a file read with `cat`, with the Read tool and through a worktree that is gone, a session of another repo, one that went to another repo with `cd` and read its `README.md` (not counted), one whose worktree is gone and that stood in two of its folders, one without a prompt, one older than 30 days. Broken variants that fail it: a search not counted, `vN` matched literally, the gone worktree dropped.
2. **Claude-runs.** Undeclared: read in 2 sessions → absent, in 3 → there; `CLAUDE.md`, the project's note, a `.py` file and a Daily note read in 5 → absent; nine → 8 and `more: 1`.
3. **Claude-runs.** As `acme`: only its own sessions count, also in `sessions`; a note it may not read, declared or read often, is nowhere in the answer, nor in a number; with `repo:` set to a repo of a zone it can't read, the answer is the same whether that folder is there, holds the file, or not. The canary sweep covers `/api/inputs` and fails when the view's filter is taken out.
4. **Claude-runs.** Work: a second question reads no transcript (counted); a grown one is read again alone; a transcript that is garbage is skipped; the server stops while it reads, within 2 s.
5. **Claude-runs.** Page checks (`scripts/ui_checks/project.py`): the rows, "never read" only once `ready`, the states, "Reading sessions", the repo that isn't here, the peek from a note, asked once while the home poll runs twice, 400 and 1280 px, night and day, red and contrast checks. Screenshots looked at.
6. **Claude-runs, on this repo's real sessions as this account (numbers only):** the plan's and the board's shares against the spike's table (63% and 35% of 60 planning sessions, over other days and another word match): within 20 points, or the difference explained; the first answer complete in under 60 s, a later one under 1 s.

## Done when

1 to 6 pass, 1 to 3 shown failing first.
