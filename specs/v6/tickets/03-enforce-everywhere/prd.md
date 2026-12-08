# 03 enforce-everywhere

**Goal:** no code path reads or writes vault content for an account without `decide` allowing it, and a non-personal account writes only where it holds `write`.

## Behaviour

Call sites move from `Scope.readable/writable` and `ERUDITION_SCOPE` to `current_account` + `decide`:
- **MCP tools** (all 15): `read_note`, `list_notes`, `search_notes` filter or refuse by `read`; `write_note`, `append_to_note`, `str_replace_in_note` need `write`; `append_log_line` needs `log` on the project's zone; `list_pending`/`resolve_pending`/`recent_log` show only lines for projects the account can `log` or `read`; memory tools stay personal-only. Refusal text includes `Decision.rule`.
- **Hooks:** session-start brief built from readable zones only; Stop memory mirror only for the personal account; lint and its baseline per account (v5 behaviour, now keyed by account ID); renders (`CURRENT.md`, `Dashboard.md`, `Installed.md`) personal-only.
- **Digest:** a session's account comes from its transcript location; its Log lines go only to projects that account can `log`; others are dropped with a count on stderr.
- **Search index:** one index; results filtered by `decide(read)` per hit (as v5), never a second index.
- `scope_info` returns the account ID, its zones with actions, and deny entries.

## Non-goals

Provenance stamps (04). Repo-level checks (06).

## Edge cases

- A project note in `shared/kioku` with a `log` grant: `append_log_line("Kioku", …)` works for `tuncarp`.
- `list_notes("01-Projects")` for `tuncarp` with `shared/kioku` granted returns both Tuncarp and Kioku paths (v5's "contains" rule over all readable zones).
- Personal mode output identical to 0.6.5 on the canary snapshot.

## Files

**May touch:** `erudition/server.py`, `erudition/hooks.py`, `erudition/digest.py`, `erudition/pending.py`, `erudition/search_index.py`, `erudition/scope.py`, `erudition/memory_sync.py`, related tests.
**Must not touch:** `access.py` (except bug fixes logged as amendments), `guard.py`, `scope_cli.py`, `bootstrap.py`.

**Depends on:** 01, 02.
