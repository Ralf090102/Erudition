# 03 moments

One tool that plays any operation that writes, interrupts it at every moment in four ways, and says what was lost, doubled or wrongly told. And a check that fails when something new writes and isn't played.

## Words

- **Operation:** one thing that a person, an agent or a hook does, such as "discard a draft".
- **Moment:** the instant just before one file event of it, and the one after the last, before its answer is out. File events are those that Python tells an audit hook: a file made, emptied or opened for writing, renamed, linked, removed or cut; a folder made or removed; a program started; a database opened.
- **Play:** one operation, interrupted once at one moment in one way, and what follows.

## Behaviour

1. **The tool** is `tests/moments.py`. Operations stand in `tests/operations/<area>.py`, one file for each of 04 to 09 (`notes`, `drafts`, `hooks`, `merges`, `setup`, `page`), so that two tickets never change the same one. `tests/test_moments.py` plays them all, and finds the areas by itself, so that a later version adds a file and changes nothing else.
2. **An operation says:**
   - its name, and the world it starts in: a made-up vault, home, second account, and a remote where it needs one
   - how it runs, by the way a person's or an agent's call comes in (the MCP tool, the hook's command, the page's handler, the command line), never by an inner function
   - what follows an interruption: most often the same again; where nobody would do it again, what comes next by itself (the next Stop, the next digest)
   - what has to hold beyond the rules of 5
   - which other folders "moved" also moves (08's config folder), and what is asked after each event (09's rights of files). Both are part of the tool from the start, so that no later ticket has to change `tests/moments.py`
3. **The four interruptions:**
   - **killed:** the process ends at that moment (`os._exit`), so no `finally` runs. Programs it started go on, as in life. For a file that is written in place and not by way of a temp file, one play more leaves half of its bytes. Where the operation starts a git that writes, one play more for each ends git and the process together after a quarter, a half and three quarters of the time that this git took uninterrupted.
   - **moved:** the vault's folder is renamed, and the operation goes on. Not played where the system refuses the move (an open file on Windows).
   - **held:** from that moment to the end of the operation nobody can open, rename or remove the file that the event is about, if it is there. Waiting times are shortened in the play, and the answer's words aren't. Each opening for reading is such a moment too, for Erudition's own files (below `.erudition/`, its config, lock and map, `MEMORY.md`, the interface), every note and file that the operation may change, and every file that it writes when nobody interrupts it. It is played twice: held to the end, and held only until the reader gave up, free again from the next event about another file on. An operation that refuses and leaves all as it was is right; one that goes on as if the file were empty is found by R3 or R4.
   - **full:** from that moment to the end no byte can be written into any file, while files can still be made, renamed and removed. On Linux and on the Mac the system does it: the largest size of a file is set to 0 for the process and all it starts, so git and SQLite fail as well (tried, [trial](../../evidence/trial.md)). On Windows, which has no such limit, a stand-in refuses Python's own writes, and git and SQLite aren't played.
   - **Moments that can't differ are played once:** "full" only before an event that is followed by a write, "held" only where the event's file is there. What was left out is counted and told.
4. **After the interruption** the vault is at its place again, the file free, the disk empty. Then comes what follows (2), then the next Stop.
5. **What has to hold in every play:**
   - **R1** right after the interruption every note is, as a whole, what it was before or what it is afterwards. Where git itself was ended while it wrote notes, this holds after the next sync
   - **R2** no note changed that the operation has nothing to do with
   - **R3** what was answered is true: "written" and it is there, or "not written" or an error and it isn't, or the answer says that it isn't known
   - **R4** after what follows, all is as if nobody had interrupted: each thing once, in the notes, in Erudition's own files and in git
   - **R5** nothing is left behind: no temp file after an hour by the clock, no lock that stops the next one for more than 30 seconds (git's own `index.lock`: eleven minutes, D22), none that the process keeps after its answer, nothing committed that is none of the vault's
   - **R6** the vault isn't made again at its old place
   - **R7** no file that another account may read, and no answer to it, holds a made-up word that is only in the first one's notes
6. **What a red play says:** the operation, the way, the moment's number with its event and file, the rule, and the two lines that differ. And the command that plays just this one again: `pytest tests/test_moments.py --moment "discard a draft/killed/7"`.
7. **Known faults** stand in the area's file as `KNOWN`: operation, way, rule, event, for a note or a state file the lines that differ, and the ticket or backlog line that has it, never a moment's number, since that moves with each change. A known one that no longer shows up makes the run red, as the walks' open paths do. That is judged only by a run that played every moment of the operation, so not by the part that a pull request plays on Windows. Each entry says on which systems it shows.
8. **Nothing that writes is forgotten.** Each play of an operation without an interruption notes which function of `erudition/` caused each event. `tests/test_code_rules.py` gets a rule R12: every function in the package that writes, found in its source (a file opened for writing, `write_text`, `replace`, `unlink`, `mkdir`, `shutil`, `sqlite3.connect`, a git that writes), is either seen in some operation or stands in the `NOT_PLAYED` of an area's file with its reason. What was seen is a list in the repo, `tests/operations/<area>.seen`, one line for each function with the operation that reached it and, where it isn't all three, the system. `pytest tests/test_moments.py --write-seen` writes it; each uninterrupted play fails when it saw another set than the list has. So R12 reads files alone, whatever worker or part of the run played what. At the end of this ticket those lists hold every one that 04 to 09 have to play, each in its own area's file. At the end of 09 only those stand there that can't be played or needn't be, each with why.
9. **What it costs** (D12, D20): on Linux and on the Mac one process loads Erudition once and makes a copy of itself for each play; on Windows each play is a process of its own. `server.py` fixes its vault as it is loaded, so each worker of the run has one path at which the world of every play lies, and one warm process for each kind of world. A world is copied from a folder that was built once. Python's own pages call `fork` unsafe on macOS: if the twenty runs of eval 6 show one crash there, the Mac gets a process for each play too, which only `Daily Mac` and the checks before a release pay for. A pull request plays on Linux every moment in every way, with one version of Python, in jobs of their own that start with the first ones; on Windows the first, the last and the middle moment of each operation in each way. Windows takes one job of a pull request at most: where its moments need more parts, one of them runs, in turn by the run's number, and the log says which. All moments on Windows: each day that `main` changed and for the pull request of a release. All moments on macOS: in `Daily Mac`.
10. **The hooks' cost side by side.** `scripts/hook_speed.py` measures two hooks today, both with nothing to say. It gets `--beside <program>`: a start, a message, a Stop with nothing to do, a Stop with one changed note and a remote, and `git-guard`, each 40 times in turns with another installed version, in a made-up vault as large as the owner's. Every budget of v26 is measured with it against 0.30.0.
11. **The first ones played here,** to show the tool on what is known: append a Log line, write a note, discard and approve a draft, a Stop with a remote. The fault of the discarded draft has to come out.

## The measurement, before 04 begins

Written down in `evidence/moments-cost.md`: what a play costs on GitHub's Linux, GitHub's Windows and this Mac; how many moments the five operations have, the Stop with a remote among them, which starts the most programs; how many operations, each with its variants (personal, an account, in a repo; the remote's four states), 04 to 09 will have by `writes.md`; and from these what all of them will cost. The plan's critic reckoned 4,000 plays and 1,000 to 2,000 seconds of one processor, which is two to four jobs of GitHub's Linux at two minutes each.

Each of 04 to 09 adds its own line there, and the coordinator looks at the sum before the next wave. **If the pull request's run on Linux would get more than one minute longer, the build stops here for the user's word** (D12), with the numbers and the two ways out: fewer moments for each pull request, or a longer one. If the user settled that at the sign-off, `plan.md` D12 says so, and the build goes on by it.

## Non-goals

Power loss (writes that the disk lost); an interruption of Obsidian, obsidian-git, T3 Code, uv or Tailscale; two interruptions in one play; a fifth way; the operations of 04 to 09.

## Edge cases

An operation without any file event; one whose events come in another order each time (by threads): it says so, and is played by the file's name and not by the number; a program that outlives the play; a play that hangs (ended after 20 seconds, which is red); a temp folder with blanks in its name; running under `pytest -n auto` and alone; Windows' refusal to rename an open folder.

## Files

**May touch:** `tests/moments.py` (new), `tests/operations/` (new), `tests/test_moments.py` (new), `tests/test_code_rules.py`, `tests/conftest.py`, `tests/test_release_workflow.py`, `tests/CLAUDE.md`, `.github/workflows/tests.yml`, `.github/workflows/moments.yml` (new), `.github/workflows/daily-mac.yml`, `.github/CLAUDE.md`, `scripts/what_to_test.py`, `tests/test_what_to_test.py`, `scripts/hook_speed.py`, `tests/test_hook_speed.py`, `.test_durations`, `pyproject.toml`, `specs/v26/`.
**Must not touch:** `erudition/`, `README.md`, `specs/board.md`, `specs/backlog.md`.

## Depends on

Nothing. It goes to `main` by a pull request of its own, without a release.
