# 04 scoped-hooks

**Goal:** hooks run from a scoped config folder behave as the scope. A work session opens with a short brief about the repo's project, its edits are linted and synced, its transcript is digested into scope-tagged drafts, and no personal content is injected or mirrored.

## How a hook knows its scope

Every `erudition hook <name>` subcommand accepts `--scope <name>`. If the flag is absent, the hook falls back to `ERUDITION_SCOPE`, and if that's unset too it runs in personal mode exactly as 0.5.4. An unknown name makes the hook print the `ScopeError` to stderr and exit 0 with no output, because hooks never block a session.

The hook finds the vault from `ERUDITION_VAULT_PATH`, else the user config, as `session-end` does today. It doesn't use the project folder: a scoped session runs in a code repo, never in the vault.

## Scope-mode behaviour

**Status lines in scope mode are fixed strings.** The hooks never pass through git or lint text that could name personal files (`git_utils.py` conflict and pull messages, `unsafe_daily_lines` problems). In scope mode they emit only these, from one table in `hooks.py`:
- `Vault sync failed; open a personal session to fix it.`
- `Vault has unresolved conflicts; open a personal session.`
- `Erudition <installed> differs from the pinned <pin>.`
- `Unknown host <host> in the manifest.`

The detail goes to stderr only, which the session doesn't see.

**session-start**
- Pulls the vault (`[git_sync]`) and checks the version pin and the host, as today, reporting through the fixed strings.
- No `CURRENT.md`/`Dashboard.md`/`Installed.md` render, no nudges, no digest backfill.
- Injects a brief of at most ~1.2 KB. When it overflows, sections are dropped from the bottom and the header is kept.
  - Header: `Scope <name> · repo <folder> → [[Project]]`.
  - The project's `## Objectives` → `### Now` items (unchecked only, at most 5).
  - Its last 3 `## Decisions` lines.
  - The first `ready` row of the repo's `specs/board.md`, if any.
  - The scope's last 5 Log lines (through `read_log_lines` from 03).
- Repo → project mapping: the repo's folder under the host's `projects_root` through `[automation.projects]`, accepted only if the mapped project is in `scope.projects`.
  - Not mapped, or mapped outside the scope: the brief is built from the scope's top-level index note (the depth-1 project in `notes`, e.g. `Tuncarp`) and its Log lines.
  - cwd not under `projects_root`: the brief is the index-note version.

**stop**
- No memory mirror (`_sync_vault_memory` is skipped).
- Lint only notes under `scope.notes` that changed, through `lint.stop_check(vault, interface, only=<scope notes>, state_name="lint-<scope>")`. This keeps a **separate** state file, so the personal baseline is never touched. Findings outside the scope are neither computed nor shown.
- No Dashboard re-render.
- Vault git sync on: commit and push as today. The commit message stays generic, with no file names. The `unsafe_daily_lines` check still runs and still blocks the commit, but its message in the session is the fixed string `Vault commit held: a Daily line needs fixing; open a personal session.`

**session-end**
- Launches the digest for the session as today, with two changes:
  - the transcripts folder is `<scope config_dir>/projects`;
  - a session whose mapped project isn't in `scope.projects` is dropped.
- Drafts go to `## Log (pending)` tagged `auto:session@<host>` as today.
- The summarizer runs as today. Its environment is the hook's minus `CLAUDE_CONFIG_DIR`, so it uses the personal login (call 1, recorded in `plan.md`).
- `--then-backfill` backfills only the scope's transcripts folder.

**ticket-gate:** returns "allow" immediately in scope mode (call 2).

**git-guard:** unchanged.

## Digest changes

`digest` accepts `--scope <name>`. That sets the transcripts folder to `<config_dir>/projects` and adds the project filter. Three more rules:
- **Ledger:** sessions are keyed by `session.short_id` (`digest.py:134`). Session ids are per-session UUIDs, so personal and scope entries don't collide, and one shared `sessions` map is fine.
- **Watermark:** `last_run` is per run kind. Personal keeps `last_run`; a scope writes `last_run_<scope>`. So a scoped backfill never advances the personal watermark (`digest.py:242,251`).
- **Git lines:** a scoped run skips `digest_git` entirely. The personal backfill already writes git lines for every allowlisted repo, the employer's included.

## Non-goals

A personal-mode session-start brief (backlog); rendering a per-scope CURRENT.md file; digesting scope sessions from the personal session-end.

## Edge cases

- `ERU_AUTOMATION=1` still short-circuits every session hook (recursion guard).
- `specs/board.md` missing or unparseable → no ticket line, no error.
- A project note with no `### Now` → that section is omitted.
- A brief over the cap still fits the header.
- A scope transcript whose first `cwd` is inside the vault → dropped (existing rule).

## Files

## Named seams (07 patches these)

- `hooks.scope_brief(...)` builds the brief.
- `hooks.scope_skips_mirror(scope) -> bool`.
- `hooks.scope_status(kind) -> str` returns the fixed strings.
- `digest.scope_session_filter(...)`.

**May touch:** `erudition/hooks.py`, `erudition/digest.py`, `erudition/transcript.py`, `erudition/gate.py`, `erudition/lint.py` (`stop_check` gains `only=` and `state_name=`; default behaviour unchanged), `erudition/cli.py` (hook and digest `--scope` flags only), `erudition/launch.py` (env for the summarizer), `tests/test_hooks*.py`, `tests/test_digest*.py`, `tests/test_gate*.py`, `tests/test_lint*.py`, `scripts/make_snapshot.py` (add hooks), `tests/fixtures/personal_snapshot/**`.
**Must not touch:** `server.py`, `bootstrap.py`, `doctor.py`, `scope.py`, `logline.py` (use `read_log_lines` as shipped by 03).

**Depends on:** 01, 02 (Amblee is a depth-2 project), 03 (`read_log_lines`, snapshot script).
