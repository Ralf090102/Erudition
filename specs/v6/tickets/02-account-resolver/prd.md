# 02 account-resolver

**Goal:** every process (MCP server, each hook, every CLI command) learns which account it runs under from one resolver, and a non-personal account runs on an access table the personal account approved on this machine.

## Behaviour

- `access.current_account(manifest, vault, transcript_path=None) -> Account(id, kind)` replaces `scope.account_of`: the account whose `config_dir` equals `CLAUDE_CONFIG_DIR` or holds the transcript; else `personal` when `CLAUDE_CONFIG_DIR` is unset or equals the personal account's `config_dir` (declarable now, which fixes the 0.6.5 "custom personal config counts as foreign" gap); else `foreign`.
- `ERUDITION_SCOPE` and `--scope` may only **narrow**: the personal account may run as a named account (for tests and `access show`); a non-personal account may name only itself; anything else refuses with the 0.6.5 message shape. The MCP server stops trusting `ERUDITION_SCOPE` alone (backlog item).
- **Approved snapshot.** `access.approve(manifest, personal_config_dir)` writes `canonical(table)` to `<personal config_dir>/erudition/access-approved.toml` with the date and host. A non-personal account loads its grants from that snapshot, never from the live manifest. With no snapshot, it refuses every vault access with "access not approved on this machine: run `erudition access approve` from the personal account". When the live table differs from the snapshot, it keeps using the snapshot and `doctor` and the personal session-start say so.
- The personal account always reads the live manifest.
- `foreign` accounts get nothing, as in 0.6.5.

## Non-goals

Signing the snapshot; syncing it between machines.

## Data and state

One file per machine in the personal config folder. Bootstrap (05) writes it on first setup.

## Edge cases

- `CLAUDE_CONFIG_DIR` with a trailing slash, `~`, a different case on Windows/macOS: same folder.
- The snapshot is unreadable or from a newer `schema`: refuse, same message.
- The personal config folder can't be found from a work process (HOME differs): refuse, message names the path tried.

## Files

**May touch:** `erudition/access.py`, `erudition/scope.py`, `erudition/config.py`, `tests/test_access_account.py`, `tests/conftest.py`.
**Must not touch:** `server.py`, `hooks.py` beyond the import swap of `account_of` (03 does the call sites), `digest.py`, `guard.py`.

**Depends on:** 01.
