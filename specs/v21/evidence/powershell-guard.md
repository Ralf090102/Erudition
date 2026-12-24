# v21/30 powershell-guard: the numbers

Measured 2026-12-24 on Windows 11, after the first review's fixes. "Base" is `v21/wave-6` (2babc39), "first" is the branch as it was first reviewed (3b22271), "now" is the branch with the fixes. Only counts left the transcripts.

## The reader against PowerShell's own parser (eval 2)

Generated commands, parsed and never run, by `Parser.ParseInput` of PowerShell 7.7.1.

| Seed | Made | PowerShell takes | Read the same | Not read | Wrong |
|---|---|---|---|---|---|
| 2026 | 2,000 | 921 | 887 | 34 | 0 |
| 201 | 5,000 | 2,365 | 2,268 | 97 | 0 |
| 202 | 5,000 | 2,389 | 2,322 | 67 | 0 |
| 204 | 3,000 | 1,361 | 1,303 | 58 | 0 |

- Of the commands of seed 204, PowerShell 5.1 reads 888 as 7 does, rejects 425 and reads 48 otherwise.
- 5 to 16 commands of a run have no row in the judge's table (`$$$`) and count as nothing.
- All four were asked on the last code.

## What a command hands on

- 16 lines were given to the real `cmd` (only `echo` in them), and 5 to a program through `Start-Process` or `--%`: the words were the reader's. 15 and 4 of them are tests.
- PowerShell 5.1 puts quotes around a word with a blank outside its own quotes when it hands the line to `cmd`. `Start-Process` joins its arguments with blanks and adds none.
- `git bisect run` quotes each of its words for the shell, so a string there names a program and is no code (git's source, 2.51.0).

## Ordinary work (eval 4)

- 285 everyday commands for each of the two accounts: none refused, none warned about.
- A work account's own PowerShell commands of the last 14 days: 212, of them 151 different. None refused; 1 can't be read and names nothing a rule is about.
- 40 forms that lose work: all refused for the personal account.

## Bash (eval 5)

- 1,435 commands of the guard's tests, for both accounts: 2,870 answers, 959 of them refusals. Code and stderr are the same at base and now, letter by letter, and none has a warning on stdout.
- The hook as a process of its own, `git status`, 60 rounds in turns:

| | Median | Quartiles |
|---|---|---|
| Bash, base | 0.316 s | 0.287 to 0.349 |
| Bash, first | 0.347 s | 0.300 to 0.382 |
| Bash, now | 0.316 s | 0.282 to 0.344 |
| PowerShell, now | 0.350 s | 0.315 to 0.382 |

## The warning of the personal account

Claude Code 2.1.356, `claude -p`, a throwaway repo, a command of `echo` alone that can't be read and names `git config`:

- With the tool allowed, the command ran, and the stream had a notice for the person: "PreToolUse:PowerShell says: erudition hook git-guard: the command runs, though code in it can't be read, which names git config". The model wasn't given it.
- Without a rule that allows the tool, the command waited for approval exactly as it does without a hook. `systemMessage` leaves the decision alone.

## Size

`erudition/` against its base: 753 lines in, 196 out, 557 net, and 21 more for the second review's findings. The coordinator allowed it (2026-12-24): the first review's findings on `cmd` and `Start-Process` needed the room, and the forms the ticket would drop first are the ones agents write on Windows.

## The second review's small findings

It passed the ticket at 49057b4 with 640 rows of its own, and named seven small points. All are cured, each with rows that failed before: a block or a folder's name beside `Start-Process -WorkingDirectory` was read as its code; `/work` and `-wo` of other programs counted as that parameter; every string after an `npx … -c` counted as code; `-nnw` hid the program; `findstr /s` in the vault passed; two rules had no row that failed without them.
