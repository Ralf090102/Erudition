---
version: v6
status: planning
build:
---

# v6: accounts, zones and grants

**Goal:** any Claude account (personal, an employer's seat, later a client's) reads and writes exactly the vault zones and code repos it is granted, every code path asks one access function, every non-personal write carries its account, and onboarding the next job or moving a project into the shared zone is a config edit, not a code change.

**Status: draft (2026-12-08), not signed off.** Written from two LLM councils on 2026-12-08 (vault: `01-Projects/Erudition/Erudition-Decisions.md`) before the `grilling` rounds the `ticket` skill requires. The open questions at the end are the grill's agenda; every ticket starts `draft` on the board and becomes `ready` only after them. Build starts after the Eru v2.1 readout (2027-01-02); planning during the freeze is allowed, code is not.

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

Accounts and zones are separate on purpose: a freelance client has a zone (`professional/<client>`) and no Claude seat, so their work runs on the personal account while the data stays exportable and purgeable as the client's.

## Manifest shape (target)

```toml
[access]
schema = 2

[accounts.personal]
config_dir = "~/.claude"                 # optional; this is the default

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
repos = ["Tuncarp-Playground", "Amblee-Rewrite"]

[zones."shared/reference"]
notes = ["Memory/writing.md", "Memory/working-style.md", "System/Note-Interface.md", "Templates"]

# Moving Kioku into the shared area later is config only, no file moves:
# [zones."shared/kioku"]
# notes = ["01-Projects/Kioku"]
# repos = ["Kioku"]
# and in [accounts.tuncarp].grants: { zone = "shared/kioku", allow = ["read", "write", "log"] }
```

A v5 `[scopes.<name>]` block keeps working: it is read as account `<name>`, zone `professional/<name>` and zone `shared/reference` (read). `erudition access migrate` rewrites it into the shape above.

## In scope (by wave)

| Wave | Ticket | Why |
|---|---|---|
| 1 | 01 access-model | the schema, v5 compatibility, validation, and `decide(account, path, action)`: the one function every later ticket calls |
| 2 | 02 account-resolver | one resolver from the running account for the MCP server, hooks and CLI; an approved snapshot of the access tables so an account can't widen its own grants |
| 3 | 03 enforce-everywhere | every tool, hook, render, mirror, digest and index call goes through `decide`; write direction enforced |
| 4 | 04 provenance | non-personal writes stamp their account in the note; Log lines carry it |
| 5 | 05 access-cli | `access show/approve/migrate/export/purge`, `zone add`, `scope add` writing v6 |
| 6 | 06 repo-guard | code repos in zones: the git-guard hook blocks commits and pushes to ungranted repos, the digest tags sessions, doctor shows each account's git identity (after 05: both touch `bootstrap.py` and `doctor.py`) |
| 7 | 07 canary-concurrency | per-account leak sweep, deny and tamper bites, and the two-account concurrency test |
| 8 | 08 readme-release | README "Access" section, 0.7.0 |
| 9 | 09 eru-cutover | migrate Eru's manifest, approve on both machines, Note-Interface and skill wording |
| 10 | 10 smoke-run | real sessions on both accounts and both machines, including a write to a shared zone |

## Non-goals

- Shell-level or adversarial isolation (separate OS user, sandbox). Unchanged from v5.
- Separate git credentials per account. 06 reports which identity an account would push with and blocks ungranted repos in the hook; issuing a second GitHub identity or token is the user's setup, documented in 08.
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
- Non-personal accounts run on an approved snapshot of the access tables kept in the personal config folder, so an edit to `machines.toml` (which a work shell can reach) takes effect only after the personal account approves it on that machine.

## Open questions for the grill

1. **CLI vocabulary.** A new `erudition access …` family, with `scope add/show/export` kept as aliases through 0.7.x? (Recommended.) Or keep everything under `scope`?
2. **Account IDs.** Keep `tuncarp` (no rename of the existing config, `--scope` hook argument or Log history)? (Recommended.) Or `work-tuncarp`?
3. **Log line provenance format.** `(auto:session@win, tuncarp)` and `(manual, tuncarp)`, personal lines unchanged? Lint and `logline.py` parse it.
4. **Note provenance field.** Frontmatter `touched_by: [tuncarp]`, added only on non-personal writes, so personal notes stay byte-identical?
5. **Approval friction.** Every access-table change needs `erudition access approve` on each machine before a non-personal account sees it (bootstrap runs it). Acceptable, or approve once and sync the snapshot through git (weaker: a work shell can edit it)?
6. **Personal read of professional zones.** The personal account keeps full access to every zone, as in v5? (Recommended: it's the user's vault and ownership is settled.)
7. **Shared reference zone.** Today's v5 `shared` list (writing and working-style memory, Note-Interface, Templates) becomes `shared/reference`. Anything to drop now that the work admin may read transcripts of what the seat reads?
8. **Version and release:** 0.7.0, published by the user.

## Amendments

(empty until sign-off)
