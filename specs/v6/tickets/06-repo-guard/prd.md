# 06 repo-guard

**Goal:** a non-personal account commits and pushes only in code repos its zones list, its sessions in shared repos are logged with its account, and the user can see which git identity each account would push with.

## Behaviour

- `erudition hook git-guard` (PreToolUse, Bash) learns the account (02). For a non-personal account, a `git commit` or `git push` whose working repo (cwd, or `-C <path>`) is a folder under `projects_root` not in a zone the account can `write` is blocked with a message naming the repo and the zone it would need. Repos outside `projects_root` (the employer's own clones elsewhere) are not judged. The existing destructive-command rules are unchanged for every account.
- `bootstrap --scope <account>` installs git-guard in that account's settings if missing.
- Digest: a session in a repo of a `shared/*` zone, from a non-personal account, logs to that repo's project with the account tag (04), only with `log` on the zone.
- `doctor --scope <account>` prints the git identity (`user.email`, credential helper, `gh auth status` account) a session under that config would use, and warns when it equals the personal identity. It does not change it.

## Non-goals

Creating separate GitHub identities or tokens; blocking `git` reads; judging repos outside `projects_root`.

## Edge cases

- `cd ../Kioku && git push`: the guard resolves the effective working directory per command segment as it already does for `-C`; when it can't, it blocks for non-personal accounts with "can't tell which repo".
- A nested repo path (`Tuncarp-Playground/packages/x`): judged by the top-level folder under `projects_root`.

## Files

**May touch:** `erudition/guard.py`, `erudition/digest.py` (repo-to-account mapping only), `erudition/doctor.py` (identity section only), `erudition/bootstrap.py` (guard install only), tests.
**Must not touch:** `server.py`, `access.py`, `scope_cli.py`, `access_cli.py`.

**Depends on:** 01, 02, 04, 05 (both touch `bootstrap.py` and `doctor.py`, so 06 builds after 05).
