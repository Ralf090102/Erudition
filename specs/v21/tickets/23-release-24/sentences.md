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

## 27 guard-checks

**README, git-guard (after the list of the git commands it blocks):**

> For every account it also reads what a `git commit` would add, and refuses it when a line holds a token of a known form: a private key, or a key of Anthropic, OpenAI, GitHub, AWS, Google, Slack, PyPI or Stripe. The refusal names the file, the line and the form, never the token. When it is none, end the line with a comment that says `erudition: not a secret`. It searches the first 2 MB for at most a second, and a commit it couldn't search goes ahead with a warning. A generic password, a binary file and an alias that commits aren't seen.

**README, Access (where it says what git-guard blocks for a work account):**

> A work account can't read the vault as a whole from the shell, and not from a folder above it either: `grep -r x ~`, `cd ~ && rg x` and `cp -r ~ /tmp/x` are refused with the advice to name the folder that is meant. Listings (`ls ~`, `find ~ -name x`) run.

> What it may not do from `python -c`, it may not do through `py`, `ipython`, `pypy3` or a script that `uv run -` reads either. Such code can't start Erudition's own command line or its page (`from erudition.cli import main`, `ui.link_for(…)`): the `erudition` command is the way in. A script that only edits or prints such text runs.

> When git-guard itself can't load (a cut-off installation), the hook of a work account refuses every shell command and says to reinstall Erudition. The personal account's commands run, with a line on stderr.

**CLAUDE.md, Conventions (instead of "The exceptions are the account checks: …"):**

> - Hooks fail open: a hook problem goes to stderr and the session carries on. The exceptions are the account checks: `thread-filter` hides the answer when it fails (Claude Code would show it whole), and `git-guard` refuses a work account's command it can't judge, also when its own code doesn't load.

**CLAUDE.md, Conventions (new):**

> - The search of a commit for tokens (`hook_guard._token_guard`) runs git in a repo nobody trusts: through `hook_guard._git`, which starts no filter, diff program or file monitor of the repo and writes nothing. No text of a commit goes into a message or an error; a test that makes a token builds it at run time, and its fixture fails when the token is printed.
> - `_only_prints` in `guard.py` allows by a list of what is known to be harmless. A program, an option or a word of awk joins that list only with a row in `tests/test_guard_reads.py` that shows what it can't do.
