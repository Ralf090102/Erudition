# 28 guard-reader: eval

## Checks

1. **Claude-runs. Never looser.** The released guard (`git show v0.20.0:erudition/guard.py` and `review.py`, loaded beside the new one by a script, not a test) and the new one judge the same commands for both accounts: every command of the guard's tests, every command and code span of the repo's docs, and 100,000 generated ones. Not one refused before passes now.
2. **Claude-runs. Bash is the judge.** Generated commands (quoting of each kind, nested one to three deep, line breaks of both kinds, `;` `&&` `||` `|`, heredocs, comments, substitutions) run in real bash with stand-ins for `git`, `gh` and `erudition` that only record their words, in a throwaway folder with a temp home. Whenever bash ran a stand-in with a guarded call, the guard had refused the command for the work account. At least 5,000, spread over what 2 of the prd names, in about a minute; the seed is printed.
3. **Claude-runs. What two reviews found,** as rows of the test tables, each seen failing on the base first: a split command, a quoted `-c` value and `-C` path, quotes nested in `bash -c`, a spliced variable, tmux, a quoted heredoc whose last line ends in a backslash, a comment that ends in one, `\r\n` after a backslash, `uvx … access`, `python …/__main__.py access`, `cd` after `||`, the page's files by loop, glob, glued option, `find -name`, folder and link, and the seven breaks the second review saw no test catch.
4. **Claude-runs. Time,** of the whole hook with real repos in a temp folder: 64 folder changes with 3,000 names; one long `cd` with thousands of page names; thousands of commits, and of pushes, in one command; 60 KB of one word; 60 KB of nested quotes. Each judged or refused within the pace-scaled second.
5. **Claude-runs. Ordinary work passes.** The commands this work account ran on this Mac in the last 14 days, read from its own transcripts and judged by both guards: at most 1 in 200 is newly refused, and each kind of new refusal is meant. Only counts and kinds are written down. A table of 40 ordinary nested commands (`bash -lc 'cd x && git status'`, a commit message with quotes, `python - <<'E'` that writes about git, `pytest -k "erudition ui"`) passes.
6. **Claude-runs.** 4 of the prd: 20 forms that can't be read are refused for the work account with the reason and the way out, and run for the personal one.
7. **Claude-runs.** 7 of the prd: eight ways to read the vault as a whole are refused; `cd`, `git -C` and `erudition …` on it pass.
8. The line count of the three files against `main`.

## What a review judges

A fail is: something the released guard refuses that now passes; a command slower than 5 allows; a form that 2, 4, 6 or 7 name and that passes; a crash that lets a work account's command run; or a table that doesn't fail when its rule is broken. Another way past it, of the kind the non-goals name or as rare, goes into the backlog and isn't a fail.

## Done when

1 to 8 pass.
