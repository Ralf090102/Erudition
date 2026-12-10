---
version: v6
status: done
build: sequential
signed_off: 2026-12-08
---

# v6: accounts, zones and grants

**Goal:** any Claude account (personal, an employer's seat, later a client's) reads and writes exactly the vault zones and code repos it is granted, every code path asks one access function, every non-personal write carries its account, and onboarding the next job or moving a project into the shared zone is a config edit, not a code change.

**Signed off 2026-12-08** (user): build sequential, branch per ticket (`v6/<ticket-slug>`), PRs into `main`; the 0.7.0 PyPI publish is the user's. Building from 2026-12-08 (the freeze was lifted, see Amendments). Grilled 2026-12-08 (Q1–Q25) and checked by one spec critic (below). Written from two LLM councils on 2026-12-08 (vault: `01-Projects/Erudition/Erudition-Decisions.md`).

**What changed since the v5 plan (user, 2026-12-08):**
- Tuncarp approved using the work seat for the user's own work, ownership of the output included, on one condition: nothing sketchy, nothing that harms the company's image.
- The user wants that seat used fully, for work that benefits both the user and Tuncarp, through a shared area both accounts can work in.
- Role names must survive a job switch: `personal`, `professional/<org>`, `shared`.
- The user keeps most personal repos out of the shared area (personal data). A project moves into it case by case, for example Kioku if Tuncarp ever wanted a Japanese study app.
- The user's position on concurrency: two accounts writing one project is a smaller problem than multi-agent orchestration on one account, which the per-vault lock already handles. Ticket 07 encodes that claim as a test instead of arguing it.

**User constraints (carried from v5, still firm):** one vault; guardrail level against accidental exposure (a shell read is accepted and out of scope); personal mode behaves exactly as 0.6.5 unless the manifest changes; generic for employers and freelance clients.

## Vocabulary

- **Account:** one Claude Code config folder (`~/.claude`, `~/.claude-work/.claude`). It is the principal: who is acting. Each has a stable ID (`personal`, `tuncarp`).
- **Zone:** a named set of vault paths and code repos, with a kind: `personal`, `professional` or `shared`. Its ID is `<kind>/<name>` (`professional/tuncarp`, `shared/reference`, `shared/kioku`) and never changes; a `label` is the display name. `personal` is implicit: every path no other zone claims. A path belongs to one zone at most.
- **Grant:** an account's permission on a zone: any of `read`, `write`, `log`. The personal account holds all three on every zone. Every other account holds only what the manifest lists.
- **Deny:** a path prefix an account may never touch, whatever its grants say.
- **Provenance:** the account ID stamped on what a non-personal account writes.
- **Lock:** `System/access.lock`, the approved copy of the access tables. Non-personal accounts run on it, never on the live manifest. Written only by `erudition access approve` from the personal account; synced to every machine by git.
- **Personal repo:** a code repo under `projects_root` that no zone claims and whose `origin` owner is one of the personal account's `github` logins, or that has no remote, or that maps to a personal note in `[automation.projects]`.

Accounts and zones are separate on purpose: a freelance client has a zone (`professional/<client>`) and no Claude seat, so their work runs on the personal account while the data stays exportable and purgeable as the client's.

## Manifest shape (target)

```toml
[access]
schema = 2

[accounts.personal]
config_dir = "~/.claude"                 # optional; this is the default
github = ["Ralf090102"]                  # repos owned by these logins are personal unless a zone claims them

[accounts.tuncarp]
config_dir = "~/.claude-work/.claude"
grants = [
  { zone = "professional/tuncarp", allow = ["read", "write", "log"] },
  { zone = "shared/reference",     allow = ["read"] },
]
deny = []
# skills, claude_md: as v5 [scopes] defaults and overrides

[zones."professional/tuncarp"]
label = "Tuncarp"
notes = ["01-Projects/Tuncarp", "00-Inbox/Tuncarp"]
remotes = ["github.com/Tuncarp/"]       # every clone of the org lands here
repos = []                               # folder names under projects_root, for one-offs

[zones."shared/reference"]
notes = ["Memory/writing.md", "Memory/working-style.md", "System/Note-Interface.md", "Templates"]

# Moving Kioku into the shared area later is config only, no file moves:
# [zones."shared/kioku"]
# notes = ["01-Projects/Kioku"]
# repos = ["Kioku"]
# and in [accounts.tuncarp].grants: { zone = "shared/kioku", allow = ["read", "write", "log"] }
```

A v5 `[scopes.<name>]` block keeps working until migrated: it is read as account `<name>`, zone `professional/<name>` and zone `shared/reference` (read). `erudition access migrate` rewrites it into the shape above; then `erudition access approve` writes `System/access.lock`.

**Repo claims:** a repo belongs to the zone that claims it. A claim by folder name (`repos`) beats a claim by remote prefix (`remotes`); two folder-name claims, or two remote prefixes matching one repo, are a validation error. Unclaimed repos are personal (see Vocabulary) or, when the owner is someone else, unjudged (v5 behaviour).

## In scope (by wave)

| Wave | Ticket | Why |
|---|---|---|
| 1 | 01 access-model | the schema, v5 compatibility, validation, and `decide(account, path, action)`: the one function every later ticket calls |
| 2 | 02 account-resolver | one resolver from the running account for the MCP server, hooks and CLI; an approved snapshot of the access tables so an account can't widen its own grants |
| 3 | 03 enforce-everywhere | every tool, hook, render, mirror, digest and index call goes through `decide`; write direction enforced |
| 4 | 04 provenance | non-personal writes stamp their account in the note; Log lines carry it |
| 5 | 05 access-cli | `access show/approve/migrate/export/purge`, `zone add/grant/revoke` with the pre-share scan, `scope add` writing v6 |
| 6 | 06 repo-guard | code repos in zones: the git-guard hook blocks commits and pushes to ungranted repos, the digest tags sessions, doctor shows each account's git identity (after 05: both touch `bootstrap.py` and `doctor.py`) |
| 7 | 07 canary-concurrency | per-account leak sweep, deny and tamper bites, and the two-account concurrency test |
| 8 | 08 readme-release | README "Access" section, 0.7.0 |
| 9 | 09 eru-cutover | migrate Eru's manifest, approve on both machines, Note-Interface and skill wording |
| 10 | 10 smoke-run | real sessions on both accounts and both machines, including a write to a shared zone |

## Non-goals

- Shell-level or adversarial isolation (separate OS user, sandbox). Unchanged from v5.
- Separate git credentials per account. 06 reports which identity an account would push with and blocks ungranted repos in the hook; issuing a second GitHub identity or token is the user's setup, documented in 08.
- Grant expiry, `account remove`/`scope remove`, hiding refused tools, SQL-side search filtering, the personal session-start brief (backlog).
- A session-start line about refusals (Q18): counts live in `access show` and `doctor`.
- A UI. The access tables are its data model (stable IDs, no rules in code, a JSON Schema export), and nothing more.
- Moving any personal project into a shared zone. v6 makes it a config edit; the user decides each one.
- Measuring seat usage. That lives outside Erudition.
- Sparse checkouts or worktrees as the boundary (rejected in the v6 backlog entry: they share `.git` and fight obsidian-git).

## Decisions (draft, from the councils)

- Accounts and zones are separate tables joined by grants. Beat: v5's scope that fuses account and data, which can't express a client with no seat or a project shared between two accounts.
- Kind names `personal`, `professional`, `shared`; a zone ID is `<kind>/<name>`. Beat: `employer/<org>` (can't name a client), `private/org/common` (a cold reader can't tell the relationship).
- Grants target zones only; fine-grained access is a finer zone. Deny targets paths. Beat: per-path grants, which multiply rules and make the effective-access view hard to read.
- Zones list paths; a note never moves folders to change zones. Beat: a `Shared/` folder, which would need link migrations and breaks a project's one-folder rule.
- `shared/*` zones are read-only to non-personal accounts unless a grant says `write`. Beat: a shared folder both accounts write by default.
- Provenance lives in the note content, not git metadata: obsidian-git and the Stop hook commit the whole tree under one git identity.
- Non-personal accounts run on `System/access.lock`, approved once from the personal account on any machine and synced by git (Q10). Beat: a per-machine snapshot outside the vault (an approve on every machine), and no approval step.
- A missing, unreadable or conflicted lock fails closed for non-personal accounts (Q22). The MCP server reloads the lock when its mtime changes, so a revoke reaches a running session on its next call (Q23).
- The SessionStart, Stop and SessionEnd hooks of either account regenerate a work config's Claude Code deny rules when the fingerprint (lock hash + the repos under `projects_root` and their origins) differs from the one recorded in `.erudition/` (Q21, 06).
- Provenance: `touched_by` only on notes outside the account's own professional zone; every non-personal Log line tagged `(source, account)` (Q8, Q9, Q14).
- `purge` reports by default; `--apply` removes Log lines and `touched_by` entries and never deletes notes (Q15).
- Refusals tell the work model only its own side ("tuncarp has no grant for this path"), never the zone or whether the path exists; the full rule goes to the refusal log (Q20).
- Additions from the grill: a refusal log (Q18) and a pre-share scan before anything joins a `shared/*` zone (Q19).
- From the spec critic (2026-12-08): account identities come from the lock, never the live manifest; a work shell can't run the access-changing CLI, edit the access files or rewrite a repo's `origin` (git-guard, account from `transcript_path`); git-guard's repo checks fail closed; a scoped Stop never commits a changed `access.lock` or `machines.toml`; every non-personal account is hard-denied `System/machines.toml`, `System/access.lock` and `.erudition/`. The lock hash detects edits; it does not prove authorship, which those rules protect.
- Repo folder names under `projects_root` are visible to the work account by design: the deny rules cover each repo's contents, not the listing of `~/GitHub`.
- Upgrade from 0.6.x has no v5 fallback: the work account refuses from installing 0.7.0 until the first `access approve` (09's order keeps it to minutes). Beat: running v5-shape manifests on the live `[scopes]` until the first approve, which keeps a second code path alive and runs a work account on an unapproved table.

## Grill record (2026-12-08, user answers)

- Q1 goal kept. Q2 all ten tickets kept. Q3 no backlog items pulled in. Q4 add the refusal log and the pre-share scan; grant expiry to the backlog. Q5 outside check: transcript grep, git-guard block, and a fresh-eyes probe session.
- Q6 `erudition access …` and `erudition zone …` families; `scope add` stays as the onboarding command, `scope show/export` aliases through 0.7.x. Q7 account ID stays `tuncarp`.
- Q8 Log tag `(source, account)`; personal lines unchanged. Q9 `touched_by` as a plain list. Q14 stamp only outside the account's own professional zone.
- Q10 approve once, synced: `System/access.lock` in the vault; git-guard blocks work-shell commands naming `machines.toml` or `access.lock`. Q11 personal keeps full access to every zone. Q12 `shared/reference` keeps all four entries. Q13 0.7.0, built from 2027-01-02, published by the user.
- Q15 purge: report, `--apply` removes lines and stamps, never notes. Q16 repos by remote owner plus folder names. Q17 Read/Edit deny rules for every personal repo in the work config. Q18 refusal log: `.erudition/access-refusals.jsonl`, 1 MB cap, counts in `access show`/`doctor`, nothing at session start. Q19 pre-share scan as proposed, exit 1 on hits without `--yes`. Q20 refusals name only the account's own side.
- Q21 any hook regenerates deny rules from the lock. Q22 fail closed. Q23 reload the lock per call on mtime change. Q24 a repo is personal only when no zone claims it (a `Ralf090102` repo can be shared). Q25 ticket placement as written below.

## Spec critic (2026-12-08)

One fresh-context critic (Opus) read every ticket and the code it cites: 25 findings. Fixed in the tickets: self-approval through the CLI (06), identities from the live manifest (02), fail-open git-guard (06), remote rewrite and SSH aliases (01, 06), the upgrade gap (09, Decisions), Stop committing a forged lock (03), deny entries in `scope_info` (03), the deny-rule record in the work folder (06), regeneration timing (06), the unbuildable spike fallback (06), Log-name collisions (01, 03), validation holes and the hard deny (01), Log tag vs lint L5 and forged tags (04), snapshot byte-identity (02, 07), unrunnable checks (01, 03, 07), the deny-rule interface (05, 06), two writers of `permissions.deny` (06), cutover gaps (09), `transcript_grep` after migration (05), repo names visible by design (07, 10), pre-share scan always hitting (05), no-remote repos outside `projects_root` (01), "own zone" and purge buckets (04, 05), CLI without a TTY and comment-preserving edits (05), User-checks made Claude-runs and no real manifest in a committed test (05, 06, 09, 10).

## Amendments

- 2026-12-08 (user): the freeze stopped and v6 became top priority, so the build starts now instead of 2027-01-02. Merges follow the standing merge rule (user, 2026-12-08, after sign-off): Claude auto-merges a ticket's PR once required CI passes, a fresh-context `/code-review` finds nothing important or its findings are fixed, and the diff stays inside the ticket.
- 2026-12-08 (02, as the ticket planned): a foreign account can no longer narrow with `--scope`/`ERUDITION_SCOPE` (0.6.5 ran it as that scope). Identities come from `System/access.lock`, so a work folder the lock doesn't record gets nothing until `access approve`.
- 2026-12-09 (06 spike, Q21): Claude Code 2.1.339 applies a `permissions.deny` change to a session that is already running. A `claude -p` session read a file (allowed), then a process outside the session wrote `Read(//<path>)` into the project's `.claude/settings.json`, and the session's next Read of that file was denied ("File is in a directory that is denied by your permission settings"). The session itself can't write its settings file; Claude Code refuses that edit. So a newly approved lock reaches a running work session's Read/Edit rules at the next hook that regenerates them (SessionStart, Stop or SessionEnd of either account, or `access approve`), not only at its next start. Measured on the project settings file; the user-level `settings.json` in a work config folder goes through the same settings loader.
- 2026-12-09 (07 found, fixed on 03's code): an invalid live manifest made the Log tools (`recent_log`, `append_log_line`, `list_pending`, `resolve_pending`) and the scoped hooks show a work account the manifest error, which quotes zone names and note paths it can't read. They now show `access.CONFIG_ERROR` ("the vault's configuration has an error: ask the user to run erudition doctor"); the personal account still gets the error itself. A scoped hook's other failures show only the exception type.
- 2026-12-09 (07, from the PR #57 review, fixed on 03's and 06's code): a work session also saw raw text on other paths, and now doesn't. Scoped hooks no longer print git-sync warnings (conflicted note paths), held Daily lines or handled errors; they print fixed strings and record the full error in the refusal log, which `erudition access show` shows the personal account. A scoped deny-rule refresh reports only a count of the account's own changes (the rules name other accounts' repos). A git-guard failure shows `CONFIG_ERROR` or the exception type. `erudition bootstrap|doctor|lint|pending` refuse a non-personal account (exit 1): they read the whole vault and the live manifest, and a work shell reaches them through Bash. This reverses v5's "raw text goes to stderr" for scoped hooks.
- 2026-12-09 (08, from the PR #58 review, fixed on 03's code): the Stop hook's memory-mirror refusal read only 0.6.x `[scopes]`, so after `access migrate` it no longer protected a work account's config folder. It now takes every non-personal account's `config_dir` from the live `[accounts]` and the approved lock as well.
- 2026-12-09 (bug sweep, `/code-review high` over d7bf4c9..8c5d3e2): 9 findings (4 important), 8 fixed, each with a test in `tests/test_bug_sweep_v6.py` that fails on the pre-fix code (20 fail). Important: an absolute `git -C` re-placed a repo after `GIT_DIR`, `--git-dir` or `--work-tree` redirected it (a work commit could land in a personal repo); git-guard matched only the literal `erudition access …`, so `python -m erudition.cli access …` or a Python call into the access code ran as personal with `CLAUDE_CONFIG_DIR` unset (it now matches any `erudition*` command name and a Python command naming `write_lock`, `access_cli`, `scope_cli` or `cli.main`; a script file written and then run stays out of the guard's reach, as the lock hash never proved authorship); a host the lock has no `projects_root` for switched the repo guard off (now every commit and push refuses there, and `doctor --scope` warns); a repo whose origin is a local path or `file://` was unjudged (now personal, unless a zone claims its folder). Nits fixed: `recent_log` and `access export` match `[[project]]` case-insensitively; `purge --apply` re-derives the tagged rows under the lock; a Log tag's comma suffix must be shaped like an account ID (L5 flags `(manual, Tuncarp)` again); the scope-shell refusal points to the personal account. Declined: stamping `touched_by` in a professional zone not named after the account is 04's rule (only `professional/<account-id>` is the account's own zone).
- 2026-12-09 (10 smoke run, fixed on 02's and 06's code): a work account's hooks live in its user-level settings and fire in every repo, where `$CLAUDE_PROJECT_DIR` is the repo. `_active_scope` and `_account_guard` took that folder as the vault (`_hook_config`), found no `System/access.lock` there and resolved the account as `foreign`: every scoped hook refused (`access not approved … (missing)`) and git-guard blocked every commit and push, in granted repos too. The tests set `ERUDITION_VAULT_PATH`, which the real work settings don't. Account resolution now uses the configured vault (`ERUDITION_VAULT_PATH`, else the user config file), the one `_load_scope` and the MCP server already use, and falls back to `$CLAUDE_PROJECT_DIR` only when none is configured. From the PR #62 review: that vault is read by `config.configured_vault_path`, never from an `erudition.toml` in the working folder, and a configured vault that is missing raises instead of falling back, so a session can't point the hooks at a lock it wrote in its repo. `tests/test_smoke_fixes_v6.py`: 3 of 6 fail on 0.7.1, and the 2 forge tests fail on the first version of the fix.
- 2026-12-09 (change request from a work session, on v5/04's brief): a repo-matched scoped SessionStart brief now also carries the project note's `**Where to look first:**` bullets (from `## State`) and its `## Gotchas` (each clipped to 200 characters, at most 1.4 KB, then a line linking `[[<Project>#Gotchas]]`; Where likewise stops at 6 bullets and links `#State`), after Now; either is skipped when the note lacks it. A repo the `[automation.projects]` map doesn't name now also matches a readable project note whose `repo:` frontmatter names it. `BRIEF_LIMIT` goes from 1.2 KB to 4 KB, and Now items are clipped to 200 characters; the section caps fit inside the limit together, so Gotchas and its link always survive. Tests in `tests/test_hooks_scope.py` (6 fail on the old code; the worst-case one fails on the first build's caps).
- 2026-12-09 (user, after an llm-council on the 0.7.2 scope): tickets 11 (read-only-deny) and 12 (digest-logged-skip) join v6 and ship as 0.7.2. Link-derived read access (reshaped as approve-time grant suggestions) and `doctor --json` (with ticket 10 as its first consumer) go to a v7 plan for 0.8.0 (`specs/backlog.md`). Unattended third-party skill installs and an Obsidian install in bootstrap are dropped: the first lets anyone who can push to the vault run code on every machine, the second is a per-OS installer for a task done twice per machine.
- 2026-12-09 (user, at close): v6 closes with Windows smoke steps 1, 2 and 5 done (board row 10) so v7 planning can start. The personal-account leftovers (Windows transcript grep and refusal-log check, the cross-machine `shared/smoke` write, 09's vault docs, the Mac host-key check) and the Windows git-guard drive-path hole move to `specs/backlog.md` ("Left from v6 at close", "From the v6 Windows smoke run"). Version closed (`status: done`).

## Post-release

- 2026-12-09 (bug fix, 0.7.4, user approved as a patch ahead of v7 in the v7 grill, Q1): git-guard let a work session commit or push in a personal repo on Windows when it named the repo the Git Bash way. Claude Code's Bash tool there is Git Bash, so `git -C /d/GitHub/<repo> commit` and `cd /d/GitHub/<repo> && git commit` are what a model types; `Path("/d/GitHub/<repo>")` is rooted but not absolute on win32, so `_moved` and `_git_block` joined it onto the cwd's drive (`C:\d\GitHub\<repo>`), outside `projects_root`, and `can_write` allowed it. `D:/…`, `D:\…` and a cwd inside the repo already blocked. On win32 a `cd`/`pushd` or `git -C` path now goes through `guard.windows_target`: `/<letter>/…` and `/cygdrive/<letter>/…` become `<LETTER>:/…`, and any other path rooted without a drive (`/srv`, `\srv`) or with a drive but no root (`D:x`) leaves the repo unknown, so a commit or push after it refuses with "can't tell which repo", as `--git-dir` does. POSIX placement is unchanged. Tests in `tests/test_guard_repos.py`: the mapping table and `account_block` under a patched `sys.platform` run on every OS, the end-to-end hook cases run on Windows; 31 fail on 0.7.3. On wingoat11, `erudition hook git-guard --scope tuncarp` with `git -C /d/GitHub/personal-repo commit -m x` exits 0 on 0.7.3 and 2 on 0.7.4. A fresh-context review of PR #68 found four more ways to the same hole, all now leaving the repo unknown (26 tests fail without them): a `..` above a drive root (`/c/..` is Git Bash's install folder, so `/c/../d/…` is drive D:, while normpath kept it on C:); device paths (`//?/D:/…`, `\\?\D:\…`), whose drive the zone check doesn't read as `D:`; a backslash in a `cd` or `-C` path on any OS (quotes are stripped before the guard reads words, so `\/d/…` and `work/\.\./personal` can't be told from a literal backslash; a quoted `"D:\GitHub\x"` is now refused too, and forward slashes work); and, older than 0.7.4 and on POSIX too, a `cd` followed by `;`, `||`, `&`, `|` or a newline, after which the next command may run where the shell started (only `&&` carries the folder now). Declined: `/cygdrive/d` stays mapped to D: (Git Bash has no `/cygdrive`, so a `cd` there fails, and after a failed `cd` only `&&` follows, which then skips the command).
