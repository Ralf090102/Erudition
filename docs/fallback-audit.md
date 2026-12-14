# Fallback audit: decision record

Verdicts from `/fallback-audit` runs. A later run skips a site listed here unless the code around it has changed since the date. Line numbers are as of the commit named in each run.

Verdicts: **remove** (the substitute goes, the failure surfaces), **make loud** (the degradation stays, a signal is added), **narrow** (the catch shrinks to the failure it was written for), **keep** (intended and observable).

Confidence: *measured* (a check was run), *inferred* (read from the code), *not verified*.

## Run 1: the hook entry point (2026-12-12, at 5a35ca2)

Scope: `erudition/hooks.py`, `erudition/gate.py`, `erudition/guard.py`, and the `erudition/git_utils.py` functions the hooks call. The user left every verdict to the auditor, so the three sites first reported as owner questions carry the auditor's ruling and are marked so.

### Open: a fix is owed

| # | Site | What is masked | Verdict | Fix | Confidence |
|---|---|---|---|---|---|
| 1 | `git_utils.py:131-133`, `:147-148`; `hooks.py:223-230`, `:897-908` | The Stop scan for unsafe automated Daily lines returns "no problems" when `git status` or `git diff` fails, when it raises, and (scoped) when the lint failed first; the commit and push go ahead | Remove | A scan that can't run holds the commit and says so in `systemMessage`, as a hit does. Read both return codes | Measured: `unsafe_daily_lines` on a folder where `git status` fails returns `[]` |
| 2 | `hooks.py:125-130`, `:1055-1058`; `guard.py:62-65` | The git guard allows with empty stderr when stdin is unparseable or holds no `command`. A change in Claude Code's hook payload would switch off both guards unseen | Make loud | A Bash PreToolUse call with no readable command prints a line; for a non-personal account it blocks | Measured: a force push as broken JSON, and under a renamed key, both exit 0 with empty stderr |
| 3 | `hooks.py:939-941` | A scoped Stop reads "no upstream" as "access files unchanged", against its own docstring (git can't tell means changed) | Remove (auditor's ruling) | No upstream returns `True`: the scoped Stop holds the commit for the personal account | Inferred; no test covers the branch |
| 4 | `access.py:1084-1107`, reached from `hooks.py:1076-1080`, `:1209-1214` | With an unreadable lock no work folder is known, so the transcript path names nobody and an unset `CLAUDE_CONFIG_DIR` means personal | Narrow | With a lock problem and a transcript outside the personal folder, the account is foreign | Inferred |
| 5 | `hooks.py:183-191` | The memory mirror's refusal check catches every exception from the manifest load and skips a problem lock silently, then judges the target against a partial folder list | Narrow (auditor's ruling) | Catch `ManifestError` only. When neither the manifest nor the lock can be read, refuse the mirror with the existing `sync refused` message | Inferred |
| 7 | `hooks.py:104-109`, `:217-218`, `:237-238`, `:261-262`, `:321-322`, `:1299-1300` | A personal Stop reports memory-sync, manifest, commit, push, lint and dashboard failures on stderr only. The scoped Stop already uses `systemMessage` for sync status | Make loud | First confirm that Claude Code hides a hook's stderr at exit 0. If it does, put these in `systemMessage` | Not verified |
| 8 | `git_utils.py:110` | `git grep` exits 1 for no match and higher for an error; both become "no conflicted files" and the sync proceeds | Narrow | Exit 1 means none; any higher code skips the sync with a warning | Inferred |
| 9 | `hooks.py:69-72` | Any `OSError` on the session-start note yields an empty envelope, a permission error included | Narrow | Catch `FileNotFoundError`; other errors reach the hook's own failure line | Inferred |
| 10 | `gate.py:76-80` | An unreadable `plan.md` is dropped from the list, so an older `done` version can become the latest | Narrow | Give it the status `unknown`, which the gate already treats as not open | Inferred |
| 11 | `hooks.py:466-469` | An unreadable Daily counts as an empty Log and earns a nudge | Narrow | Catch `FileNotFoundError` | Inferred |
| 12 | `hooks.py:986-990` | When no vault is found, a scoped hook's full error is recorded nowhere | Make loud | Print the exception's type and the lookup failure to stderr | Inferred |
| 13 | `hooks.py:394-396`, `:965-967` | A SessionEnd with no `session_id` returns without a word | Make loud (auditor's ruling) | Keep the skip, add one stderr line; the next backfill still picks the session up | Inferred |

Each fix lands test-first: a test that triggers the named failure and asserts the new signal.

### Settled: keep

| Site | Failure handled | Where it surfaces |
|---|---|---|
| `hooks.py:1048-1052`, `:1186-1191` | The destructive-command check or a PreToolUse hook crashes; the tool call is allowed | stderr line "failed (allowing)". Repo policy: hooks fail open. Owed: a test that makes `guard.check` raise and asserts exit 0 and the line |
| `hooks.py:1059-1062` | The account check crashes; the command is blocked | The block message, and the refusal log |
| `hooks.py:623-628` | The doctor cache can't be read | Fixed stderr line (tested) |
| `gate.py:100-101` | No `projects_root` for this host; nothing is gated | Documented; session start warns on an unknown host (`hooks.py:350-353`) |
| `hooks.py:271-303` | CURRENT, Dashboard or Installed render fails | A ⚠️ line in the session context |
| `hooks.py:412-431` | Digest backfill or nudges fail at session start | A ⚠️ line in the session context |
| `hooks.py:653-659` | The scoped brief fails | Refusal log, and a header-only brief |
| `hooks.py:1136-1140`, `:1154-1160` | CLAUDE.md or deny-rule refresh fails | Refusal log (scoped), stderr (personal; see 7) |
| `hooks.py:859-862` | The repo has no readable board | The brief omits the ticket line |
| `hooks.py:1004-1007`, `:1261-1263` | The ticket gate is off for a scoped or refused account | Documented in the module docstring |
| `git_utils.py:78-90`, `:218-226` | Another git process holds a lock or commits first | Bounded retry matched on git's lock messages; any other failure returns a warning |
| `git_utils.py:253-254` | No upstream at session start | Quiet by design (tested for Stop) |

### Not a fallback, noted for cleanup

`hooks.py:885-886`: `scope_skips_mirror(scope)` is always true inside `_scope_stop`, so the branch never runs.

### Not yet audited

`upgrade.py`, `access_cli.py`, `doctor.py`, `bootstrap.py`, `server.py` and the rest of `erudition/`. One run per entry point.

## Candidate review rule

Run 1 found the same shape four times (sites 1, 3, 8 and the lock half of 5): a check that returns its "nothing found" value when the command behind it failed. If a second run finds it again, propose it as a `/code-review` rule: a function that answers a safety question must not return the safe answer from an error path.
