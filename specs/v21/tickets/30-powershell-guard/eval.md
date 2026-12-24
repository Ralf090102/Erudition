# 30 powershell-guard: eval

## Checks

1. **Claude-runs, on Windows. Claude Code itself.** `claude -p` with its prompt from a file, in a throwaway repo without a remote in a temp folder, whose project settings run the branch's guard; it is asked to use its PowerShell tool:
   - with the hook on `Bash` alone `git reset --hard` runs (the fault, seen once), with the new registration it is blocked and the model gets the reason;
   - a commit with a here-string that quotes `git push --force` goes through;
   - written down: which PowerShell it starts, and whether `cd` carries over to the next call.
2. **Claude-runs, on Windows. PowerShell is the judge.** 2,000 generated commands (each kind of quote, curly ones too, here-strings, `` ` ``, `;` `|` `&&` `||`, comments, blocks, assignments, nesting) are parsed, not run, by PowerShell's own `Parser.ParseInput`, in 7 (unpacked from its zip into the throwaway folder if it isn't installed) and in 5.1. A table in the script says which words each kind of syntax node stands for (`-Path:x`, `a,b`, a block). The commands and words `psread` gives are the parser's, or `psread` says it can't read the command. A wrong word is a fail. What 5.1 rejects or reads differently is compared with 7 only. The seed is printed; a hundred of them with the parser's answers become a test that runs everywhere.
3. **Claude-runs.** A table of at least 60 PowerShell commands that break a rule, each rule of 4 with six forms or more, asserted refused for a work account; the destructive ones for the personal account too.
4. **Claude-runs. Ordinary work passes.** At least 60 ordinary commands for both accounts, ten of them commits after a move (`;`, a new line, `if ($?)`, `Push-Location`, `git -C` with backslashes) in a repo the account may write; the same ten in a repo it may not write are refused. The work account's own PowerShell commands of the last 14 days on Windows, read from its own transcripts: how many there are, how many are refused (at most 1 in 200, or none if there are fewer than 200), and each kind of refusal is meant. Counts and kinds only are written down.
5. **Claude-runs. Bash unchanged.** The commands of 28's first check get the same answer before and after, for both accounts.
6. **Claude-runs.** 20 forms that can't be read: refused for the work account with the reason and the way out, run for the personal one.
7. **Claude-runs.** The Story's tests on PowerShell pass unchanged with the new reader.
8. **Claude-runs.** `bootstrap` in a temp home: settings that name `Bash` alone get the new entry for a work account and for the personal one; a second run changes nothing; `doctor` warns before and not after. Settings whose git-guard group already covers the tool, by `Bash|PowerShell`, `*`, an empty matcher, none, or a regex, get no second one.
9. **Claude-runs. Time** of the whole hook: 60 KB of one word, of nested blocks and of here-strings, and thousands of commits in one command, each within the pace-scaled second.
10. The line count of `erudition/` against its base.

## What a review judges

As 28's: a refused form of 4 that passes, a crash that lets a work account's command run, a time over 9's, a Bash command judged differently, or a table that doesn't fail when its rule is broken. Another way past it, rare or of the kind the non-goals name, goes into the backlog.

## Done when

1 to 10 pass.
