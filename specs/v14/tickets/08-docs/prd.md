# 08 docs

## Behaviour

1. **README:** the home screen for every account, what each sees, a login per tab, and opening it inside T3 Code; "What it protects against, and what it doesn't" rewritten with one table (notes, repos, transcripts, threads, the page, the shell) that says blocked or not for each; the `reach` check; how to add another company, start to finish, with a made-up name.
2. **The known limits, in the README:** shell commands; a person opening the personal page in a work thread; a thread switched from one account to another, whose history T3 Code hands over itself; replies that quote a note; thread titles; images attached in other threads; scheduled tasks' prompts; other providers than Claude Code; a shell without `CLAUDE_CONFIG_DIR` counting as personal; and the filter not running if Claude Code can't start the hook.
3. **WHY:** why one set of rules serves the tools, the page and the threads; why this hook fails closed.
4. **The repo's CLAUDE.md:** the fail-closed exception; new places that show vault data ask `AccountView`, and join the canary.
5. **Upgrade note:** after upgrading, `erudition bootstrap --yes --scope <account>` from the personal account adds the new hook, and that the work session says so until it is done.
6. The README's status line gains 0.14.0.

## Non-goals

A new screenshot: the look doesn't change.

## Files

**May touch:** `README.md`, `WHY.md`, `CLAUDE.md`, `tests/test_readme_examples.py`.

## Depends on

02 to 07.
