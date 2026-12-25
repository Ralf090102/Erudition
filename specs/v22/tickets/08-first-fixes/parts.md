# 08 first-fixes: the parts

The numbers are those of [backlog-list.md](../../backlog-list.md); what each fix rests on is in [backlog-judged.md](../../backlog-judged.md). A part's files are disjoint from every ticket and part that runs at the same time. In every part, `tests/` files of the same name go with the code, new ones are allowed, and `specs/v22/backlog-list.md` is changed by the coordinator only.

| Part | Fixes | May touch | Starts |
|---|---|---|---|
| A, notes and sessions | 21, 14, 15, 20 (the Daily's line break), 1, 9, 3, 27 | `erudition/denyrules.py`, `erudition/dailynote.py`, `erudition/memories.py`, `erudition/memory_sync.py`, `erudition/logline.py`, `erudition/search_index.py`, `erudition/server.py`, `erudition/transcript.py`, `erudition/sessions.py`, `erudition/commands.py`, `erudition/loadtree.py`, `erudition/ui_static/loadtree.js`, `scripts/corrections.py`, `scripts/transcript_grep.py`, `scripts/ui_checks/thread.py` | now |
| B, set-up and access | 10, 11, 12, 13, 22, 23, 17 | `erudition/bootstrap.py`, `erudition/doctor.py`, `erudition/access_cli.py`, `erudition/access_plan.py`, `erudition/manifest.py`, `erudition/interface.py`, `erudition/config.py`, `erudition/pins.py` | once 02 is merged |
| C, the guard | 7, 25 | `erudition/guard.py`, `erudition/shellread.py`, `erudition/psread.py` | once 01 is merged |
| D, the page | rules 1 to 4 of the ticket; 2, 8, 4, 5, 6, 24, 20 (`health.js`), 19, 18 | named when it starts | once 06 and 07 are merged |

Rule 5 of the ticket (the count from 2027-01-01) is the coordinator's.

**Part A is in wave 1** (2026-12-25). Its critic broke 39 things, 35 of them seen by a test, and failed one of the eight: with fix 21 a clone named with a dot, in a personal repo that a link leads to, would have opened that repo to the account whose clone it is. It counts as little as before now. orchestrated · claude-opus-5-6 · 1 critic round · pass after the fix · 0 merge conflicts

## Added after the list

- **Fix 27:** `scripts/transcript_grep.py` has a fixed list of phrases. They come from the vault's own list of terms (`deny_terms` in the manifest) or from an option instead, and the script holds none.
- **Fix 10 has two halves.** A settings file that couldn't be read is no empty one: `bootstrap` says so and writes nothing. And the manifest is written only when it still is what was read (`write_atomic` takes `was=`).
- **Part B also** gets two tests that 02's critic missed, since it holds `bootstrap.py`: a hook that differs only in its `shell` counts as another form (`_is_as_written_here`), and the program is started with `exec`, past a shell function named `erudition`.
- **Fix 23** takes in `erudition.toml` as well: written with PowerShell's `-Encoding utf8`, it ends the server with a traceback, and `doctor` says "no vault found" (seen in v22/04's run on Windows).
- **Fix 21** takes in only dot folders that hold a `.git`, so that folders like `.claude` stay as they are.
- **Fix 25** closes three forms: `find <above the vault> … | xargs <reader>`, `find <above the vault> … -exec <reader>`, `git -C <vault> grep` and the other subcommands of git that print what files hold. Each is refused only when it can reach what the account may not read. The harmless neighbours (`find . … | xargs grep` in the account's own repo, `git -C <own repo> grep`) stay allowed and are rows in the test.
- **Fix 7** loosens only text: a command that names an access module without starting Python on it passes. Whatever starts it, in any of the forms the tests hold today, stays refused.
