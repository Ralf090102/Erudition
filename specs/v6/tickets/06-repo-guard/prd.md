# 06 repo-guard

**Goal:** a non-personal account commits and pushes only in repos its zones claim, its tools can't open personal repos, its shell can't edit the access files, its shared-repo sessions are logged with its account, and the user can see which git identity each account pushes with.

## Behaviour

- **Spike first (environment fact for Q21):** does Claude Code apply a `permissions.deny` change in `settings.json` to a running session, or only at the next start? Record the answer and the Claude Code version in Amendments. If only at start: a newly approved lock reaches a work account's repo Read/Edit rules from its **next** session (no hook runs before Claude Code loads settings); 10's checks wait for that.
- **git-guard (PreToolUse, Bash)** learns the account from the hook input's `transcript_path` (02), which a shell can't unset. For a non-personal account:
  - a `git commit` or `git push` whose working repo (cwd per command segment, or `-C <path>`) has `repo_zone` = `personal`, or a zone the account can't `write`, is blocked: `tuncarp can't commit to <repo>: it is not in a zone tuncarp can write`;
  - a working repo the guard can't resolve (`cd "$X" && git push`) is blocked: `can't tell which repo`;
  - `repo_zone` = None (someone else's repo, not claimed): not judged;
  - any command naming `machines.toml` or `access.lock` (Q10) is blocked;
  - any command running `erudition access approve|migrate|purge`, `erudition zone …` or `erudition scope add` is blocked (a work shell could otherwise edit and approve its own grants with `CLAUDE_CONFIG_DIR` unset);
  - `git remote add|set-url|rename|remove` and `git config` writes to `remote.*` are blocked (rewriting a personal repo's origin to the Tuncarp org would move it into the professional zone);
  - with a lock problem, every `commit`/`push` under `projects_root` is blocked with 02's message.
  The destructive-command rules are unchanged for every account.
- **Fail closed for repo checks:** today `_run_pre_tool_use` allows on any exception (`hooks.py`, "a broken guard must never stop work"). For a non-personal or unresolvable account, an exception in the account, lock or `repo_zone` path exits 2 with `git-guard couldn't check this command`. The destructive-pattern path stays fail-open.
- **Deny rules (Q17, Q21):** 06 fills in `denyrules.regenerate(vault, table, lock_sha, host) -> list[Change]` (signature from 05). For each non-personal account with a config folder on this host it computes `Read(//<path>/**)` and `Edit(//<path>/**)` for the vault (as v5) and for every repo folder under that host's `projects_root` whose `repo_zone` is `personal` or a zone the account can't `read`, and rewrites only the entries Erudition owns in that config's `settings.json`, leaving every other rule alone.
  - **Ownership record** lives in the vault at `.erudition/deny-<account>.json` (out of the work model's reach, hard deny), never in the work config folder. A rule already present in `settings.json` with the same text before Erudition first wrote it is never claimed, so a user rule is never removed.
  - **Write safety:** under the vault writer lock, temp file + replace, retrying the replace on Windows `PermissionError` (up to 5 × 100 ms).
  - **When it runs:** a fingerprint = sha256 of (lock sha + sorted `(folder, normalised origin)` pairs under `projects_root`) is stored with the record; `regenerate` is a no-op when it matches. Called by `access approve` (05), `bootstrap --scope`, and the SessionStart (after its pull), Stop and SessionEnd hooks of either account. Never on git-guard calls: git-guard judges repos live. A hook never uses the live manifest.
- **Bootstrap and doctor:** `bootstrap.scope_settings` stops building `permissions.deny` itself and delegates to `denyrules.regenerate`; `doctor --scope` compares the settings against what `regenerate` would write. (git-guard is already installed by `bootstrap --scope` in 0.6.5.)
- **Digest:** a session in a repo claimed by a `shared/*` zone, from a non-personal account, logs to that repo's project with the account tag (04), only with `log` on the zone.
- **`doctor --scope <account>`** prints the git identity a session under that config would use (`git config user.email` in a granted repo, the credential helper, `gh auth status` with that config's env), and warns when the email or gh login equals the personal one. It changes nothing.

## Non-goals

Creating GitHub identities or tokens; blocking `git` reads; shell reads of personal repos (out of scope as in v5).

## Edge cases

- Nested path (`Tuncarp-Playground/packages/x`): judged by its top-level folder under `projects_root`.
- A personal repo moved into `shared/kioku` and approved: its deny entries disappear on the next hook run; git-guard allows commits.
- A repo cloned after the last approve: the fingerprint changes, so its deny entry appears at the next SessionStart, Stop or SessionEnd.
- A new Tuncarp repo before its remote is added (`git init` under `projects_root`): personal, so commits are blocked until the remote is added or a `repos` entry claims it (08 documents this).
- User-added deny rules in the work `settings.json` survive every regeneration.

## Files

**May touch:** `erudition/guard.py`, `erudition/denyrules.py` (body), `erudition/hooks.py` (git-guard account and fail-closed path, regenerate calls), `erudition/digest.py` (repo-to-account mapping only), `erudition/doctor.py` (identity and deny comparison), `erudition/bootstrap.py` (`scope_settings` delegation only), tests.
**Must not touch:** `server.py`, `access.py`, `scope_cli.py`.

**Depends on:** 01, 02, 04, 05.

## Clarifications (build, 2026-12-09)

- **Spike:** see plan.md Amendments (2026-12-09). Deny changes apply to a running session.
- **The guard's account.** `access.current_account` with the hook's `transcript_path` decides the account. Personal skips every new check. A foreign account (a config folder the lock doesn't record) is judged like an account with no grants. With a lock problem, the repo check reads `projects_root` from the live manifest only to know where to block. A hook takes no access rule from the live manifest.
- **Fail closed.** The destructive-pattern check keeps failing open. The account path runs after it, and any exception there blocks with `git-guard couldn't check this command (…)`. A personal session only fails closed if `current_account` itself raises.
- **Working repo.** `cd`/`pushd` segments move the cwd from the hook input's `cwd`.
  - `cd -` and a target holding `$` or a backtick make the repo unknown.
  - `git -C` with a variable, `--git-dir` and `--work-tree` make the repo unknown.
  - A relative `-C` without a known cwd makes the repo unknown.
  - An unknown repo blocks only `commit` and `push`.
- **What counts as a remote change.**
  - `git remote add|set-url|rename|remove|rm`.
  - `git config` with a `remote.*` key and a value or a write flag (`--add`, `--replace-all`, `--unset*`, `--rename-section`, `--remove-section`, or the `set`/`unset` verbs).
  - `git config -e`/`edit`.
  - `git -c remote.*=…` on any subcommand.
  - Reads (`--get`, `remote -v`) pass.
- **Access files.** Any command text naming `machines.toml` or `access.lock` is blocked, whatever the path. Blocked `erudition` subcommands are `access approve|migrate|purge`, `zone`, and `scope add`, including through `uv run` or `python -m`. `access show` and `doctor` pass.
- **Deny rules.**
  - `regenerate` loops over every non-personal account whose config folder exists on this host and skips a missing one.
  - It is a no-op only when the record's settings path and fingerprint match and every owned rule is still in the file, so a deleted rule or a recreated config folder is rewritten.
  - The live manifest's `[automation.projects]` is read only to find personal repos, so it can add a deny rule, never drop one.
  - `regenerate_account` (one settings file) is public for bootstrap, which passes its `--home`-resolved path.
- **Bootstrap.** `scope_settings` no longer puts `permissions.deny` in its generated block. It still drops v5's hand-written sub-vault rules. `step_scope_deny` then calls `regenerate_account` and reports `deny` on its own line. `doctor --scope` fails `deny` when a rule `deny_rules` wants is missing.
- **Digest.** When the allowlist maps no project and a non-personal account's session sits in a repo a `shared/*` zone claims, with `log` on that zone, the draft goes to the zone's project note named like the repo folder, else to its only project note, with the account tag.
- **Identity.**
  - `doctor --scope` reads `user.email` and `credential.helper` from the first repo under `projects_root` the account may write, else from the global config.
  - It runs `gh auth status` with the config folder's `settings.json` `env` and `CLAUDE_CONFIG_DIR`.
  - It warns (case-insensitive) when the email or the gh login equals the personal one, read with no `CLAUDE_CONFIG_DIR`.
- **Tests.** `tests/conftest.py` now gives every test a temp HOME (autouse). Lock fixtures name `~/.claude-work/.claude`, which exists on the dev machine, and `regenerate` writes into any config folder that exists.

### From the PR #56 review (2026-12-09)

- **Where git runs.** The guard follows only a plain `cd <path>` or `pushd <path>` that starts a segment. Any other directory change leaves the repo unknown, so a later commit or push is refused. That covers `cd` inside `sh -c` or a subshell, `cd --`, `-P` or `-L`, `builtin cd`, `popd` and `env -C`. So does a `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR`, `GIT_INDEX_FILE` or `GIT_CONFIG*` variable anywhere in the command, including through `export`. A `cd` after a `git` word in the same segment is git's argument (a commit message) and is ignored.
- **Redirects.** Keys under `remote*`, `url.*` (insteadOf, pushInsteadOf) and `include*` are blocked through `git -c`, `--config-env` and `git config` writes. `git config` skips the values of its value-taking options (`-f`, `--file`, `--blob`, `--type`, `--default`, `--comment`, `--value`, `--url`), so `git config -f .git/config remote.origin.url X` is a write, and `--get` with `-f` is still a read.
- **Deny rules.** The record also stores the wanted list. A run is a no-op only when every wanted rule is in the file, so a removed rule the user had before Erudition (never owned) is restored. The fingerprint also covers the live `[automation.projects]` map and the interface's projects folder. The rule list is deduplicated, for a vault that sits under `projects_root`. `regenerate` lists the repos and their origins once per run. An account whose settings or record can't be read is reported on stderr and skipped, so `access approve` and the other accounts carry on.
- **Identity.** `git config` runs with the account's env (its `settings.json` `env` plus `CLAUDE_CONFIG_DIR`, so `GIT_CONFIG_GLOBAL` counts), and `GIT_AUTHOR_EMAIL` wins over `user.email`. The gh login is the account marked `Active account: true` in a successful `gh auth status`; a failed status reads as not logged in.
