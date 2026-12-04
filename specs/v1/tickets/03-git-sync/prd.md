# 03 Git sync

## Behaviour
Runs only when the manifest has `[git_sync] enabled = true` and the vault is a git repo.

**SessionStart** (before the note is injected):
1. If any tracked file contains conflict markers (`git grep -l -E` for `^<<<<<<< `, `^=======$`, `^>>>>>>> `), skip syncing and inject `⚠️ Conflict markers in <files>: git sync skipped`.
2. `git fetch` (timeout 10 s). If it fails (offline, auth), inject `⚠️ git fetch failed: <reason>` and continue.
3. If behind upstream: `git pull --no-rebase` (timeout 20 s). On a conflict, `git merge --abort` and inject `⚠️ Pull conflicted and was aborted; resolve by hand`. On success, inject one quiet line: `Pulled <N> commits`.

**Stop** (after the memory sync):
1. Conflict-marker check as above → skip with a stderr warning.
2. `git add -A`; if nothing is staged, exit quietly.
3. Commit with message `erudition: stop <YYYY-MM-DD HH:MM:SS>` (local time). On `index.lock` errors, retry up to 3 times, 0.5 s apart.
4. Push to upstream (timeout 20 s); a failure is a stderr warning only.

Everything fails open (stderr, then continue) and relies on the vault's own `.gitattributes` (union merge on `Daily/**`).

## Non-goals
No rebase, no stash, no automatic conflict resolution, no push at SessionStart, no syncing of non-vault projects.

## Files
May touch: `erudition/git_utils.py`, `erudition/hooks.py`, new `tests/test_git_sync.py`.
Must not touch: `commit_write` and the `auto_commit` path.
