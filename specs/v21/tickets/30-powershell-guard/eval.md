# 30 powershell-guard: eval

## Checks

1. **Claude-runs, on Windows. Claude Code itself.** `claude -p` in a throwaway repo whose project settings run the branch's guard, asked to use its PowerShell tool:
   - with the hook on `Bash` alone `git reset --hard` runs (the fault, seen once), with the new registration it is blocked and the model gets the reason;
   - a commit with a here-string that quotes `git push --force` goes through;
   - written down: which PowerShell it starts, whether `cd` carries over, and whether a command of the Monitor tool reaches the guard (if not, the registration names it too).
2. **Claude-runs, on Windows. PowerShell is the judge.** 2,000 generated commands (each kind of quote, here-strings, `` ` ``, `;` `|` `&&` `||`, comments, blocks, nesting) are parsed, not run, by PowerShell's own `Parser.ParseInput`, in 5.1 and in 7 where it is installed. The commands and literal words `psread` gives are the parser's, or `psread` says it can't read the command. A wrong word is a fail. The seed is printed; a hundred of them with the parser's answers become a test that runs everywhere.
3. **Claude-runs.** A table of at least 60 PowerShell commands that break a rule, each rule of 3 with six forms or more, asserted refused for a work account; the destructive ones for the personal account too.
4. **Claude-runs.** At least 60 ordinary ones pass for both. The work account's own PowerShell commands of the last 14 days on Windows, read from its own transcripts: at most 1 in 200 is refused, and each kind of refusal is meant. Counts and kinds only are written down.
5. **Claude-runs. Bash unchanged.** The commands of 28's first check get the same answer before and after, for both accounts.
6. **Claude-runs.** 20 forms that can't be read: refused for the work account with the reason and the way out, run for the personal one.
7. **Claude-runs.** The Story's tests on PowerShell pass unchanged with the new reader.
8. **Claude-runs.** `bootstrap` in a temp home: settings that name `Bash` alone get the new entry for a work account and for the personal one; a second run changes nothing; `doctor` warns before and not after.
9. **Claude-runs. Time** of the whole hook: 60 KB of one word, of nested blocks and of here-strings, and thousands of commits in one command, each within the pace-scaled second.
10. The line count of `erudition/` against its base.

## What a review judges

As 28's: a refused form of 3 that passes, a crash that lets a work account's command run, a time over 9's, a Bash command judged differently, or a table that doesn't fail when its rule is broken. Another way past it, rare or of the kind the non-goals name, goes into the backlog.

## Done when

1 to 10 pass.
