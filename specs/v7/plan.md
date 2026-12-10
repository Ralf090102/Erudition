---
version: v7
status: building
signed_off: 2026-12-09
build: orchestrated
---

# v7: grant suggestions and doctor --json (Erudition 0.8.0)

**Goal:** an account can be given the notes a shared note links to through one prompt at approve time, which leaves an ordinary grant that can be reviewed. Every machine can tell an agent what is broken on it from a stable, machine-readable doctor result. The lock format does not change.

Grilled 2026-12-09 (Q1–Q14, user, work-account thread on `v7/plan`); checked by one spec critic (below). Scope source: `specs/backlog.md` "v7 candidate: 0.8.0", approved after the 0.7.2 council.

## In scope

| # | Ticket | Grill |
|---|---|---|
| 01 | export-scope: `access export <zone>` stops carrying notes another non-personal zone claims | Q13 |
| 02 | doctor-json: `doctor --json`, a versioned schema, a check-ID registry, text rendered from the same records, a cached result per host and account | Q9–Q11 |
| 03 | ci-flakes: the three CI flakes in the backlog | Q14 |
| 04 | grant-suggestions: link scan of granted shared notes, offered at approve, at `zone grant` and by a new `access suggest`; `access show` lists links not granted; a cross-version lock test | Q3–Q8 |
| 05 | doctor-brief: the session-start line read from 02's cache | Q9 |
| 06 | claude-md-refresh: the work CLAUDE.md re-rendered at approve and at a scoped SessionStart after the lock changes | Q12 |
| 07 | readme-release: README, WHY, 0.8.0 | – |
| 08 | smoke-run: the real-vault checks on both machines | Q3 |

## Non-goals

- Per-note grants or any change to `System/access.lock`'s format (Q4). A lock and manifest written by 0.8.0 must load in 0.7.3 (04's compat check).
- Following links past one hop, `aliases` frontmatter, plain markdown links `[x](p.md)` (Q5, Q6).
- Remembering declined suggestions (Q7): approve offers only what its own diff widens; `access suggest` offers the rest on demand.
- A work account running doctor, or doctor running at session start (Q9). `PERSONAL_ONLY` in `cli.py` is unchanged.
- Scoped read-only lint (backlog; Q9's cached-result approach is the precedent to reuse there).
- The git-guard Git Bash drive-path fix: ships first as 0.7.4 on `fix/guard-drive-paths` (Q1). v7 touches `erudition/guard.py` only to add `suggest` and `show` to the guarded `access` verbs (04, spec critic), on a `v7/build` that already holds 0.7.4.
- The personal-account v6 leftovers and config-only items (backlog; Q2 e, f).
- No v7 spec, test fixture or doc names a personal note or repo of the real vault (the v6 smoke probe found such names in this repo, which the work account reads). Fixtures use generic names.

## Decisions

- Q1: the guard fix ships as 0.7.4 ahead of v7, on its own branch. Folding it into v7 lost: that would leave a live boundary hole open for the whole version.
- Q2: v7 = suggestions + doctor --json + CLAUDE.md refresh + export scope + CI flakes. Adding scoped lint lost: it would be a second boundary change in one version.
- Q3: CI loads a lock and manifest written by 0.8.0 in 0.7.3, and the version is proven on the real vault on both machines. Unit tests alone lost.
- Q4: accepting a suggestion writes a zone change. A personal target joins the source zone's `notes`. A target in another non-personal zone Z becomes `{zone = Z, allow = ["read"]}` for each account that reads the source zone and can't already read Z. Only `shared/*` zones are offered; a `professional/*` target is reported as "another org's zone: grant by hand" (spec critic). Two options lost: per-note grants (a lock format change) and a companion read-only zone (a zone nobody named).
- Q5: links counted are wiki links and embeds, read with lint's `parse_note` and `Resolver`. Heading and block links resolve to their note, and non-`.md` embeds count. Not counted: code fences, inline code, markdown links, aliases. An ambiguous basename is never offered.
- Q6: one hop.
- Q7: approve offers suggestions only for grants that are new or widened in its own diff, and for notes newly added to a zone. `zone grant` offers them after it writes the grant. Each gets one `[y/N]` prompt. With `--yes` or without a terminal they are listed as "not applied (needs an interactive run)" and none is accepted.
- Q8: `access show <account>` gains a "Linked, not granted" section, and `erudition access suggest <zone>` offers those links at any time.
- Q9: doctor writes its result to `.erudition/doctor/<host>/<account>.json`. The session-start brief reads only its own account's file and shows check IDs and status, never details. A fast live subset at session start lost: it means two code paths and timing risk in a hook.
- Q10: schema 1 (below). IDs live in one registry. Additive changes keep the schema number; a rename or removal bumps it. Text output is rendered from the same records.
- Q11: the installed-entry-point smoke test validates the JSON, and the v7 smoke run asserts IDs. There is no separate script.
- Q12: approve re-renders the CLAUDE.md of each non-personal account whose config folder exists on this host. A scoped SessionStart re-renders it whenever a fresh render differs from the file. The spec critic dropped the lock-sha fingerprint, which missed template and project-list changes. Pointing the template at `scope_info` lost: it leaves stale text in the file the model reads first.
- Q13: export drops a note another non-personal zone claims; personal notes the account touched still go.
- Q14: two flakes get their known fixes; `test_stress` gets a two-hour time box, then a fix or a backlog entry.
- Never offered as a suggestion: `HARD_DENY` paths, dot folders, `.erudition/`. They are reported as "never grantable".
- When approve accepts suggestions, it writes the manifest first and then the lock. A crash between the two leaves a diff, which the next approve shows and completes.
- **Clarification of Q9 at spec time:** every doctor run by the personal account writes the cache, text runs as well as `--json` runs, so the brief's line reflects the doctor the user actually runs. A run with `--home` writes no cache, because it checks another home.

## doctor JSON (schema 1)

```json
{
  "schema": 1,
  "erudition": "0.8.0",
  "generated_at": "2026-12-10T08:00:00Z",
  "host": "<host key>",
  "scope": null,
  "vault": "<absolute path, or null when none was found>",
  "checks": [
    {"id": "skills", "status": "fail", "subject": null, "detail": "not linked: x", "fix": "run erudition bootstrap"}
  ],
  "failed": true
}
```

- `status` is one of `ok`, `warn`, `fail`, `info`.
- `subject` tells apart repeated lines of one check (a missing command's name, the gh identity being compared). It is null otherwise.
- `fix` is non-null exactly for `fail`.
- `failed` is true exactly when some check has `fail`. The exit code is then 1, otherwise 0, as today.
- `scope` is the account ID for `--scope X` and null for the personal run.
- IDs are snake_case forms of today's check names and are listed in `doctor.CHECK_IDS`.

## Build

Orchestrated (user, 2026-12-09: "utilize agent orchestration"), coordinated from one work-provider thread on wingoat11.
- Branches: `v7/build` from `v7/plan`. Each ticket is built on `v7/<NN-slug>` in its own worktree and merged into `v7/build` after its critic passes. One PR, `v7/build` → `main`, follows ticket 07 and is merged on the user's word.
- Publishing: the 0.8.0 PyPI publish is the user's.
- Tests: from a work account they run as `env -u CLAUDE_CONFIG_DIR uv run pytest -q` (repo CLAUDE.md).
- Personal account: ticket 08's approve and doctor steps need it.
- Command strings: git-guard blocks any work-account shell command that contains the lock file's name. Builders write and read such files with the file tools, and tests build the name from parts or use `access.LOCK_PATH`.

## Spec critic

**Ran 2026-12-09** (one fresh-context critic, Opus 5.5). It raised 24 items, and every one was fixed in the tickets. Changes beyond wording:
- 04 offers grants only on `shared/*` zones, so one keypress can't hand a client another client's zone.
- 04 runs the personal-content scan gate on each accepted personal file, and uses a prompt helper that never accepts under `--yes`. Its approve order and decline message are spelled out. Readers are the accounts holding `read`, and reachability goes through `access.decide`.
- 04 adds `suggest` and `show` to git-guard's admin verbs. `show` now lists personal note names, and `suggest` writes the manifest.
- 04's compat test runs from a temp folder with `python -I`, asserts the 0.7.3 version it loaded, is excluded from `addopts`, and runs in its own CI job with `uv`.
- 02 keeps text-mode printing incremental (tests read stdout from check functions), fixes `run_scope`'s `is_dir()` notes check for file entries, and guards the cache write (`workdir.ensure`, a validated `--scope` name, no cache on refusal).
- 05 validates IDs and statuses before a scoped hook prints them, caps the line at 200 bytes inside `BRIEF_LIMIT`, and defines its age.
- 06 compares a fresh render with the file instead of keeping a fingerprint, and shares one config-folder lookup with the deny rules.
- 03 uses a `conftest.py` autouse `GIT_CONFIG_*` fixture (there is no shared repo-init helper), names `logline.py` and `git_utils.py`, and narrows its test files so wave 1 stays disjoint.
- 01's existing export test asserts the leak, so it flips and is the failing-first test.
- 08 adds a second throwaway zone that tuncarp can't read, reverts every grant, and turns User-checks into Claude-runs (pty, hook subprocess) where it can.
- The 07 PR needs 0.7.4 merged into `main` first.

## Amendments

- 2026-12-09 (clarifications, 02 build): schema 1 needs a `fix` on every fail, so the shell-scope refusal's `scope` record carries "run erudition doctor from the personal account (a shell without CLAUDE_CONFIG_DIR)"; its text line is still the bare refusal. On "not a vault" the `vault` field holds the folder that was checked; it is null only when no vault was found. `subject` is also set for `required_skills`, `untracked` and `vault_hooks` (the loop item, as the prd's catch-all says).
- 2026-12-09 (clarification, 04 build): the eval's "`Memory/` (never grantable)" contradicted the prd's rule ("a target under `HARD_DENY`"); `access.HARD_DENY` is `System/machines.toml`, the lock and `.erudition`, and `Memory/` files are shared on purpose (`shared/reference`). The prd's rule stands; the test uses `System/machines.toml`.
- 2026-12-09 (small change, 04 build): `tests/test_bug_sweep_v6.py` asserted that a work shell may run `access show`, which 04's guard change forbids; that row now uses `access --help`. The 04 critic found `scope show` calls `access show` unguarded, so `_ADMIN` guards `scope show` too, for the reason the prd gives for `show`.
- 2026-12-09 (small change, 05 build): `tests/test_portable_hooks.py` asserted a quiet personal session start on a known host; with 05's missing-file line it writes an all-ok cache first. The personal missing-file line shows only when the manifest lists `[hosts.*]`, the rule that already keeps a hostless vault from nagging; cached problems, stale and unreadable lines show regardless.
- 2026-12-09 (bug sweep, `/code-review high` over `origin/main...v7/build`, fixed test-first in `tests/test_bug_sweep_v7.py`):
  - On a v5 `[scopes]` manifest, accepting a suggestion at approve failed with "Unknown zone"; approve now lists the suggestions and says to run `access migrate`.
  - **Changes 04's eval case "a deny entry on the target: not reachable, so offered":** a reader that already holds `read` on the target's zone and is blocked only by its own `deny` was offered a grant that changed nothing and came back every run. Such a target is now reported as `denied by an account's deny list: grant by hand`. A reader without `read` on the zone is still offered it, deny or not. Deny still counts toward reachability, the point of the critic's `access.decide` rule.
  - An offer whose table can't be rewritten (not one plain table) is reported as `not applied: …` and the other offers go on; before, it aborted `zone grant` after the grant was written.
  - End of input at approve's final confirm, or a refused lock write, after accepted suggestions now says the manifest was updated.
  - `access export` and its alias `scope export` join git-guard's admin verbs (pre-existing, same reason as `show`: export copies personal notes the account touched).
- 2026-12-09 (03 stopped after two critic rounds): items 1–2 merged. Item 3 reproduced locally (1 in 7–12): when obsidian-git wins all three commit attempts, `sync_at_stop` warns `git commit failed: On branch main` and skips the push though nothing was lost. The fix on `v7/03-ci-flakes` failed its second critic (it matched stderr too, so a rejecting hook could hide; the test mocked git). Escalated to the user.
- 2026-12-10 (03 item 3, user approved the fix): built inline on `v7/03-ci-flakes-item3`. `_lost_to_another_commit` reads only stdout, and real-git tests pin both the lost race (Stop pushes, no warning) and a hook rejecting with race words on stderr (warns). Third critic (opus) passed it. Also on 2026-12-10: 04's eval and PRD now state the denied report from the bug sweep instead of the old "offered" line.
