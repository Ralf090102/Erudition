# v21/27 guard-checks: the numbers

Measured 2026-12-24 on a Mac. "Base" is `v21/30-powershell-guard-b` at d900d86, "now" is the branch with every rule. Tokens were made at run time and none is written down. Only counts and shapes left the transcripts.

## What was refused stays refused (eval 5)

- Every command of the guard's tests, for both accounts: 19,268 answers to 16,418 different commands, 9,253 of them refusals. Code and stderr are the same at base and now, letter by letter: 0 differ.
- The guard's own suite passes without a changed row.
- The run that logs the answers fails ten tests about a dead network share, at base as now: the logger looks at the disk itself. Without it they pass.

## A token in a commit (evals 1 to 3)

- `tests/test_guard_tokens.py`, 96 tests in real repos under a temp folder. 73 tests failed before the rule was written. The first review broke the rule in 21 ways, of which 10 passed the tests; 10 more tests now hold the marker's place, the second, GitHub's newer form, links, binary files, git's variables and a key to sign with. `--ignore-submodules` and `GIT_OPTIONAL_LOCKS` are precautions that no test holds, like the two options below.
- What the last commits would have been told, line by line:

| Repo | Commits | Lines added | Refused |
|---|---|---|---|
| this one | 300 | 27,381 | 0 |
| a second | 300 | 89,970 | 0 |
| a third | 300 | 53,055 | 0 |
| the third, further back | 1,500 | 980,051 | 0 |
| this one, all of it | 1,325 | 349,179 | 4 commits, 25 lines |

- The 25 lines are made-up tokens that were once written into tests and evidence. The second and the third repo share 7 commits.
- `git diff-index` starts no external diff and no text conversion by itself (git 2.56.1, throwaway repos: only with `--ext-diff` and `--textconv`). The guard forbids both all the same.

The hook as a process of its own, 20 rounds in turns, medians, on a quiet machine:

| | Base | Now | More |
|---|---|---|---|
| `git status`, work account | 50 ms | 50 ms | 0 |
| `git status`, personal | 49 ms | 50 ms | 1 |
| `git commit`, work account | 58 ms | 70 ms | 12 |
| `git commit`, personal | 49 ms | 61 ms | 12 |
| `git add -A && git commit`, work account | 58 ms | 84 ms | 26 |
| `git add -A && git commit`, personal | 50 ms | 77 ms | 27 |
| `git commit -am`, work account | 59 ms | 78 ms | 19 |
| `git commit -am`, personal | 49 ms | 72 ms | 22 |

With a load of about 20 from other work, `git commit` took 31 to 49 ms more, and the other two 71 to 99. What it adds is the start of git, three or four times.

## Read-only commands that name an access file (eval 4)

- A work account's own commands, 31,995 different ones: 199 name an access file. Base refuses 98 of them, now 96.
- The rule itself refused 68 and refuses 66. The two that run now were the only ones that just read: patterns of `awk`. The other 66 hand a script to Python, `perl` or a shell.
- `tests/test_guard_reads.py`: 100 attempts to hide an opening behind a harmless word, all refused, at base as now. The last 12 came with the review of this rule: options that the shell makes of braces, a second command in `sed`'s script, and `<>`; 11 of them had passed. Of 39,408 real commands, 260 of which name an access file, none is judged otherwise since. Of 17 honest reads, 7 failed before the rule.

## Python by another name, and Python that starts Erudition

- Python by another name (`py`, `pypy3`, `ipython`, `uv run -`): 34 of its 54 tests failed before. It changes no real command.
- Python code that starts Erudition's command line or its page by itself (asked for by 20's security review): 56 of 144 tests failed before.
- Judged by its text, that rule refused 10 honest real commands: scripts that edit Erudition's own source and hold such a line in a string. So the code is parsed (`ast`), and its strings count only when they are a mere name or when the code has `exec` or `eval`. That left 3, which only looked at a function's `__code__`; they pass too. Now it refuses **0 of 31,995**.
- 38 of the real commands hold such a line beside Python. Each puts it into a file or into a string for another process; none gives it to Python directly.
- Code that `ast` can't take is judged by its text, together with the rest of the command: what only the shell knows, a syntax the hook's own Python doesn't have, nesting that is too deep, more than 100,000 letters. It is refused when one of the ways in stands anywhere in it, in a string as well, and runs otherwise.
- Nesting of 100,000 levels, 15 kinds, in a thread, on Python 3.11 to 3.15: an ordinary error each time, never the end of the process. The limit on the length keeps the slowest text at about 0.2 s.

## The vault from above (eval 6)

**Changed after the first review.** The rule took every program it didn't know for one that reads folders, so it refused `curl http://localhost/`, `docker exec app ls /`, `ssh host df -h /`, `chmod 700 ~` and loops that only list. Now only programs known to take in a whole folder are judged by the folder they are given (`_OPENS_FOLDERS`), a container by what is mounted or copied into it, `npx` and `python -m` by what they start, and a loop by what its body does with each word. A glob that reaches into the vault is refused as before for every program that isn't a listing. 74 more rows hold this; the numbers below are the first version's. Of 39,450 real commands (the folders of old sessions taken as there), the first version refused 4 and this one **none**; every other answer to them is the same.

**Changed after the second review.** What stands right after an option of a starter was taken for that option's value, so `xargs -I{} rg -l {} ~/projects`, `time -p rg x ~` and `sudo -n rg x ~` ran; now a program that the rule knows is one there too. 11 rows failed before. `echo` and `printf` are no longer programs that open what they are given: `echo "$HOME" | pbcopy` runs again. Loops in loops could make a word of gigabytes, of which a test process died; no word is longer than a path now. Of 39,592 real commands none is judged otherwise since. The review broke the code in 63 ways, of which 15 went unnoticed; the loop that never ends, the length of a placeholder, `tree` and `compose` have a row now.

- `tests/test_guard_above.py`: 28's whole table, asked of the folder above the vault, of the home folder and of `/`. 385 of 555 tests failed before.
- Of the same 31,995 real commands, 3 are newly refused, and they have one honest shape: a script of the session's own that is given `$HOME` as a word (three runs of one script). That is fewer than the handful that goes to the user.
- The first version refused 37. Most were false, and each cure has a row: a pattern that begins with a dot, a fragment of a regular expression, `${x// /}`, `paste -sd~`.

## Each check broken once

68 variants, each with one check taken out, in a copy of the tree: 66 are caught by a test. The other two take out `--no-ext-diff` and `--no-textconv`, which change nothing with today's git (above). One variant had no row that failed (a slash inside a bracket of `awk`); it has one now.

## Size

`erudition/` against its base: 459 lines in, 34 out, 425 net; 484 net after its two reviews, most of it the loops and the containers. The brief said 350. The coordinator allowed 400 for the cases it wanted kept (pathspecs that exclude, repos of SHA-256, the command's own text), and 425 for reading Python code with `ast`, since 10 honest commands refused would have been too many. Tests: 837 net.
