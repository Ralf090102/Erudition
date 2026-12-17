# 03 account-page

`erudition ui` runs from any approved account, and its page holds what that account may see.

## Behaviour

1. **Who may run it:** the personal account and every account in the approved lock. A foreign config folder is refused with the sentence other commands use, exit 1; so is a non-personal account when the lock can't be trusted. The personal account still gets its page then, since that page shows the fix. It leaves `cli.main`'s personal-only list.
2. **One server per vault,** as today, whoever starts it. `POST /control/login-link` takes `{"account": <id>}`, the account of the process that asks. The token, and the key it gives, belong to that account. A request without `account` is refused, and the answer names the account; the client takes no link whose answer names another.
3. **Every request** builds its `AccountView` from the approved lock as it is at that moment. An account that has lost its place in the lock gets 403 with reason `access`, and the page says "This account no longer has access." instead of the banner.
4. **The personal page** is unchanged, byte for byte, for the same vault and clock.
5. **An account's page**, same panels and order:

| Panel | Holds |
|---|---|
| Needs you | drafts of projects it may log to (`pending.scope_lines`); the blocked projects it may read; its own failed checks on each machine, by name, with the fixed sentence of Health and no detail, fix or command. No access change, no quiet machines. |
| Activity | Log lines of the projects `recent_log` shows it. Commit counts and "new" marks over those only. |
| Health | its own doctor results per machine, by check name and status; its own lint counts. No detail or fix text: the fixed sentence "Run `erudition doctor --scope <account>` from the personal account." |
| Access | its own zones and grants. Not the other accounts, not the pending change. |
| Projects | the project notes it may read. |

6. **Links to notes** appear only for notes the account may read. A Daily isn't one, so days and Log lines have no link.
7. **Errors:** everything an account's login can be sent is a fixed sentence, with no path and no exception text: each panel's "couldn't read", a draft's `failed` reason, git `warnings`, and the catch-all 500. The detail goes to the refusal log, as `hooks._scoped_error` does. Not to stderr: when a work agent started the server, that is its own shell's output.
8. **Drafts:** `/api/drafts` accepts only ids the account's list holds, and passes the account on, so an edit carries its tag as `resolve_pending` does over MCP. An id it may not touch is answered exactly as one that doesn't exist, and is written to the refusal log as over MCP. The rule is `server._scoped_review`, moved into `pending.py` and called from both.
9. **"New since your last visit"** is kept per account, in its own file under `.erudition/`.
10. **The header** of an account's page says which account it is, e.g. `tuncarp's view`. The personal page says nothing extra.
11. **Doctor in the background** is started by personal pages only. Its process drops `CLAUDE_CONFIG_DIR` and `ERUDITION_*`, or a server a work shell started would run it as that account and be refused. Refresh on an account's page rereads.

## Non-goals

Running fixes, a thread page, new panels, a picker to view as another account.

## Data, state, persistence

`ui.json` keeps its form. `ui-seen.json` stays the personal record; another account's is `ui-seen-<account>.json`.

## UI states

- An account with no project: "Nothing yet." in each panel, as an empty vault shows today.
- A long account name wraps.

## Edge cases

- A work agent starts the server and its session ends: the server stops when its process does, and open pages show the banner. `erudition ui` run in the background survives as any background command does.
- A personal and a work tab at once: each sees its own.
- A project in two accounts' zones: both see its lines, with the account tag on each, as `recent_log` does.
- The lock changes while a page is open: the next request follows it.
- `read` without `log` on a zone: the project shows, its drafts don't.
- Log text that names a personal project in prose: shown if the line belongs to an allowed project, as over MCP.

## Files

**May touch:** `erudition/ui.py`, `erudition/home.py`, `erudition/cli.py`, `erudition/ui_static/*`, `erudition/pending.py`, `erudition/server.py` (only to move `_scoped_review`), `scripts/make_snapshot.py` (the canary's world), `tests/test_home.py`, `tests/test_ui_*.py`, `tests/ui_world.py`, `tests/test_canary_v6.py`, `tests/test_cli*.py`, `scripts/ui_check.py`.

**Must not touch:** `access.py`'s rules, the MCP tools' docstrings and answers.

## Depends on

02.
