# 07 canary-concurrency

**Goal:** prove no account reaches what it isn't granted on any surface, and turn the user's concurrency claim into a test.

## Behaviour

- Build a **separate v6 canary vault** (`scripts/make_snapshot.py --canary-v6`); the v5 canary and personal snapshot vaults stay untouched so the 0.6.5 comparisons in 03 and 04 keep meaning something. The v6 vault has: `shared/reference`; `shared/kioku` granted rw+log to `tuncarp`; `professional/acme` granted to account `acme`; a deny entry; personal notes and a personal repo holding markers; an approved lock.
- Sweep every MCP tool, hook, CLI command, refusal message and written file as each of `tuncarp` and `acme`: zero personal markers, zero markers from the other professional zone, and no zone name of a path the account can't read in any refusal text; every ALLOWED marker reached. Generated `settings.json` deny entries are exempt from the marker sweep (they hold personal repo **paths** by design) and are asserted separately to hold only `Read(//…/**)`/`Edit(//…/**)` paths.
- **Bites, one per new surface:** live manifest widened without approve → sweep stays clean; live `[accounts.personal] config_dir` pointed at the work folder → tuncarp still resolves as tuncarp; lock deleted → every call refuses; lock with conflict markers → refuses; stale deny list after a revoke → regenerated on the next SessionStart; refusal text with the zone name → caught; `decide_log` on a colliding name → same refusal as missing; pre-share scan on a marker-holding repo → exit 1; work-shell `erudition access approve` (env unset) → blocked; `git remote set-url` on a personal repo → blocked; git-guard exception → exit 2; scoped Stop with a dirty `access.lock` → no commit.
- **Concurrency (the user's claim):** two MCP server processes, `personal` and `tuncarp`, each append 50 lines to one `shared/kioku` note and 50 Log lines for Kioku, interleaved, while a third process runs the Stop hook commit loop. Pass: no lost or torn line; `touched_by: [tuncarp]` present; personal lines untagged, tuncarp lines tagged. A stale `str_replace_in_note` from one account after the other changed the text returns the existing "not found" error and writes nothing. A lock replaced mid-run (revoking write) makes tuncarp's later writes refuse with no torn file.

## Non-goals

Cross-machine git push races (already present with one account; a second adds nothing at the git layer).

## Files

**May touch:** `scripts/make_snapshot.py`, `tests/test_canary.py`, new `tests/test_concurrency_accounts.py`, fixtures.
**Must not touch:** `erudition/` (a leak found here is fixed as an amendment on the ticket that owns the code).

**Depends on:** 03–06.

## Clarifications (build, 2026-12-09)

- **Files.** The v6 sweep lives in a new `tests/test_canary_v6.py` beside the v5 `tests/test_canary.py`, which stays as it is; it imports the v5 helpers. `scripts/make_snapshot.py --canary-v6` builds the vault with its four repos, approves the lock and writes the personal-mode calls to OUT_DIR; there is no stored v6 snapshot.
- **Markers.** `<OWNER>-<place>-7f3a` with owners PERSONAL, TUNCARP, ACME, KIOKU, REFERENCE and DENY (`01-Projects/Tuncarp/Secret`, tuncarp's deny entry). tuncarp may see TUNCARP, KIOKU and REFERENCE; acme ACME and REFERENCE. Repo READMEs and one transcript prompt hold markers too.
- **How an account runs.** Each sweep sets the account's `CLAUDE_CONFIG_DIR` and passes a transcript under its config folder to every hook, with and without `--scope`. `bootstrap --scope` and `doctor --scope` run as personal; their output is swept for markers but not for zone names, which the personal account may see. Hook stderr is swept.
- **Zone names.** Any output of a surface run as the account must not contain the id of a zone it can't read.
- **Deleted or conflicted lock.** The account then resolves as foreign, so every tool answers `Refused: personal mode skipped: …` rather than `NOT_APPROVED`; the test checks every call refuses and shows no marker.
- **Pre-share scan.** Driven through `zone_add`'s prompt seam (a terminal is faked and the answer is "n"); `_run` maps the refusal to exit 1.
- **Concurrency.** Also asserts the two writers interleaved (more than two switches between owners in the note) and that the Stop loop committed at least once.
- **Leak found:** an invalid live manifest showed the work account the manifest error (zone names, note paths) in the Log tools and scoped hooks. Fixed on ticket 03's code (plan Amendments 2026-12-09, 03 prd Amendment).

### From the PR #57 review (2026-12-09)

- The review found more of what this ticket hunts. All are fixed, and each has a canary test that fails on the earlier code:
  - other accounts' deny rules in a scoped refresh;
  - conflicted note paths and held Daily lines in scoped hook stderr;
  - handled error text in scoped hooks;
  - the manifest error in git-guard with no lock;
  - `erudition pending list` listing every account's drafts from a work shell (plan Amendments 2026-12-09).
- The CLI sweep runs `pending`, `lint`, `doctor` and `bootstrap` through `cli.main` as the account. Vault writes are compared as marker multisets, so a move counts.
- The stale `str_replace` test also checks that a fresh replace keeps the other account's edit.
- `make_snapshot.py` clears `CLAUDE_*` and writes `projects_root` as a TOML basic string.
