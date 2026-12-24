# Sentences for the docs, by ticket

What each builder of this release proposes. The release's ticket puts them in, in one hand.

## 19 access-plan

**README, Access:**

> If the manifest or the approved lock changes while a command waits for your answer, the command writes nothing more and says "The manifest changed meanwhile; look again." (or "The approved access changed meanwhile; look again."). Run it again. Two of these commands at once never overwrite each other's change; an editor or a `git pull` that saves in that same instant can still be overwritten. If a change is cut off halfway, `erudition access approve` finishes it.

> If something that follows an approval can't be written (an account's deny rules, its CLAUDE.md), the command says that the approval stands, names what is missing and exits 1. Put it right and run `erudition access approve` again.

> While the live manifest can't be read, no deny rule is dropped, a repo that no zone claims counts as personal, and a work account's merge needs a review.

**CLAUDE.md, Conventions:**

> - A change of access is a plan and an apply (`erudition/access_plan.py`): the plan writes nothing, `apply` writes the plan's text or raises `Changed`. The access commands write the manifest only through `access_plan.write_manifest`. A plan names personal notes, so it never goes into a log, an error's text or anything another account can read.
> - `tests/test_access_runs.py` holds the access commands to their recorded runs. Record again (`RECORD_ACCESS_RUNS=1`) only when their words are meant to change.
> - `denyrules.live_hints` raises `HintsUnread` when the live manifest can't be read: never take that for "no hints".

**README, Access (where it says what a work account's settings name):**

> They also name the full path to which a link of a personal repo leads, since the rule needs it.

## 30 powershell-guard

**README, git-guard:**

> git-guard also judges Claude Code's `PowerShell` tool. After upgrading, run `erudition bootstrap` once per account; `doctor` says when it is missing. What a command hands on is read too: the code given to `cmd /c`, `powershell`, `Invoke-Expression`, `Start-Process`, `git rebase --exec`, `git submodule foreach` and `npx concurrently`. It doesn't follow `-WorkingDirectory`, `-EncodedCommand`, or in `cmd` a variable, a bracket, `if` or `for`. A command that uses one of these and names what a rule is about is refused for a work account; for the personal one it runs with a warning, unless the part that can be read loses work.

**README, where it says that the personal account goes ahead with a line on stderr (git-guard and the review policy):**

> … goes ahead with a warning, which Claude Code shows you in the session and doesn't give to the model.

**CLAUDE.md:**

> - `psread.py` reads PowerShell for the guard and the Story. A rule takes the reader it is given (`guard.reader_of`), never `shellread` by name, and `psread` is imported only for a PowerShell command, since each import is paid on every Bash call. After changing it, compare it with PowerShell's own parser, and what it gives `cmd` or a program with what `cmd` echoes.
> - A hook that lets a call through reaches the person only by `{"systemMessage": …}` on stdout: Claude Code shows a hook's stderr when it exits with something other than 0.
