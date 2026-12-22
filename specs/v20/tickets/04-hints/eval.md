# 04 hints: eval

## Checks

1. **Claude-runs.** `tests/test_hook_inputs.py`, through `run_hook_cli` on a built vault and repo, personal and `acme`: the exact text of the session start and of a prompt that matches one, two and four inputs (three lines, the fourth at the next match); no match; a second prompt with the same word gives `{}`; after a `SessionStart` with `source: "compact"` it is given again, after `resume` it isn't; an edited line is given again.
2. **Claude-runs.** The project folder decides: with `CLAUDE_PROJECT_DIR` set and `cwd` in another repo, the first one's hints. Targets: `vN` in a worktree that has v20 while the main checkout has v19 names v20; a missing file, a missing heading, a note that is gone; an input left with no target gives no line and is given once its file exists.
3. **Claude-runs.** Accounts: `acme` on a project whose note declares a note it can't read: it isn't mentioned, and the answer is the same as when they don't exist. An unapproved account: `{}` and the usual line on stderr. The canary sweep runs the hook with markers in the hidden targets, whys included, and passes; an input whose only targets are hidden says nothing of its why.
4. **Claude-runs.** Failure: an unreadable note, a manifest that doesn't parse, a state file that is a folder, a prompt of 1 MB, a prompt that isn't text: exit 0, `{}` or the hint, and never a traceback.
5. **Claude-runs.** Killed between the state's write and the print (simulated): the next prompt goes on, one hint lost; run twice at once: the file stays valid JSON.
6. **Claude-runs.** `bootstrap` on settings without the hook adds it once, on settings with it changes nothing, and with `repo_hooks = false` takes it out and leaves other hooks; `doctor` warns when it is missing; the scoped settings hold it.
7. **Claude-runs.** Time: `erudition hook prompt` as a process, on this machine with the real vault's size (a built vault of 1,000 notes, 30 of them projects, the session's found by `repo:` and last), as personal and as an account, median of 20 runs under 250 ms.
8. **Claude-runs.** Live: a `claude -p` session in a throwaway repo and vault with the hook installed is asked something with a trigger word: its transcript has the line as `hook_additional_context`. Whether the model then read the file is reported, not required.
9. **Claude-runs.** Every other hook prints what it printed before for the same input (the recorder from v19/08; the brief gives its path), but for the lines of behaviour 2.

## Done when

1 to 9 pass, 1 to 5 shown failing first.
