# 08 measure

One script gives the numbers of the plan's table on any machine, so that before and after are the same measurement. Then the numbers before, on both machines.

## Behaviour

1. **`scripts/hook_speed.py`**, with the standard library alone, on macOS, Linux and Windows. It prints numbers and no name of a note, a thread, a project, an account or a folder, so its output can be passed on. Three parts, each of which can be asked for alone:
   - `--real [--days 7] [--until <day>]`: from this account's transcripts, for each of Erudition's hooks that Claude Code writes a time for: how often, median, 95th percentile, sum. A record that stands in two files (a resumed session) counts once. Claude Code writes none for a `git-guard` or a `prompt` that said nothing, and the script says that they aren't in it.
   - `--run`: the installed `git-guard` on a harmless command, and `prompt` on a message that no hint matches, 25 times each, in turns with a bare start of the same Python. For each the median, and how many bare starts that is. It leaves nothing in the vault: a test compares a built one before and after.
   - `--server`: the processor time and the age of the running page server as the system knows them (`ps`, or PowerShell on Windows), and the questions, walks and documents since its start from `erudition ui --stats`. Both twice, 30 s apart, so that it says what goes on now and what went on since the start.
2. What it can't measure it says, with exit code 2: no transcript, no server, a hook that failed. It never fills in a number.
3. Beside its numbers it prints the version, the system, Python's version and the machine's load at the time.
4. **`scripts/tabs_replay.py`**: a page server on a built vault of 1,000 notes and 20 made-up threads whose transcripts grow, asked over HTTP as the page asks, each request with its proof (`/api/hello`) first: `--tabs 18 --seconds 30`, `--quiet 17` for how many of them ask as a quiet tab does (every 15 s, all at one moment, and `/api/ping` once a second). The clock starts once every tab has loaded. It says what share of a core the server took, the walks, the documents built and the documents sent. With `--version-of <checkout>` it runs another checkout's server, so that two can be compared side by side.
5. **The numbers before**, in `evidence/before.md`: `--real` for the last 7 days, `--run` three times and `--server` (once while a page is used, once while none was touched for 6 minutes), on the Mac and the PC, for both accounts, with the version in use; `tabs_replay.py` on both machines. The PC's targets follow from them and go into the plan's Amendments. `--real` is run again for the last week before 0.26.0 is installed (15).

## Non-goals

A history, a chart, a limit that fails, numbers in the page; measuring `session-start` or `stop` by running them (they pull, commit and push).

## Files

**May touch:** `scripts/hook_speed.py` (new), `scripts/tabs_replay.py` (new), `tests/test_hook_speed.py` (new), `CLAUDE.md` (one line), `specs/v23/`, `specs/board.md`.
**Must not touch:** `erudition/`, `.github/`, `scripts/page_speed.py`.

## Depends on

05 (`CLAUDE.md`'s lines on speed), 17 (the order of the plan). On the PC: the plan's "Needed" 6.
