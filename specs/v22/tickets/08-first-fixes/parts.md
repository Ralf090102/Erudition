# 08 first-fixes: the parts

The numbers are those of [backlog-list.md](../../backlog-list.md); what each fix rests on is in [backlog-judged.md](../../backlog-judged.md). A part's files are disjoint from every ticket and part that runs at the same time. In every part, `tests/` files of the same name go with the code, new ones are allowed, and `specs/v22/backlog-list.md` is changed by the coordinator only.

| Part | Fixes | May touch | Starts |
|---|---|---|---|
| A, notes and sessions | 21, 14, 15, 20 (the Daily's line break), 1, 9, 3, 27 | `erudition/denyrules.py`, `erudition/dailynote.py`, `erudition/memories.py`, `erudition/memory_sync.py`, `erudition/logline.py`, `erudition/search_index.py`, `erudition/server.py`, `erudition/transcript.py`, `erudition/sessions.py`, `erudition/commands.py`, `erudition/loadtree.py`, `erudition/ui_static/loadtree.js`, `scripts/corrections.py`, `scripts/transcript_grep.py`, `scripts/ui_checks/thread.py` | now |
| B, set-up and access | 10, 11, 12, 13, 22, 23, 17 | `erudition/bootstrap.py`, `erudition/doctor.py`, `erudition/access_cli.py`, `erudition/access_plan.py`, `erudition/manifest.py`, `erudition/interface.py`, `erudition/config.py`, `erudition/pins.py` | once 02 is merged |
| C, the guard | 7, 25 | `erudition/guard.py`, `erudition/shellread.py`, `erudition/psread.py` | once 01 is merged |
| E, a repair that repairs | 28 | `erudition/versions.py`, `erudition/upgrade.py`, `erudition/launcher/windows.py`, `erudition/doctor.py`, `erudition/bootstrap.py` (its sentence only), `erudition/hook_start.py` and `erudition/dailynote.py` (the byte order mark only), `README.md` | now |
| D, the page | rules 1 to 4 of the ticket; 2, 8, 4, 5, 6, 24, 20 (`health.js`), 19, 18 | named when it starts | once 06 and 07 are merged |

Rule 5 of the ticket (the count from 2027-01-01) is the coordinator's.

**Part A is in wave 1** (2026-12-25). Its critic broke 39 things, 35 of them seen by a test, and failed one of the eight: with fix 21 a clone named with a dot, in a personal repo that a link leads to, would have opened that repo to the account whose clone it is. It counts as little as before now. orchestrated · claude-opus-5-6 · 1 critic round · pass after the fix · 0 merge conflicts. A second reader found the same hole by a link that is named with a dot (4 of 55 layouts); closed too, and a third found no rule lost in 81 worlds.

**Part B is in wave 1** (2026-12-25). Its critic broke about forty things on Windows, all but four of them seen by a test, killed `bootstrap` at each of 22 steps and compared what an account may see with 0.24.1: nothing more. It failed fix 10: while the rename waited for a file that another program held, that program's save was lost and called done. Compared at every try now, as part A does for the vault's files, and each of the seven writes of `bootstrap` has a test that fails when it isn't. The critic of part E reads those lines. orchestrated · claude-opus-5-6 · 1 critic round · pass after the fix · 0 merge conflicts

**Part C is in wave 1** (2026-12-26). The coordinator put 80 ways to start Python on an access module and 11,104 commands that a work account ran to the guard before and after: the first version of fix 7 let 22 ways through that were refused before, so its rule was turned round: refused, unless every program in the command is known to take the name as text. Of the recorded commands none is newly refused, and 56 harmless ones run now. The first critic compared 1,491 forms with the real programs on Windows and failed fix 25 (a miscount on Windows, a path that `xargs` gives git, `for f do`); the second passed both and left two small gaps (what follows `esac |`, `log -pS word`), which the coordinator closed; the next critic of part E reads that commit, `28ba433b`.

## Added after the list

- **Fix 27:** `scripts/transcript_grep.py` has a fixed list of phrases. They come from the vault's own list of terms (`deny_terms` in the manifest) or from an option instead, and the script holds none.
- **Fix 10 has two halves.** A settings file that couldn't be read is no empty one: `bootstrap` says so and writes nothing. And the manifest is written only when it still is what was read (`write_atomic` takes `was=`).
- **Part B also** gets two tests that 02's critic missed, since it holds `bootstrap.py`: a hook that differs only in its `shell` counts as another form (`_is_as_written_here`), and the program is started with `exec`, past a shell function named `erudition`.
- **Fix 23** takes in `erudition.toml` as well: written with PowerShell's `-Encoding utf8`, it ends the server with a traceback, and `doctor` says "no vault found" (seen in v22/04's run on Windows).
- **Fix 21** takes in only dot folders that hold a `.git`, so that folders like `.claude` stay as they are.
- **Fix 25** closes three forms: `find <above the vault> … | xargs <reader>`, `find <above the vault> … -exec <reader>`, `git -C <vault> grep` and the other subcommands of git that print what files hold. Each is refused only when it can reach what the account may not read. The harmless neighbours (`find . … | xargs grep` in the account's own repo, `git -C <own repo> grep`) stay allowed and are rows in the test. Decided on 2026-12-25: a search from a folder above the vault that hands on files of a kind which a vault seldom has (`find ~/code -name '*.ts' | xargs wc -l`) is refused too, as `grep -r` there is; its sentence says how to leave the vault out. Asking the disk whether the vault holds such a file would tell the account which files there are. Of 11,104 commands that a work account ran in its sessions, none is refused by this fix.
- **Fix 7** loosens only text: a command that names an access module without starting Python on it passes. Whatever starts it, in any of the forms the tests hold today, stays refused.
- **Fix 23, what is left** (part E): `hook_start._hooks_out_of_date` is silent about old hooks in a settings file with a byte order mark, and `dailynote.read_json` takes such a file for an empty one.
- **Fix 19** takes in six tests of `tests/test_memory_mirror.py` that fail in parallel on a Windows PC whose git has no `core.longpaths`: xdist's folder names push their paths past 260 characters. They pass one after another, and on GitHub.
- **Fix 28** (found by PR #208's upgrade job on 2026-12-25): installing again can bring damage back. Where uv makes hard links (its way on a disk that can't clone, as on GitHub's Ubuntu), an installed file and the one in uv's cache are the same file, so one that is damaged in place (cut short, zeroed, edited) is damaged in the cache too. Measured on the Mac with uv 0.13.13 and 0.14.0, a line added to `hook_guard.py`, then the repair:

  | | a new folder from the same wheel, as `erudition upgrade` makes one | `uv tool install --force` | with `--reinstall` too | with `--no-cache` too |
  |---|---|---|---|---|
  | clones, both versions | healed | healed | healed | healed |
  | hard links, 0.13.13 | healed | still damaged | still damaged | healed |
  | hard links, 0.14.0 | still damaged | still damaged | still damaged | healed |

  uv 0.14 finds a wheel in its cache by what it holds, so the new path that `versions._install` gives it no longer keeps the cache out, as its docstring says. The upgrade compares the folder with the wheel, so it should refuse it each time rather than use it; nothing would then repair the install, and a work account's every command stays refused. The fix: a new folder that isn't like its wheel, or whose check fails, is made once more past the cache, and each sentence that names a repair names one that works. Shown with hard links and uv 0.14 through `erudition upgrade` itself, for a file of Erudition and for one of a dependency.
