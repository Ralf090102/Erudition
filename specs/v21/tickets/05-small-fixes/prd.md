# 05 small-fixes

Known faults with a known fix, one commit each.

## Behaviour

1. **Signing out keeps a held approval.** `settings.js`'s `signOut` waits for the drafts `drafts.js` holds as it does for captures (`allArrived`), then ends the key; after 5 s without an answer it says that a draft wasn't sent and signs out only when asked again.
2. **`redact` in linear time.** `_ASSIGN_RE` can't start inside a word. A line of 1 MB without a blank takes a few passes over the text; every existing case is masked as before.
3. **`log.js`** loses `storyPart` and what only it used.
4. **Setting records** (`contextsettings.py`): one that is older than 90 days and followed by a newer record for the same account, kind and key goes when the next record is written; the state each item is in never changes by it. Undo never claims a setting that the person made by hand: it leaves a record only when the state it goes back to was set here too, and it looks again after its own change, so that a writer beside it can't leave an item off without a record.
5. **A shared identity can be declared.** `[checks] shared_identity = ["<account>"]` in the machine manifest: `doctor --scope <account>` then reports the same email and login as `ok` ("shared with the personal account, as declared") and no longer warns; an account the manifest doesn't know is a manifest error. The check's ID stays.
6. **A repo can't lie about its origin.** `denyrules.origin_of` reads the URL without `include.path`, `includeIf.*` and `url.*.insteadOf` from the repo's own config; the person's global rewrites still apply as git applies them. Every judge of a repo by origin goes through it.
7. **`resolve_pending`** keeps the Daily's trailing newline when it empties a section at the file's end (the test that pinned the loss is turned).
8. **`bootstrap._toml_string`** escapes control characters.
9. **The share prescan names the files it couldn't read**, in the prompt and in `--yes`'s output.
10. **The ticket gate sorts `v11.1`** between `v11` and `v12`.
11. **A work account's MCP server takes no `erudition.toml` from the working folder**, as its hooks and the page do: a session can write that file. The personal account's still does. The README's resolution order says so (06).
12. **A work account's shell can't take another account's page by the plain ways.** git-guard refuses it `erudition ui` (also as `python -m erudition ui`) with `CLAUDE_CONFIG_DIR` unset or changed, and a command that opens the vault's `ui.json` or `ui-logins.json`: a word that is one of the two, placed as the guard places paths, or one that ends in `.erudition/` and its name and can't be placed. The folder that holds the two, named as a whole (`grep -r`, `cp -r`, `tar`), counts as opening them; its other files don't. A name that is partly a variable counts as every name it could be. A mention in a search pattern (`pytest -k` too), a commit message or a repo's file passes. `erudition ui` as itself works as before. This stops accidents; a script that hides it does get through, as the README says of every shell command.
13. **`redact` knows keys that begin with `sk_` or `rk_`**, judged by the shape of what follows, so that a snake_case name stays readable. It comes after every older rule: what was masked before is masked the same way, whole.
14. **A command split over lines is judged as the one command it is.** The guard joins a backslash and its line break before any rule looks, for both accounts and every rule: today the break gets a refused command through (found by 05's first review, in the released guard too).
15. **The guard judges any command it can be sent in under a second.** One that takes longer than the hook's time limit would run unjudged.
16. **A quoted value hides no git command.** `git -c user.name="T" commit` and `git -C "/some where/repo" push` are read as the shell reads them: today the quotes become blanks, the value is taken for the subcommand, and no rule on commits or pushes looks (found while building 05, in the released guard too).

## Non-goals

Anything not listed; the two sweep leftovers already fixed in 0.18.1 (the T3 watch's stderr line, a memory whose project can't be found).

## Files

**May touch:** `erudition/ui_static/settings.js`, `drafts.js`, `log.js`, `erudition/redact.py`, `erudition/contextsettings.py`, `erudition/doctor.py`, `erudition/manifest.py`, `erudition/denyrules.py`, `erudition/pending.py`, `erudition/bootstrap.py`, `erudition/access_cli.py` (the prescan's output), `erudition/gate.py`, `erudition/config.py`, `erudition/server.py`, `erudition/guard.py`, and the test files of each; `scripts/ui_checks/settings.py`, `views.py`.
**Must not touch:** `ui.py`, `upgrade.py`, `threadpage.py`, `sessions.py`, `home.py`, the other files of `ui_static/`.

## Depends on

Nothing. It shares no file with 01.
