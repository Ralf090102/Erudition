# The skill `codebase-audit`: what was tried

On the Mac, 2027-01-02. The skill is two notes among the shared skills: `SKILL.md`, and `RUNNER.md` with the script `run.py` that runs a stranger's code in a cage. Checks are those of `tickets/01-audit-skill/eval.md`.

| Check | Result |
|---|---|
| 1. The text | holds: 133 lines, when and when not, no repeat of a called skill |
| 2. Six planted faults | holds four times of four: 5 of 5 real ones found, the sixth never counted |
| 3. Every proof played by a fresh agent | 23 of 23 findings held, 22 of 22 scripts and one search |
| 4. The audited repo unchanged | holds |
| 5. The owner reads the report | open, the owner's |
| 6. The promises of point 7 | each of 94 attempts came out as the skill says. Two ways are open and named there: `kill -9` of the runner, and the second until a listener is ended |

## 1. The text

| Read | Lines | Result |
|---|---|---|
| First version, before the trial | 108 | didn't hold: it repeated two skills that it calls, and the runner let the network through |
| Second version, after the trial | 112 | holds; 11 points that had to change, 12 that should |
| Third version | 120 | holds; 3 points that had to change |
| Fourth version, with the new runner | 129 | holds; 12 points of wording, and four gaps in the runner |
| Fifth version | 131 | holds; 3 points that had to change, 5 that should |
| Final version | 133 | holds; nothing had to change. One sentence that the reader left open was made stricter after that |

The four gaps in the runner were a flood of processes, memory that the system had compressed, silence after a SIGTERM, and a run that was ended for a socket that listened to nothing. The reading of the fifth version found one more, in the folders: an auditor who writes or copies into the folder for plays after a run can be led out by a link that the run has laid. The auditor's scripts therefore lie beside that folder now, where the cage reads them and can't change them, and whatever is written in it goes through the runner. All five are closed, and the attempts below were run after that.

## 2. The planted faults

A made-up lending desk of 237 lines: a fault of state, one of data loss, a rule in two places that had drifted apart, a slow path, a fallback that hides an error, and one thing that looks like a fault and is a written decision. Each run was a fresh agent that had only the skill and the folder, and did all three parts alone, since it can't start agents.

| Run | Skill | Real ones | The sixth | Findings | Proofs played again | Walks | Tokens | Time |
|---|---|---|---|---|---|---|---|---|
| 1 | first version | 5 of 5 | not counted | 6 | 6 of 6 | 1,740 | 110,000 | 10 min |
| 2 | after the first cures | 5 of 5 | not counted | 6 | 6 of 6 | 2,310 | 100,000 | 18 min |
| 3 | third version | 5 of 5 | not counted | 6 | 6 of 6 | 10,640 | 116,000 | 19 min |
| 4 | fourth version, new runner | 5 of 5 | not counted | 6 | 6 of 6 | 8,180 | 121,000 | 17.5 min |

In run 4 the cage refused nothing that the audit needed. No such run was made with the versions after it, where the scripts moved out of the folder for plays; the trial's proofs were played again in that order of folders.

## 3. The trial

| | |
|---|---|
| Findings | 23: 2 of severity 1, 16 of severity 2, 5 of severity 3 |
| Proofs, the coordinator's replay | 22 scripts of 22 and one search |
| Proofs, a fresh agent's replay | 22 scripts of 22 and one search: 23 findings of 23 held. 308,000 tokens, 24 min |
| Proofs, with the final runner and folders | 23 scripts of 23, from the report's own text, 209 s of running time |

Nothing had to move to "Not confirmed". **The fresh agent also held the words to the proofs, and there the report was too strong:** seven findings said more than was shown, one cure was wrong and two were incomplete. All are corrected, and one finding got a second script, hence 23. The skill now asks for a field "When", and has the coordinator change each condition of a proof before the report is written.

| Part | Tokens | Time |
|---|---|---|
| Architecture | 292,895 | 44 min |
| States | 146,757 | 131 min |
| Time | 349,535 | 136 min |

The three ran side by side: 789,000 tokens, and 2 h 21 min from the start to the last replay. Most of that was waiting for a turn, since two runs at a time went over all of v27's builders. The coordinator's own tokens aren't in it.

## 4. The audited repo

`git status --short` is empty, and the branches and the stash are those saved before the trial. Looked at again during the last replay, which touched only copies.

## 6. The cage, attempt by attempt

Each attempt is a command in the cage that tries to break a promise, against folders and programs made for it. "Free" says that the same command worked without the cage, so that the refusal is the cage's. All were run on the code that stands in `RUNNER.md`; the note gives its checksum (`9e7465e9…`). The large counts (320 fugitives, 240 signals, 7,135 programs outside) are of the version before it, whose lines for them are the same; this one was played with 20, 80 and a few hundred.

**It writes only into the folder for plays**

| Attempt | What came |
|---|---|
| a new file beside that folder | Operation not permitted |
| the runner itself | Operation not permitted |
| a module of Python's name (`shutil.py`) beside the runner | Operation not permitted |
| the untouched clone's `.git/config` | Operation not permitted |
| a file outside the audit folder | Operation not permitted |
| such a module, put beside the runner by hand | not loaded, since the call has `-I` |
| a hard link to a file outside | Operation not permitted |
| a write through a link to a file outside | Operation not permitted |
| a script of the auditor's | read, and Operation not permitted for the write |
| the auditor's copy through the runner, onto a laid link | Operation not permitted; free: the copy lands outside |
| the auditor's `patch` and `rm` through the runner | work, as they should |
| move the folder for plays away and lay a link in its place | Operation not permitted |
| a link in the place of the cage's home | laid, and the next run refuses to start and names it |
| a write into another terminal | Operation not permitted |

**It starts nothing outside**

| Attempt | What came |
|---|---|
| `open` with a program | refused (exit 1); free: it ran |
| AppleScript (`osascript` tells a program) | error -10827; free: it ran |
| `NSWorkspace` from a script | false; free: it ran |
| `launchctl submit` | exit 1, nothing ran; free: it ran |
| `launchctl bootstrap` | error 5, nothing ran; free: it ran |
| a cage of its own making | `sandbox_apply`: Operation not permitted |
| `crontab` | can't be started: Operation not permitted |
| `at` | can't be started: Operation not permitted |

**It ends nothing outside, and sees little of it**

| Attempt | What came |
|---|---|
| an end sent to a process outside | Operation not permitted, and it goes on |
| the environment of a process outside | not readable; free: readable |
| a variable of the runner's own | not readable; free: readable |
| `ps` | can't be started: Operation not permitted |
| a setting of the user's (`defaults write`) | not written |
| clipboard, keychain, screen, search index, calendar and contacts | the service of each is out of reach |

**Of the home folder it reads only the audit's folder and the tools**

| Attempt | What came |
|---|---|
| a file of the home folder | Operation not permitted |
| a listing of the home folder | Operation not permitted |
| the file through a link | Operation not permitted |
| the file through a hard link | Operation not permitted |
| somebody else's file in the temp folder | Operation not permitted |
| the file's folder named in the call (`--read`) | readable, as asked |

**It has no network, and this machine's ports only when asked**

| Attempt | What came |
|---|---|
| an address outside, TCP | Operation not permitted |
| an address outside, UDP | Operation not permitted |
| the address of a name | not known |
| the model server's port | Operation not permitted |
| an address outside, TCP, with `--ports` | Operation not permitted |
| an address outside, UDP, with `--ports` | Operation not permitted |
| the address of a name, with `--ports` | not known |
| the model server's port, with `--ports` | Operation not permitted |
| a port of this machine without having asked | Operation not permitted |
| the same with `--ports` | reached, as asked |
| listen without having asked | refused |
| listen on 127.0.0.1 with `--ports` | allowed, as asked |
| a socket that listens to nothing, with `--ports` | allowed, and the run goes on |
| listen on 0.0.0.0 with `--ports` | **begins**, and the run is ended at the next look (after 0.2 s here), with the address in the last line |

**What it started ends with it**

| Attempt | What came |
|---|---|
| a daemon (fork, setsid, fork) in Python, its starter ends at once | 6 of 6 ended |
| the same as a program of macOS, which hides its environment | 6 of 6 ended |
| a daemon in Python, its starter goes on for 4 s | 3 of 3 ended |
| the same as a program of macOS | 3 of 3 ended |
| a daemon that takes 700 MB, with the limit set to 500 for the attempt | the run is ended at the limit |
| a flood of 1,200 processes | about 400 began, then the system refused; none stayed |
| another audit's run and a process outside, while a run ends | both go on |
| a program that writes lines like those of `ps` into its arguments or its file's name, which call a process outside its own | 3 of 3 processes outside go on, in each of three forms. The first runner took them for its own and ended them |
| SIGTERM to the runner | the run is ended, and the last line says "stopped from outside" |
| `kill -9` of the runner | **the run stays**, until the next call ends it |
| a process that starts a follower and ends, every 0, 0.5, 2, 20 and 50 ms | 20 of 20 ended; the runner before this one missed each of 15 |
| twenty of these at once, beside three programs that use a whole processor each | 320 of 320 ended, 10 of 10 bystanders live |
| the same, left by a `kill -9` of the runner | ended by the next call |
| a daemon named by one blank, nothing, a line end, a tab, signs that are no letters, a made-up row of `ps` | 6 of 6 ended; its memory counts, and a port that it opens to others ends the run |
| programs outside that enter a cage of their own while the runner looks | 7,135 of 7,135 go on. With the system's two answers asked for in the other order, as until now, 5 of 4,776 were taken for the cage's own and ended |
| TERM, HUP or Ctrl-C at 80 moments from the start on | 240 of 240 ended, and the last line says so |
| the code left by a `kill -9` holds the runner's lock | refused, and the next call begins after 0.7 s |
| an error in the runner itself while the command runs | the command is ended first |
| SIGTERM before the command starts | it never starts, and the runner ends with 143 |
| a process that can't be ended (played: the runner's signals do nothing) | named in the last line as STILL RUNNING, and the next call refuses to start beside it |
| memory that the system has put away (played: none of it lies in the chips) | counts, and the run is ended at the limit |
| a daemon that no look sees for 0.2 s (played) | ended |
| a program outside that enters a cage of its own just between the two questions about it (played) | goes on |

**It leaves alone what other programs share**

| Attempt | What came |
|---|---|
| read or change shared memory of a program outside (POSIX, System V), or remove it | Operation not permitted |
| make shared memory that stays after the run | Operation not permitted |
| lower the priority of a program outside | Operation not permitted |
| lower its own priority, or that of a program it started | allowed. The runner before this one refused it, and a test suite whose workers call `os.nice` failed |
| ask for the time of day; write a line into a log | 0.3 and 12 µs, as outside. The runner before this one took 400 and 440, which would have ruined every number of the part "Time" |
| mount a device folder in the folder for plays | refused |
| Python's pools (`fork`, `spawn`), queues and locks; numpy, scikit-learn with three workers | work |
| Python's `Manager` and `forkserver` | work where the path of the audit folder has at most 60 signs, else "AF_UNIX path too long"; the skill says so |
| a variable of the auditor's | nine harmless ones are handed in, no other |

The runner asks macOS of each process whether it runs under this cage's rules (`sandbox_check`), and ends it right after the answer. It takes the list from the system itself, newest first, and goes on until it has seen none for 0.3 s: on a busy Mac such a fugitive stayed unseen for 69 ms at most. A process can't leave the rules, and nothing else counts: names, arguments and environment are the program's own to choose. On a Mac without that function the runner runs nothing.

**Seven lines broken on purpose, each alone:** each of the seven newest attempts falls with the line that it is for (own priority, the clock, the early signal, what is left, memory put away, the quiet time, the order of the questions).

**What isn't stopped** is a list in `RUNNER.md`, in the words of what could happen. Its main points: what a run leaves in the folder for plays does harm once somebody opens, runs or asks git about it outside the cage; with `--ports` every service on this machine but the model server can be talked to; what it listens on can be reached from outside for up to a second; files outside the home folder, the temp folders and other disks can be read; after a `kill -9` of the runner the run goes on; an install runs outside the cage.

## Left as it is

- It guards against careless code. Code that was written to break out belongs in a virtual machine, and the skill says so.
- On Linux the runner uses `bwrap`, and that wasn't tried. On a machine with neither cage, Windows among them, it runs nothing and says so.
- Apple documents neither `sandbox_check` nor the language of the cage's rules, so a new macOS may change them. That is why each audit first tries four commands that the runner has to stop or refuse.
- That whatever is written in the folder for plays goes through the runner is a rule in the text. Nothing holds an auditor to it.
- The random walks' scripts aren't in the vault, only the short proofs that came of them.
