# 03 enforce-everywhere

**Goal:** no code path reads or writes vault content for an account without `decide` allowing it; a non-personal account writes only where it holds `write`; refusals tell it nothing about the other side and are logged for the user.

## Behaviour

Call sites move from `Scope.readable/writable` and `ERUDITION_SCOPE` to `current_account` + the account's table (lock for non-personal, 02) + `decide`:
- **MCP tools** (all 15): `read_note`, `list_notes`, `search_notes` filter or refuse by `read`; `write_note`, `append_to_note`, `str_replace_in_note` need `write`; `append_log_line` needs `log` on the project's zone; `list_pending`, `resolve_pending`, `recent_log` show only projects the account can `log`; memory tools stay personal-only. The server checks the lock's mtime on every call (02).
- **Refusal text (Q20):** a non-personal account sees only `tundra has no grant for this path` (or `… to write this path`, `… to log to this project`). No zone name, no rule, no hint whether the path exists. The personal account sees the full rule.
- **Refusal log (Q18):** every refusal for any account appends one JSON line to `.erudition/access-refusals.jsonl`: `{ts, account, action, path, zone, rule, surface}` (`surface` = tool or hook name). When the file passes 1 MB it is rewritten keeping the newest half. Written under the vault writer lock; a write failure never blocks the refusal itself. The log is per machine (`.erudition/` is untracked) and out of reach of non-personal accounts (hard deny, 01; the vault Read/Edit deny, v5).
- **Hooks:** session-start brief from readable zones only; Stop memory mirror only for the personal account; lint and its baseline per account ID; renders (`CURRENT.md`, `Dashboard.md`, `Installed.md`) personal-only. **A non-personal Stop hook does not commit or push while `System/machines.toml` or `System/access.lock` has uncommitted changes**; it prints the fixed status `stop: access files changed outside the personal account; not committed` and leaves the tree for the personal account to review.
- **Digest:** a session's account comes from its transcript location; its Log lines go only to projects that account can `log`; the rest are dropped with a count on stderr.
- **Search index:** one index; each hit filtered by `decide(read)`.
- `scope_info` returns the account ID, its zones with actions, and the **number** of deny entries (never their paths, Q20).

## Non-goals

Provenance stamps (04); repo checks and deny-rule generation (06); showing refusal counts (05).

## Edge cases

- `append_log_line("Kestrel", …)` from tundra with `log` on `shared/kestrel`: written. `append_log_line("Fitness", …)` and `append_log_line("NoSuchProject", …)` from tundra return the same refusal (`decide_log`, 01); the 0.6.5 "written with a warning" path for unknown names stays for the personal account only.
- `list_notes("01-Projects")` for tundra with `shared/kestrel` granted returns Tundra and Kestrel paths only.
- Lock missing: every tool refuses with 02's message, and the refusal log records `rule = "lock: missing"`.
- Personal mode: byte-identical output to 0.6.5 on the personal and canary snapshots, except no refusals exist to log.

## Files

**May touch:** `erudition/server.py`, `erudition/hooks.py`, `erudition/digest.py`, `erudition/pending.py`, `erudition/search_index.py`, `erudition/scope.py`, `erudition/memory_sync.py`, new `erudition/refusals.py`, related tests.
**Must not touch:** `access.py` (bug fixes as amendments only), `guard.py`, `scope_cli.py`, `bootstrap.py`.

**Depends on:** 01, 02.

## Clarifications (build, 2026-12-08)

- Refusal texts for a non-personal account are fixed per action: `Refused: <account> has no grant for this path.` (read), `… to write this path.` (write), `… to log to this project.` (log), `… for memory tools.`. Missing paths, denied paths and `.erudition/` give the read text. The zone and rule go to the refusal log only.
- A session narrowed from personal to tundra sees the same own-side texts.
- The refusal log is `.erudition/access-refusals.jsonl` (`erudition/refusals.py`): one JSON line `{ts, account, action, path, zone, rule, surface}`, appended under the vault lock; past 1 MB it keeps the newest half. A write failure goes to stderr and never blocks the tool.
- A lock problem refuses with 02's message and logs `rule = "lock: <kind>"`.
- A scoped Stop does not commit when `System/machines.toml` or `System/access.lock` has uncommitted changes (`git status --porcelain` on those two paths, or a git error) and shows `stop: access files changed outside the personal account; not committed`. A personal Stop commits them as before.
- `AccountView` (in `scope.py`) replaces `Scope` for the server, hooks and digest; `Scope` remains only for `scope_cli.py`/`bootstrap.py`/`doctor.py`, which 05 moves over.
- From the PR #53 review:
  - Refusal-log entries are ASCII JSON, and `path`/`rule` are cut to 1024 characters. Trimming always keeps the newest line, and a torn last line is closed before the next append.
  - A scoped Stop lints only paths the account may read, so denied subfolders never show up in its findings (`lint.stop_check(visible=…)`).
  - The access-file hold also covers local commits not yet upstream (`git diff @{upstream}...HEAD`). A manifest outside the vault isn't checked.
  - Non-personal project names match case-insensitively everywhere, the same as `decide_log`. Log lines are written under the note's own name.
  - Hook refusals (`_active_scope`, `_load_scope`) and unknown pending ids are logged, with surface set to the hook or tool name.
  - The digest takes the account from `--transcript`'s folder.
  - Declined: a personal setup whose `CLAUDE_CONFIG_DIR` is not `~/.claude` and that has no lock is refused rather than treated as personal. This is the fail-closed identity from 02, plus plan Decisions "no v5 fallback". A custom personal folder is recorded in the lock at the first approve (05).

### Amendment from 07 (2026-12-09)

- A manifest or interface error never reaches a non-personal account: the server's Log tools say `access.CONFIG_ERROR` and the scoped hooks print it to stderr. The error text quotes the live manifest (zone names, note paths). The personal account still sees the error itself. A scoped hook's other failures print only the exception type. Found by the v6 canary (`test_an_invalid_live_manifest_shows_the_account_no_zone`).
- From the PR #57 review: scoped hooks print no raw git-sync warnings, held Daily lines or handled error text to stderr (v5 sent the raw text there). The full error goes to the refusal log. `erudition bootstrap|doctor|lint|pending` refuse a non-personal account. A scoped deny-rule refresh prints only the account's own change count (06's code).
