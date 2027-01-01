# 03 moments

One tool that plays any operation that writes, interrupts it at every moment in four ways, and says what was lost, doubled or wrongly told. And a check that fails when something new writes and isn't played.

## Words

- **Operation:** one thing that a person, an agent or a hook does, such as "discard a draft".
- **Moment:** the instant just before one file event of it, and the one after the last, before its answer is out. File events are those that Python tells an audit hook: a file made, emptied or opened for writing, renamed, linked, removed or cut; a folder made or removed; a program started; a database opened.
- **Play:** one operation, interrupted once at one moment in one way, and what follows.

## Behaviour

1. **The tool** is `tests/moments.py`. Operations stand in `tests/operations/<area>.py`, one file for each of 04 to 09 (`notes`, `drafts`, `hooks`, `merges`, `setup`, `page`), so that two tickets never change the same one. `tests/test_moments.py` plays them all.
2. **An operation says:**
   - its name, and the world it starts in: a made-up vault, home, second account, and a remote where it needs one
   - how it runs, by the way a person's or an agent's call comes in (the MCP tool, the hook's command, the page's handler, the command line), never by an inner function
   - what follows an interruption: most often the same again; where nobody would do it again, what comes next by itself (the next Stop, the next digest)
   - what has to hold beyond the rules of 5
3. **The four interruptions:**
   - **killed:** the process ends at that moment (`os._exit`), so no `finally` runs. Programs it started go on, as in life. For a file that is written in place and not by way of a temp file, one play more leaves half of its bytes. Where the operation starts a git that writes, one play more for each ends git and the process together after a quarter, a half and three quarters of the time that this git took uninterrupted.
   - **moved:** the vault's folder is renamed, and the operation goes on. Not played where the system refuses the move (an open file on Windows).
   - **held:** from that moment to the end of the operation nobody can open, rename or remove the file that the event is about, if it is there. Waiting times are shortened in the play, and the answer's words aren't.
   - **full:** from that moment to the end no byte can be written anywhere (`OSError` 28), while files can still be made, renamed and removed.
4. **After the interruption** the vault is at its place again, the file free, the disk empty. Then comes what follows (2), then the next Stop.
5. **What has to hold in every play:**
   - **R1** right after the interruption every note is, as a whole, what it was before or what it is afterwards
   - **R2** no note changed that the operation has nothing to do with
   - **R3** what was answered is true: "written" and it is there, or "not written" or an error and it isn't, or the answer says that it isn't known
   - **R4** after what follows, all is as if nobody had interrupted: each thing once, in the notes, in Erudition's own files and in git
   - **R5** nothing is left behind: no temp file after an hour by the clock, no lock that stops the next one for more than 30 seconds, nothing committed that is none of the vault's
   - **R6** the vault isn't made again at its old place
   - **R7** no file that another account may read, and no answer to it, holds a made-up word that is only in the first one's notes
6. **What a red play says:** the operation, the way, the moment's number with its event and file, the rule, and the two lines that differ. And the command that plays just this one again: `pytest tests/test_moments.py --moment "discard a draft/killed/7"`.
7. **Known faults** stand in the area's file as `KNOWN`: operation, way, rule, event and the ticket or backlog line that has it, never a moment's number, since that moves with each change. A known one that no longer shows up makes the run red, as the walks' open paths do.
8. **Nothing that writes is forgotten.** Each play of an operation without an interruption notes which function of `erudition/` caused each event. `tests/test_code_rules.py` gets a rule R12: every function in the package that writes, found in its source (a file opened for writing, `write_text`, `replace`, `unlink`, `mkdir`, `shutil`, `sqlite3.connect`, a git that writes), is either seen in some operation or stands in the `NOT_PLAYED` of an area's file with its reason. At the end of this ticket those lists hold every one that 04 to 09 have to play, each in its own area's file. At the end of 09 only those stand there that can't be played or needn't be, each with why.
9. **What it costs** (D12, D20): on Linux and on the Mac one process loads Erudition once and makes a copy of itself for each play; on Windows each play is a process of its own. A world is copied from a folder that was built once. A pull request plays on Linux every moment in every way; on Windows the first, the last and the middle moment of each operation in each way. All moments on Windows: each day that `main` changed and for the pull request of a release. All moments on macOS: in `Daily Mac`.
10. **The first ones played here,** to show the tool on what is known: append a Log line, write a note, discard and approve a draft, a Stop with a remote. The fault of the discarded draft has to come out.

## The measurement, before 04 begins

Written down in `evidence/moments-cost.md`: what a play costs on GitHub's Linux, GitHub's Windows and this Mac; how many moments the five operations have; and from both, and from the number of operations in `writes.md`, what all of them will cost. **If the pull request's run on Linux would get more than one minute longer, the build stops here for the user's word** (D12), with the numbers and the two ways out: fewer moments for each pull request, or a longer one.

## Non-goals

Power loss (writes that the disk lost); an interruption of Obsidian, obsidian-git, T3 Code, uv or Tailscale; two interruptions in one play; a fifth way; the operations of 04 to 09.

## Edge cases

An operation without any file event; one whose events come in another order each time (by threads): it says so, and is played by the file's name and not by the number; a program that outlives the play; a play that hangs (ended after 20 seconds, which is red); a temp folder with blanks in its name; running under `pytest -n auto` and alone; Windows' refusal to rename an open folder.

## Files

**May touch:** `tests/moments.py` (new), `tests/operations/` (new), `tests/test_moments.py` (new), `tests/test_code_rules.py`, `tests/conftest.py`, `tests/test_release_workflow.py`, `tests/CLAUDE.md`, `.github/workflows/tests.yml`, `.github/workflows/moments.yml` (new), `.github/workflows/daily-mac.yml`, `.github/CLAUDE.md`, `scripts/what_to_test.py`, `tests/test_what_to_test.py`, `.test_durations`, `pyproject.toml`, `specs/v26/`.
**Must not touch:** `erudition/`, `README.md`, `specs/board.md`, `specs/backlog.md`.

## Depends on

Nothing. It goes to `main` by a pull request of its own, without a release.
