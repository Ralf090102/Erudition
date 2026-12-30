# Newer notes come in behind the start (v23/12)

All of it was run on 2026-12-29, on built vaults with a remote of their own. "The program" is the one behind a start,
which fetches and merges.

## All at once (check 7)

`test_a_stop_a_repo_stop_and_the_program_at_once_lose_nothing` with `CATCHUP_ROUNDS=200`: in each round another clone
adds a line to the day's Daily at the remote, this one writes a line to the same Daily and a new note, and a Stop, a
`repo-stop` and the program begin at once, each a process of its own. After each round no `index.lock` is left and nobody
warned; after the last one and one more Stop, both clones' lines of every round are in the Daily at the remote.

| Machine | Rounds | Took |
|---|---|---|
| GitHub's Linux, Python 3.15 | 200 passed | 83 s |
| GitHub's Mac, Python 3.15 | 200 passed | about 8 min |
| GitHub's Windows, Python 3.15 | 200 passed, twice | 7 min 42 s and 8 min 58 s |
| GitHub's Windows, Python 3.11 | 200 passed, twice | 9 min 14 s and 9 min 22 s |

A first run on Windows never ended: GitHub lost that machine after 48 minutes ("The hosted runner lost communication
with the server"), and there is no log. So the four runs above also counted, after every fifth round, what else ran: one
Python (the test's own), no git, and 140 to 149 processes in all from the first round to the last.

## Killed (check 8)

`test_a_program_killed_at_any_moment_leaves_a_whole_vault` with `CATCHUP_MOMENTS=50`: the program is killed at 50 moments
spread over one and a half times its run. Every second time its gits are killed with it, as when the machine is
shut off; an `index.lock` that such a git leaves behind is deleted by hand, as Erudition's own line says (nothing else can
tell it from one in use). Passed on GitHub's Linux, Mac and Windows: each time the next start and Stop warn of nothing,
and both clones' 40 notes are whole, here and at the remote.

## How long a start takes by what its remote does (check 1)

Medians of 10 in turns, in ms. "Held": a `repo-stop` that hangs on the dead remote holds the sync's lock, and the start
may wait a second for it.

| Start | Machine | no upstream | quick | answers after 5 s | dead | fails | held |
|---|---|---|---|---|---|---|---|
| `session-start` | GitHub's Linux | 195 | 204 | 197 | 202 | 205 | 1198 |
| | GitHub's Windows | 433 | 475 | 464 | 480 | 473 | 1412 |
| | the PC, 6% busy (medians of 8) | 526 | 532 | 529 | 533 | 541 | 1487 |
| | GitHub's Mac, first run | 1150 | 1154 | 1491 | 1214 | 1091 | 2193 |
| | GitHub's Mac, second run | 922 | 998 | 996 | 1136 | 1124 | 1892 |
| | the quiet Mac, 2026-12-30 | 153 | 158 | 156 | 153 | 159 | 1172 |
| `repo-start` | GitHub's Linux | 187 | 198 | 193 | 191 | 194 | 1193 |
| | GitHub's Windows | 364 | 403 | 396 | 415 | 416 | 1337 |
| | the PC | 442 | 447 | 455 | 439 | 448 | 1395 |
| | GitHub's Mac, first run | 853 | 910 | 873 | 905 | 1155 | 1897 |
| | GitHub's Mac, second run | 860 | 919 | 862 | 894 | 874 | 1821 |
| | the quiet Mac, 2026-12-30 | 128 | 132 | 149 | 155 | 137 | 1169 |

On Linux and Windows every case is within 52 ms of a start that fetches nothing, on the PC within 15, on the quiet Mac within 27. GitHub's Macs scatter by more than the 100 ms
that the check allows, and not by what the remote does: the slow remote was 341 ms above in the first run and 74 in the
second.

## What git does when two move the same reference (check 7)

Seen with git 2.56.1, two gits in one clone:

- A push while another git holds `refs/remotes/origin/main` here succeeds: the remote has the commits and git ends with 0.
  Only the reference here stays old, with an error on stderr.
- A fetch at that moment ends with 1, "cannot lock ref", and says which of two things it was. "is at … but expected …":
  another one moved the reference between this fetch's look and its change of it. In 50 of 75 fetches that were made to
  overlap it was that, and each time the reference had the newest commit. "Unable to create …main.lock: File exists": some
  git holds the reference, or one that was killed left the file there.
- So a fetch is tried again, up to four times. Overtaken a second time, it is no failure: whoever overtook it had asked
  the remote after it began. A file that is still there after the fourth try is one, and is told by its name.
- A push with the remote ahead is refused as `[rejected]`, `(fetch first)`, or `(non-fast-forward)` when the news was
  fetched before. That refusal is what makes a Stop fetch, merge and push once more.
- A push while the remote's own reference is held is refused as `[remote rejected]`, "cannot lock ref".

## Broken on purpose

29 variants of the code, each with one rule taken out. 26 turned a test red. Three stayed green, and each has a test now
that was seen red on it: a start that waits for the sync's lock as long as the program does; a failed merge that is still
announced after somebody resolved it by hand; a merge that takes the commit the name shows by then and not the one that
was counted. The second was a fault in the code too: a session that began before was told of a conflict that was gone.

After the review 19 more, one or more for each finding ([the plan](../plan.md), "12, after its review"): all turned a test red.
