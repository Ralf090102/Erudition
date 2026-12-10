# 05 smoke-run

The real digest from this checkout's entry point, on real repos, then the released package on the real vault.

## Steps

1. **Claude-runs (after 02 and 03 merge, before 04's release PR):** a temp vault with a manifest naming this machine's host key (`manifest.host_key()`) and a `projects_root` holding a clone of this repo plus one linked worktree with one unmerged commit by the clone's `user.email`. From a shell with `env -u CLAUDE_CONFIG_DIR ERUDITION_VAULT_PATH=<temp vault>`: `uv run erudition digest --backfill --dry-run` lists that project's line counting the worktree commit; the real run writes it and a `.erudition/git-counted/` file; remove the worktree, then force-delete its branch; a third run leaves the line's count and latest subject unchanged.
2. **Claude-runs (same shell, same vault):** seed three pending drafts, `uv run erudition pending approve <id>` and `pending discard <id>` on two of them (the edit path is covered by 03's tests, since the CLI has no edit), then `uv run erudition digest --stats` shows 1 approved, 1 discarded.
3. **User-checks (personal account, after 0.10.0 is installed):** `erudition digest --backfill --dry-run` on the real vault: today's lines for repos with worktree branches count their commits, and no line is reported lower than the one in the Daily. Then the real run.
4. **User-checks (personal account):** pin 0.10.0 in the vault manifest, `erudition upgrade` on the Mac and on the Windows machine; paste `erudition doctor --json` from each (Claude reads `failed`).

## May touch

`specs/board.md` (evidence), `specs/v9/plan.md`.

## Depends on

02, 03 (steps 1–2); 04's release (steps 3–4).
