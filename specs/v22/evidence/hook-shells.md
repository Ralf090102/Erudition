# The shells that run Claude Code's hooks, and the net under two of them (2026-12-25)

For [02 guard-hook](../tickets/02-guard-hook/prd.md). Measured on Windows 11 with Claude Code 2.1.356, Git Bash 5.2 and Windows PowerShell 5.1. The real `claude -p` ran in new folders, with a home, a config folder and settings of its own, a key that is none, and a stand-in for the model that asks for one command (`echo ran > ran.txt`). "Ran" means that the file was there afterwards.

The checks are tests and take no preparation but `uv` and the network (`claude` on the PATH for the first table, else that one is skipped):

```
env -u CLAUDE_CONFIG_DIR uv run pytest -q -s -m wheels tests/test_hook_net.py
```

## Which shell, and what it makes of each end

| The hook | In Git Bash | Without Git Bash (PowerShell 5.1) |
|---|---|---|
| says its shell | ran: `bash.exe -c "<command>"`, bash 5.2.37 | ran: `powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "<command> …"` |
| ends with 0 | ran | ran |
| ends with 2 | refused | refused |
| ends with 1 | **ran** | refused by Claude Code: "Git Bash wasn't found, so only exit code 0 or 2 counts" |
| its program is missing | **ran** (127) | refused, for the same reason |
| is killed, or takes longer than its timeout | **ran** | not tried |
| missing program, `\|\| exit 2` behind it | refused | refused, as a syntax error |
| **fine** program, `\|\| exit 2` behind it | ran | **refused**: PowerShell 5.1 has no `\|\|` |
| asks for `"shell": "bash"` | ran | refused: "requires bash but Git Bash was not found" |

- **Without Git Bash:** Claude Code looks at `C:\Program Files\Git\bin\bash.exe` whatever the environment says, so Git Bash was put out of its reach by changing that path in a throwaway copy of `claude.exe`. The installed one wasn't touched.
- **How Claude Code finds Git Bash:** `CLAUDE_CODE_GIT_BASH_PATH`, then `C:\Program Files\Git` and `C:\Program Files (x86)\Git`, then beside the first `git` on the PATH, as `<its folder>\..\bin\bash.exe`. That last one depends on the order of the PATH: with `Git\cmd` first it is found, with `Git\mingw64\bin` first it isn't. So `bootstrap` goes by the two fixed places only.
- **A refusal quotes the hook's whole command** (`PreToolUse:Bash hook error: [<command>]: <what it said>`), uncut. That is why the net is one short line.

### On the Mac

macOS 27.3 with the same Claude Code. It runs a hook with `/bin/sh`, which is bash 3.2.57 there.

| The hook | On the Mac |
|---|---|
| ends with 0 | ran |
| ends with 2 | refused |
| ends with 1 | **ran** |
| as 0.24.1 wrote it, no `erudition` | **ran** (127) |
| with the net: no `erudition`, or a broken one | refused, with the sentence |
| with the net: one that refuses | refused, its words |
| with the net: one that says yes | ran |

## The command, one for each shell

| System | `git-guard` |
|---|---|
| macOS, Linux, Windows with Git Bash | `trap : INT; trap 'exit 2' 0; exec 3>&1; e=$(exec erudition hook git-guard --scope <name> 2>&1 >&3); case $?$e in 0*) trap - 0;; 2*BLOCKED*) ;; *) echo "<sentence>" >&2;; esac; [ -z "$e" ] \|\| printf "%s\n" "$e" >&2` |
| Windows without it, with `"shell": "powershell"` | `try { erudition hook git-guard --scope <name> } catch { }; if ($LASTEXITCODE -in 0, 2) { exit $LASTEXITCODE }; [Console]::Error.WriteLine("<sentence>"); exit 2` |

| System | `thread-filter` |
|---|---|
| macOS, Linux, Windows with Git Bash | `n='<note>'; trap : INT; trap 'printf "%s\n" "$n"; exit 0' 0; o=$(exec erudition hook thread-filter --scope <name>) && case $o in {*) n=$o;; esac` |
| Windows without it, with `"shell": "powershell"` | `try { $o = erudition hook thread-filter --scope <name> } catch { }; if ($LASTEXITCODE -ne 0 -or -not ($o -like '{*')) { $o = '<note>' }; $o; exit 0` |

The sentence: *Erudition couldn't check this command, so it is refused. The user has to run erudition doctor --scope `<name>` in a terminal of their own, or uv tool install --force erudition-mcp if erudition isn't found.*

**Why two forms.** No string is right in both shells, as the real Claude Code shows (each cell is a harmless command):

| Written for | Run in | No `erudition` | A broken one | One that refuses | One that says yes |
|---|---|---|---|---|---|
| sh | Git Bash | refused, sentence | refused, sentence | refused, its words | **ran** |
| sh | PowerShell | refused | refused | refused, its words lost | **refused**: every command would be |
| PowerShell | PowerShell | refused, sentence | refused, sentence | refused, its words | **ran** |
| PowerShell, asked for by name | Windows with Git Bash | refused, sentence | refused, sentence | refused, its words | **ran** |

The last row would do for all of Windows, and costs 217 ms a hook where Git Bash takes 48, with a program that does nothing. So it is written only where there is no Git Bash.

**Why this and not `|| exit 2`.** That refuses as well, and says only "command not found" or a traceback. The end of the shell itself is caught by the trap, which also holds when the shell can't start another process. INT is trapped because bash ends as its child does when that is interrupted, and the command then ran (found on Linux with bash 5.2; dash goes on).

**Why the sentence differs from the plan's words.** With `erudition.exe` gone and uv's environment still there, `uv tool install erudition-mcp` says "already installed" and brings nothing back; with `--force` it does. `erudition doctor` alone doesn't notice a damaged `hooks.py`; with `--scope` it does. For the other nine files both stop with a traceback that names the file.

## Damage

A wheel of this repo, installed by uv and behind Erudition's launcher, three of each. Each file in turn was damaged in five ways, then `erudition` taken off the PATH and its Python renamed away. For each, the hook's shell ran the command as `bootstrap` wrote it and as 0.24.1 did. Unbroken, the harmless command (`git status`) ended with 0 and the forbidden one (a forced push) with 2.

**`git-guard`, uv's install, Git Bash:** the exit code as 0.24.1 wrote it → with the net. The harmless and the forbidden command always ended alike.

| | missing | empty | cut in half | a syntax error | no right to read |
|---|---|---|---|---|---|
| `hooks.py` | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 |
| `hook_guard.py` | 1 → 2 | 1 → 2 | 2 → 2 | 1 → 2 | 1 → 2 |
| `hook_account.py` | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 |
| `access.py` | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 |
| `manifest.py` | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 |
| `config.py` | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 |
| `vault.py` | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 |
| `programs.py` | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 |
| `git_utils.py` | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 |
| `cli.py` | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 | 1 → 2 |

Every 1 let the command through. Half of `hook_guard.py` still compiles, and the guard then refuses in its own words.

| | uv's install | behind the launcher |
|---|---|---|
| a file damaged, any of the 50 ways | see above | 2 → 2 |
| the environment's Python gone | 1 → 2 (Linux: 127 → 2) | 2 → 2 |
| the launcher's own Python gone (Windows) | | 1 → 2 |
| `erudition` not on the PATH | 127 → 2 | 127 → 2 |

**`thread-filter`:** the same damages, ended with 1 or 127 where the guard did, and the whole answer was shown. With the net it ended with 0 each time and printed the hiding note, the launcher's own, as valid JSON. The one exception is the half of `hook_guard.py`, which the filter doesn't need: it answered as if unbroken.

**In PowerShell** the written form ended the same way in all 105 cases: 2 for the guard, 0 and the note for the filter.

On Linux (Ubuntu 24.04, `sh` is dash) and on the Mac the same run gave the same tables but for one code: with the environment's Python gone a hook of 0.24.1 ends with 127 on Linux and with 126 on the Mac. With the net it is 2.

**The sentence was there each time in sh.** In PowerShell it is missing where the launcher itself ends with 2 over a damaged version: stderr then holds Python's traceback alone, since PowerShell 5.1 can't hold back a program's stderr without garbling it. For the same reason a traceback comes before the sentence there, and after it in sh.

**Seen failing:** with the trap taken out of the guard's command, the unbroken guard's refusal already ended with 0, and the run stopped there.

## The same words

The 117 recorded commands of `tests/test_guard_reads.py`, each through the real `erudition`: the same exit code and the same words with the net and without it, in Git Bash, in PowerShell and in the Mac's `sh`.

## Time

200 hooks, every other one with the net, the median of each:

| | as 0.24.1 wrote it | with the net | more |
|---|---|---|---|
| Windows, Git Bash | 223 ms | 243 ms | 19 ms (21 ms in another run) |
| Linux, dash | 101 ms | 101 ms | none |
| the Mac, `sh` is bash 3.2 | 134 and 116 ms | 135 and 119 ms | 1.3 and 2.7 ms in two runs; 6.2, 6.3 and -1.3 ms in three while the machine was busy (load 17 on 10 cores) |

- **On Windows the net starts one more process**, a second `bash.exe`: the shell can only judge the program's end if it is still there, so it can't become the program as it does today. `|| exit 2` costs the same process and 13 ms. Holding back stderr, so that the sentence comes first, is the rest.
- **On the Mac the machine's other work hid it**, so the test holds the fastest hook of each form to the limit, and the net was measured by itself as well, around a program that does nothing: 400 of each in turn, median 19.6 → 21.6 ms, the fastest 14.7 → 15.8 ms. The net costs 1 to 2 ms; `|| exit 2` costs the same.
- PowerShell stays there anyway: 217 ms plain, 221 ms with the net, no further process.

## From 0.24.1, and back

`pytest -m wheels tests/test_versions.py -k newest_release`, with the newest release on PyPI (0.24.1): it sets up an account, upgrades to this version, `bootstrap` runs, and `upgrade --back` goes back and comes forward again. After both steps the account's hook refused a forced push and let `git status` through, so in 0.24.1 too. With the exception in `versions.py` taken out, it stops (the test calls this version 0.90.5):

> ❌ upgrade: 0.24.1 isn't in use again: its doctor fails what the version before didn't (doctor --scope acme: hooks: settings.json lacks the --scope acme hooks; reach: the settings don't run the thread filter, so acme can read every account's threads); 0.90.5 is still in use

## A guard that never answers (2026-12-27, on the user's yes)

No command can catch that its own shell is killed, or that Claude Code ends it for taking too long. So the guard's three hooks also carry `"onFailure": "block"`, in both forms. The real Claude Code on the Mac, five seconds for each hook:

| The hook | 2.1.356 | 2.1.294, which doesn't know the word |
|---|---|---|
| the net's command alone, the guard hangs | **ran** | **ran** |
| the net's command alone, its shell is killed | **ran** | **ran** |
| as `bootstrap` writes it now, the guard hangs | refused: "timed out; blocking because onFailure is "block"" | **ran** |
| as `bootstrap` writes it now, its shell is killed | refused: "failed; blocking because onFailure is "block"" | **ran** |
| the other eight ends of the table above | as before | as before |

An older Claude Code passes over the word and keeps the rest of the settings. A hook without the word counts as an older form: `doctor` warns, `bootstrap --scope` adds it in place. The hook's own time stays Claude Code's 600 seconds.

## What the net doesn't catch

- **The filter's hook, when Claude Code ends it** by its timeout or its shell is killed: the whole answer is shown. `"onFailure": "block"` doesn't help there: after a tool has run it does what an end with 2 does, and the model read the answer in all four tries (ended with 0, with 2, timed out with and without the word).
- **A program that ends with 0 and has judged nothing.** An `erudition.exe` of zero bytes does that in Git Bash, which takes it for an empty script. From outside it looks like a yes; only a guard that says its yes in its own way, as the launcher asks of a version, would close it.
- **Git Bash removed after `bootstrap`:** every command is refused until `bootstrap` runs again, which `doctor` and the session start ask for. The filter's hook then fails, and what Claude Code does with the answer wasn't tried.
