# 10 outside-proof

A script that knows nothing of Erudition's code kills the installed version at random moments while it writes, and checks with its own list that everything which was answered with "done" is there, once.

## Why

The tool of 03 is written by whoever cures the faults, and stops a program only where Python tells of an event. A kill from outside, at any instant, also meets what happens in between: half a file, git, the database, the answer on its way.

## Behaviour

1. **The script** is `scripts/random_kills.py`. It imports only Python's standard library, nothing of `erudition`, and reads notes with its own few lines. It is given a program to test: the path of an installed `erudition`, or a wheel, which it installs into a folder of its own.
2. **Its world** is made by itself below one new folder, with a home of its own: a vault with 1,500 notes, 90 Dailies, 12 projects, 60 memories, two accounts, a config and a manifest; git with a remote on the same disk; and a second clone that stands for the other machine and pushes a change every few seconds. No program in it can find the real home, T3 Code, Tailscale or the real vault: the environment holds only what is named in the script. It refuses to run when one of these paths leads out of its folder.
3. **What it does,** at random from a seed that it prints: the MCP tools over the server's own protocol, as a client does (a Log line, a new note, text added to one, text replaced, a memory, a draft approved, edited, discarded); the hooks by their command (a session's start, a Stop, a session's end); a digest with a summariser of its own; `erudition pin`. Each thing it writes has a word of its own that occurs nowhere else.
4. **The kill:** at a random instant between the call and a little after its usual end, the program and everything it started ends without a word (`SIGKILL`; on Windows the job's end). Erudition starts two programs in a session of their own, the digest and the one behind a start, which a kill of the group misses. So the script finds them by a word that it puts into the environment of all it starts (`ps -E` on the Mac), and ends those as well. In one of five plays it ends only the program itself, so that what it had started goes on.
5. **Its list:** for each thing that was answered with "done" when the kill came, and for each that wasn't.
6. **After each kill** it starts the next thing at once, so that the next run meets what was left. Time that would have passed is played for one thing alone: an `index.lock` that no running git can own is made eleven minutes older before each look. After every 25 kills, and at the end, it lets one Stop run to its end in each clone and then looks:
   - each thing answered "done" is there exactly once, in the note and in git, in both clones
   - each thing not answered is there once or not at all, never in part and never twice
   - a draft that was discarded is nowhere; one that was approved is in the Log once and waits nowhere
   - every note that it never touched is what it was, byte for byte
   - git is clean, no merge is open, no lock is left, and no file of a name that it doesn't know is committed
   - doctor reports no fault that it didn't report at the beginning
7. **What it prints:** one line for each 100 kills; at the end the number of kills, how many met a running write, what it looked at, and each fault with the seed and the number that play it again. It ends with 1 if there was a fault.
8. **Its time:** it uses one processor for itself and one for the program, runs nothing side by side, and says at the start how long it will take, from its first ten plays. 1,000 kills take at most an hour on the Mac.

## Teeth

Run first against 0.30.1, the version before the cures, where it has to find faults: a discarded draft that comes back is one that is known. If it finds none in 1,000 kills, it is mended before anything else, since it then proves nothing.

## Non-goals

A place in CI; the page's buttons (the tool of 03 plays their handlers); power loss; `bootstrap`, access and installs, which a person starts and watches; speed.

## Edge cases

A kill before the program did anything is "not answered" to the list, one after its answer was out and not yet read is an answer; the clock at midnight (the script sets the zone as the tests do); the other clone pushing at the same second; a run that is stopped by hand leaves nothing running; the Mac's clean-up of old files at 03:35 (the folder lies outside the system's temp folder).

## Files

**May touch:** `scripts/random_kills.py` (new), `tests/test_random_kills.py` (new), `specs/v26/`.
**Must not touch:** `erudition/`, `tests/operations/`, `tests/moments.py`, `README.md`, `specs/board.md`.

## Depends on

02, for 0.30.1 as the version before. It is run again before 0.31.0, 0.32.0 and 0.33.0, and by 11 on both machines.
