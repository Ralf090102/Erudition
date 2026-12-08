---
version: v5
status: done
build: sequential
---

# v5: scopes

**Goal:** a work or client Claude account gets the full Eru workflow on its own slice of the one vault while nothing personal reaches it, and onboarding the next employer takes one manifest block and one bootstrap per machine.

Source: two LLM councils on 2026-12-07 (work vs personal Claude accounts, then the scoped design under the user's constraints), grilled the same day (Q1–Q13, every recommendation accepted by the user). Context: the user's work account (Tuncarp Team plan) runs beside the personal one in its own `CLAUDE_CONFIG_DIR` (`~/.claude-work/.claude`) on Windows and Mac. Its stopgap today is no Erudition MCP, no eru skills, a hand-copied CLAUDE.md and 56 hand-kept Claude Code deny rules (vault `01-Projects/Tuncarp/Tuncarp.md`, Decisions and Gotchas).

**User constraints (firm):**
- One vault. A separate work vault was rejected.
- The bottom line is that personal Eru content never reaches a scoped account. Guardrail level: accidental exposure. A shell command reading files directly is accepted and out of scope.
- Work notes in the vault are fine, and so is work content flowing to the personal account (the digest summarizer runs on the personal login). Writing and working-style memory are fine to share.
- Generic by design: employers and freelance clients use the same mechanism (Expansionist's view, greenlit by the user).

**Freeze (Q1, user 2026-12-07):** v5 is built now. Personal mode must behave exactly as in 0.5.4. Everything in this version switches on only when a scope is set, and ticket 07 proves personal mode is unchanged. Work-session digests do add work days to the Eru v2.1 test window. Ticket 09 records this as an amendment in the vault's `Eru.md` so the 2027-01-02 readout accounts for it.

**Signed off 2026-12-07** (user): build sequential. Branch per ticket (`v5/<ticket-slug>`), PRs into `main`, merges wait for the user. The 0.6.0 PyPI publish is the user's.

## In scope (by wave)

| Wave | Ticket | Why |
|---|---|---|
| 1 | 01 scope-config | the `[scopes]` manifest block, `ERUDITION_SCOPE`, path checks, derived projects; everything else builds on it |
| 1 | 02 nested-projects | `01-Projects/Tuncarp/Amblee/Amblee.md` becomes a project; scoped briefs and logs need it |
| 2 | 03 mcp-scope-mode | every MCP tool filtered or refused in scope mode; new `recent_log` and `scope_info` |
| 2 | 05 bootstrap-scope | `bootstrap --scope` / `doctor --scope` build and check a work config folder |
| 3 | 04 scoped-hooks | session-start brief, stop, session-end digest from the scope's transcripts, no ticket gate |
| 4 | 06 scope-cli | `scope add`, `scope show`, `scope export` |
| 5 | 07 leak-canary | marker strings in every personal place; every tool, hook and CLI in scope mode must never return one |
| 6 | 08 readme-release | README "Scopes" section, 0.6.0 release branch |
| 7 | 09 eru-cutover | the vault side: manifest, templates, scope-aware skills, bootstrap on both machines |
| 8 | 10 smoke-run | real work sessions on both machines; the transcript grep is the acceptance check |

## Non-goals

- Shell-level or adversarial isolation (separate OS user, sandbox).
- T3 Code configuration. Bootstrap prints the three provider fields; the user enters them.
- Logging in. Bootstrap prints the `/login` command.
- A personal-side session-start brief in code repos (backlog item; waits for the 2027-01-02 readout).
- `scope remove` (offboarding is export, archive the folder, delete the config folder, as documented in 08).
- Per-tool permission matrices, per-note ACLs, scopes in `erudition.toml`.
- Nested projects deeper than two levels.
- Hiding tools from the MCP tool list (out-of-scope calls refuse instead).

## Decisions

- Allowlist in Erudition, not Claude Code deny lists. The work config folder gets a single generated deny on the whole vault, so the scoped MCP is the only way in. Beat: the hand-kept deny list (fails open, rots).
- One Daily log. A scope appends `[[Project]]` lines but never reads a Daily. It reads its own history through `recent_log`. Beat: a per-scope log file merged later.
- Scope name reaches hooks as `--scope <name>` in the hook command (visible in `settings.json`), with `ERUDITION_SCOPE` as fallback.
- An unknown scope name refuses to start. An unset scope means personal mode, unchanged.
- The tool list is the same in both modes (13 + 2 new = 15). Out-of-scope calls and the memory tools refuse with a message.
- The digest summarizer keeps running on the personal login (call 1). The ticket gate is off in scope mode (call 2). A scope gets eru-catchup, eru-session-end, eru-note and the general skills; eru-daily stays personal (call 3).
- Personal `bootstrap`/`doctor` refuse when `CLAUDE_CONFIG_DIR` is a scope's config folder, and strip the variable from every `claude` subprocess. Beat: honouring `CLAUDE_CONFIG_DIR` as the personal target, which would install the full personal setup into the work folder from a work shell.
- A folder argument that contains the scope (`list_notes("01-Projects")`) returns the scope's paths under it; only a folder wholly outside refuses. Beat: refusing, which breaks the natural "list my projects" call.
- Scope-mode hook messages are fixed strings; the detail goes to stderr. Beat: filtering git/lint text, which can't be proven free of personal file names.
- State is split per run kind: `last_run_<scope>` and `lint-<scope>`; scoped digests skip git lines. Beat: one shared state, where a work session moves the personal watermark and lint baseline.

## Amendments

- 2026-12-07 (05 spike, Claude Code 2.1.337): with `Read(//d/GitHub/Eru/**)` and `Edit(…)` denied, a skill linked by junction into the vault still loads (`eru-catchup` returned its first line), while a direct Read of the same file is blocked ("File is in a directory that is denied by your permission settings"). Bootstrap keeps **linking** scope skills; `test_scope_bootstrap_builds_the_config_folder` locks it.
- 2026-12-07 (05, found on the real CLI): `claude mcp add`'s `-e` takes several values, so `-e A=1 -e B=2 <name> -- erudition` swallows the name. Bootstrap passes the name first: `claude mcp add -s user <name> -e … -e … -- erudition`. With `CLAUDE_CONFIG_DIR` set, the entry lands in `<config_dir>/.claude.json`, which is what bootstrap and `doctor --scope` read for the MCP check (exact command and env) instead of parsing `claude mcp get`.
- 2026-12-07 (04, personal snapshot): every hook joined the snapshot, regenerated from `main` (0.5.4). One personal-mode output differs, on purpose: ticket 02 lists a nested project in CURRENT.md (`- [[Amblee]] building · 0 open` after `[[Tuncarp]]`). The committed `hook_session_start.txt` carries that line; every other file is byte-identical to 0.5.4.
- 2026-12-07 (07): the canary vault is `build_canary_vault` in `scripts/make_snapshot.py` (`--canary`), generated rather than committed (its Dailies are dated relative to today), so the 0.5.4 personal snapshot and the scope sweep run on one fixture. `tests/fixtures/canary_snapshot/` came from `main`; `hook_session_start.txt` carries the same intended 02 line as the personal snapshot. The `scope_status` bite returns the caller's raw warning (the status function itself never receives it). No leak was found, so `erudition/` is unchanged.
- 2026-12-07 (09): `eru-note` lived in the vault's project skills (`.claude/skills/`), which bootstrap can't link into a scope. It moved into `System/Global-Claude-Setup/skills/`, so personal bootstrap now links it into `~/.claude/skills/` too (one copy for both accounts).
- 2026-12-07 (10, `scripts/transcript_grep.py`): terms are each note's H1 and file name. Terms in the scope's own notes or its projects' Log lines are dropped (a `[[Tuncarp]]` line named `ICM-Findings`), as are a few generic words (`Self`, `Profile`, `Career`). Shared files do not drop terms, so a personal word in a shared file is still caught. A term the user typed in a prompt of that session is not a hit, so the step 2.2 probe's own words don't count, and LICENSE files are skipped in `--files` mode. Headless runs from Git Bash need `MSYS_NO_PATHCONV=1`, or `/eru-catchup` reaches Claude as a Windows path.
- 2026-12-07 (polish, found in 09): the `bootstrap --scope` dry run printed "would linked"; it now prints "would link" / "would remove" (`test_scope_dry_run_says_what_it_would_link`).
- 2026-12-07 (bug sweep, `/code-review high` over v0.5.4..v5/smoke-run): 8 findings, 7 fixed, each with a test that fails without its fix.
  - **POSIX scope bypass (important, in 0.6.0):** a backslash path such as `01-Projects\Tuncarp\x/../02-Areas/…` passed the scope check after `normalise` but opened the raw path, so on macOS and Linux a scoped session could read or overwrite a personal note. The four note tools now act on the checked path. Confirmed under WSL: the new tests and the canary sweep (which now includes this path) fail without the fix; the full suite passes on Linux (877) and Windows (880) with it.
  - Scope project names that a note outside the scope shares are left out of `Scope.projects()`.
  - A shared entry that holds another scope's notes folder is rejected.
  - The scoped digest, the CLAUDE.md `{projects}` and doctor read the interface's projects folder.
  - `bootstrap --scope` drops unscoped `erudition hook` commands, and doctor flags them.
  - `scope add` writes the manifest by temp file and rename.
  - The scoped lint compares folders case-insensitively where the OS does.
  - Left as designed: personal bootstrap and doctor always drop CLAUDE_CONFIG_DIR (`claude_env`).
  - Ships as 0.6.1.
- 2026-12-07: 0.6.1 published and pinned in the vault; `erudition doctor` and `erudition doctor --scope tuncarp` pass on Windows and the Mac at 0.6.1. Version closed (`status: done`).

## Post-release

- 2026-12-07 (polish for 0.6.2, the two Later items from the bug sweep):
  - `scope add` rerun after a crash between the manifest write and the folders now finishes the job: when the existing block's `notes` match what `add` would write, it creates the missing index note and inbox and leaves the manifest alone; a block with other notes is still left as is. Confirmed first by `test_add_rerun_after_a_crash_finishes_the_folders` (failed: "already exists", no folders). Side effect: rerunning `add` on a finished scope whose inbox folder was never made now creates it.
  - Scoped `list_pending` reports unreadable Dailies as a count (`⚠️ 1 Daily note couldn't be read; …`) instead of each path and error, which named personal Daily dates (`test_list_pending_warning_names_no_personal_daily`). Personal mode keeps the full warnings.
- 2026-12-07 (polish, found closing the 0.6.2 session): Eru's `Daily/** merge=union` turned one pending draft into two lines with the same `^id` when one machine updated the draft and the other still held the original (merge `3b1763e` in the vault). Approving the id moved only the first copy and left the other pending, so a second approve would have logged it twice. One id now names one draft: `list_pending` shows it once (the first copy), `add_pending` replaces the first and drops the rest, and approve/discard take every copy (`test_list_shows_a_merged_id_once`, `test_add_collapses_merge_copies_of_its_id`, `test_resolve_takes_every_merge_copy_of_an_id`; all failed first).
- 2026-12-08 (polish, found on the Mac): macOS `gethostname()` follows the network, so the same Mac was `Tuncarp001s-MacBook-Air` one day and `Mac.client20.tun.int` the next; its host key flipped to `mac`, doctor warned of an unknown host, and bootstrap added a duplicate `[hosts.mac]`. `machine_name()` (manifest.py) now reads macOS's LocalHostName via `scutil` (falls back to the hostname when unset, missing or hung) once per process; `host_key()` and the vault lock's `<pid> <host>` stamp both use it, so a lock taken before a network change is still recognised as this machine's (`test_macos_key_stays_put_when_the_network_renames_the_host` failed first; the fallback, other-platform and once-per-process tests beside it). A lock written by 0.6.3 or earlier under the old hostname waits for the stale age instead of a dead-holder takeover, once.
- 2026-12-08 (polish): the personal and canary snapshots failed on any day but 2026-12-07: `make_snapshot.py` normalised ISO dates but not the `MM-DD` dates of CURRENT.md's Recent lines. It now tokenises `- MM-DD [[` too; both fixtures carry `<D0>`.
- 2026-12-08 (bug fix, 0.6.5, scope leak): a work session opened with the vault as its working folder ran the vault's own unscoped project hooks beside its scoped user hooks (Claude Code merges the two), so `session-start` injected the full CURRENT.md and `stop` mirrored `Memory/` into the work config folder beside the transcript. The MCP filter held. Spike first: a headless session under a work `CLAUDE_CONFIG_DIR` showed project hooks get that variable verbatim and a `transcript_path` under `<config_dir>/projects/`. Fix:
  - One resolver, `scope.account_of`: the account is the scope whose `config_dir` (host override first) matches `CLAUDE_CONFIG_DIR` or holds the transcript; "foreign" when `CLAUDE_CONFIG_DIR` names any other folder than `~/.claude` (or the manifest can't be read); else personal. `scope.hook_scope`: `--scope` may narrow the personal or a foreign account; a scope's account runs only as itself, so an unscoped hook or another scope's does nothing there (`ticket-gate` allows, `git-guard` always runs).
  - Stop refuses to mirror into any scope's config folder or a non-personal `CLAUDE_CONFIG_DIR`, whatever the target came from.
  - `doctor --scope <name>` warns about unscoped `erudition hook` commands (git-guard aside) in the vault's `.claude/settings.json` and `settings.local.json`.
  - The canary sweep runs the real mix (project hooks unscoped + user hooks scoped, `CLAUDE_CONFIG_DIR` the scope's, cwd and project folder the vault, transcript under the config folder, no `ERUDITION_LOCAL_MEMORY_DIR`) in process with a `scope.account_of` bite, and again as separate processes. Against 0.6.4 both fail exactly as the incident did: CURRENT.md canaries in the project session-start, `Memory/` canaries written under the work config's `projects/<vault>/memory/`.
- 2026-12-08 (release tooling, user): `.github/workflows/release.yml` publishes to PyPI by Trusted Publishing when a `v*` tag on a merged `main` commit is pushed (tag guard, build, wheel import check, `pypi` environment). Claude cuts releases by pushing the tag; no API token exists. Written with v5 briefly set to `maintenance` (status back to `done` in the same change), since the gate ignores `[ticket_gate] exempt` once `specs/` exists.
