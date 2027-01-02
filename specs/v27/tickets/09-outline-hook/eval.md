# 09 outline-hook: eval

## Checks

1. **Claude-runs.** A table of calls (each condition of 2, 4 and 5 failing once): outline, or passed through.
2. **Claude-runs, real sessions.** `claude -p` is asked for one fact of a long spec: it gets the outline, reads a part, and answers right. Asked to add a line to that spec, it reads a part, edits, and the rest of the file is byte for byte as it was. Asked to rewrite it, it reads the whole first.
3. **Claude-runs.** A work account's Read of a note it may read by tool and of one it may not: the same answer as without the hook, and nothing in the hook's output. In the sweep of `tests/test_canary_v6.py`.
4. **Claude-runs.** Every edge case of `prd.md`.
5. **Claude-runs, measured.** A Read of a `*.py` starts no program of Erudition's, and one of a note outside the session's folder does (both watched in a real session). One of a `*.md` costs at most 150 ms more on the Mac.
6. **Claude-runs, before anything is built.** Five broad questions over this repo's specs, three fresh agents each with the hook and without: the facts that are named, the characters read over all turns, the turns. Worth keeping when the facts are as many and the characters at least 15% fewer; else the ticket is struck, and the plan says so.
7. **Claude-runs.** An account set up by 0.30.0: doctor warns and fails nothing, `bootstrap` adds the hook once, twice run changes nothing.
8. **User-checks.** The personal account's lines are added, and a session in the vault shows the outline.

## Done when

1 to 7 are in `evidence/outline-hook.md` with their output. 8 comes with the release.
