# The guard and `prompt` load only what they use (v23/11)

"Old" is 0.25.0, "new" this branch, both run in turns on one machine. The guard judges
`git status` for a work account, `prompt` gets a message that no hint matches.

## On GitHub's machines, 2026-12-28

Medians of 15, in ms, each hook a process of its own without the launcher:

| Machine | Python | bare start | guard, old | guard, new | | `prompt`, old | `prompt`, new | |
|---|---|---|---|---|---|---|---|---|
| Linux | 3.15 | 6.8 | 74.8 | 35.2 | 47% | 202.5 | 64.1 | 32% |
| Linux | 3.11 | 5.5 | 58.7 | 31.4 | 53% | 145.9 | 50.7 | 35% |
| Windows | 3.15 | 18.7 | 120.4 | 70.3 | 58% | 288.0 | 108.2 | 38% |
| Windows | 3.11 | 16.2 | 113.8 | 70.8 | 62% | 260.8 | 101.4 | 39% |
| Mac | 3.15 | 23.5 | 118.2 | 70.8 | 60% | 287.9 | 101.6 | 35% |

Without compiled files, as at the first run after an install:

| Machine | Python | guard, old | guard, new | `prompt`, old | `prompt`, new |
|---|---|---|---|---|---|
| Linux | 3.15 | 161.2 | 106.7 | 560.9 | 142.2 |
| Linux | 3.11 | 107.3 | 68.1 | 335.3 | 91.9 |
| Windows | 3.15 | 204.5 | 133.4 | 629.1 | 174.0 |
| Windows | 3.11 | 184.1 | 121.5 | 535.1 | 157.8 |
| Mac | 3.15 | 221.2 | 146.8 | 675.5 | 216.9 |

So nothing is slower on 3.11 (check 7).

## On the PC, 2026-12-29

`scripts/hook_speed.py --run` on a built vault, 0.25.0 and this build in turns, three rounds, medians of 25, 4 to 7%
busy. Windows 11, 12 cores, Python 3.15; each hook with its launcher.

| Hook | 0.25.0 | New | Share |
|---|---|---|---|
| a bare start | 42, 42, 42 ms | 42, 42, 42 ms | |
| `git-guard` | 158, 157, 159 ms | 103, 105, 102 ms | 65%: over the target of 63, within the 72 that the owner accepts |
| `prompt` | 339, 334, 339 ms | 146, 147, 144 ms | 43%, target 55 |

The speed test's number there: 3.43, 3.50 and 3.44 bare starts, with a limit of 5.5.

## The limit of the speed test (check 6)

`test_the_guard_before_an_ordinary_command_takes_few_bare_starts_of_python`, in bare starts of Python:

| Machine | Runs | The most, plus a quarter |
|---|---|---|
| Linux, 3.15 | 5.23, 5.22, 5.23 on one machine; 4.67, 4.72, 4.72 on another | 6.5 |
| Windows, 3.11 | 4.40, 4.33, 4.32; 4.30, 4.23, 4.41 | 5.5 |
| Mac, 3.15 | 2.79 and 3.17 on a busy one, 3.0 on GitHub's | 4 |

0.25.0's guard takes 11, 7 and 5 to 6 bare starts there, and this one with every late module imported at the top 6.14 on
the Mac: each is over its limit.

## The same answers (check 8)

A start and 11 prompts (a hint's word in capitals, in the middle, twice, in other scripts, none, an empty message, a
number in place of a text, 81,000 characters) for both accounts, in 15 worlds: six kinds of declared Inputs, a session in
another repo, in the vault, in no repo and in a worktree, a broken manifest, a broken note interface, a note that is no
UTF-8, a note that is gone and an access lock that is gone. Old and new, each hook a process of its own, gave the same
output, the same lines on stderr, the same exit codes and the same kept state, 30 of 30.

## On the quiet Mac, 2026-12-30

`scripts/hook_speed.py --run` at 02:03, 0.25.0 and 0.26.0's code in turns, three rounds, medians of 25, load 1.7. Python 3.15.

| Hook | 0.25.0 | New | Share |
|---|---|---|---|
| a bare start | 11, 11, 11 ms | 10, 10, 11 ms | |
| `git-guard` | 50, 52, 53 ms | 26, 27, 27 ms | 51 to 52%, target 63 |
| `prompt` | 124, 123, 123 ms | 56, 56, 56 ms | 45 to 46%, target 55 |

The speed test's number: 2.58, 2.54 and 2.59 bare starts. The limit of 4 stays.
What the net around the guard costs: 0.9 ms (medians of 100: 29.9 without, 30.8 with it); of this one only the medians were kept.
