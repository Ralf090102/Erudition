# Board

## v1: portability (Erudition 0.3.0, Eru v2 Phase 2)

| # | Ticket | Status | Depends on |
|---|---|---|---|
| 01 | [config](v1/tickets/01-config/prd.md) | done (local; CI matrix confirms in 07) | – |
| 02 | [session-hooks](v1/tickets/02-session-hooks/prd.md) | done (local + live Windows check; CI in 07) | 01 |
| 03 | [git-sync](v1/tickets/03-git-sync/prd.md) | done (local; live in 08, CI in 07) | 02 |
| 04 | [gate-guard-hooks](v1/tickets/04-gate-guard-hooks/prd.md) | done (local + parity vs live scripts; CI in 07) | 01 |
| 05 | [bootstrap](v1/tickets/05-bootstrap/prd.md) | done (local + live dry run; CI in 07) | 01, 04 |
| 06 | [doctor](v1/tickets/06-doctor/prd.md) | done (local + live read-only run; CI in 07) | 05 |
| 07 | [ci-release](v1/tickets/07-ci-release/prd.md) | done (7 CI jobs green; 0.3.0 on PyPI, clean install verified) | 01–06 |
| 08 | [eru-cutover](v1/tickets/08-eru-cutover/prd.md) | done (doctor all ✅ live; second-clone test passes but for public skills) | 07 |

## v2: generator + lint (Erudition 0.4.0, Eru v2 Phase 5)

| # | Ticket | Status | Depends on |
|---|---|---|---|
| 01 | [interface](v2/tickets/01-interface/prd.md) | done (local, 288 pass; CI matrix in 10) | – |
| 02 | [search-archive](v2/tickets/02-search-archive/prd.md) | done (local; CI in 10) | 01 |
| 03 | [log-line](v2/tickets/03-log-line/prd.md) | done (local; CI in 10) | 01 |
| 04 | [lint](v2/tickets/04-lint/prd.md) | done (local, Eru 185 ms; CI in 10) | 01 |
| 05 | [render-current](v2/tickets/05-render-current/prd.md) | done (local; CI in 10) | 01, 04 |
| 06 | [render-dashboard](v2/tickets/06-render-dashboard/prd.md) | done (local, Eru 312 ms cold; CI in 10) | 05 |
| 07 | [render-installed](v2/tickets/07-render-installed/prd.md) | done (local, Eru 0.43 s; CI in 10) | 01 |
| 08 | [save-memory-checks](v2/tickets/08-save-memory-checks/prd.md) | done (local; CI in 10) | 01 |
| 09 | [upgrade-fixes](v2/tickets/09-upgrade-fixes/prd.md) | done (local; CI in 10) | – |
| 10 | [release](v2/tickets/10-release/prd.md) | done (CI green on 3 OSes; 0.4.0 on PyPI, clean install verified) | 01–09 |
| 11 | [eru-cutover](v2/tickets/11-eru-cutover/prd.md) | done (wingoat11 + Mac doctor all ✅ on 0.4.2; renders live) | 10 |

## v3: transcript digest (Erudition 0.5.0, Eru v2.1)

| # | Ticket | Status | Depends on |
|---|---|---|---|
| 01 | [automation-config](v3/tickets/01-automation-config/prd.md) | done (21 manifest tests) | – |
| 02 | [redact](v3/tickets/02-redact/prd.md) | done (31 tests; calibrated on real transcripts) | – |
| 03 | [transcript](v3/tickets/03-transcript/prd.md) | done (21 tests; 62 real transcripts in 0.7 s) | 01 |
| 04 | [git-source](v3/tickets/04-git-source/prd.md) | done (8 tests, real temp repos; per-day rollup after 07) | 01, 02 |
| 05 | [pending](v3/tickets/05-pending/prd.md) | done (13 tests; MCP + CLI) | 01 |
| 06 | [summarise](v3/tickets/06-summarise/prd.md) | done (10 tests; live Haiku spike) | 01, 02, 03 |
| 07 | [digest](v3/tickets/07-digest/prd.md) | done (12 tests; live dry run on the real vault, see Amendments) | 02–06 |
| 08 | [hooks](v3/tickets/08-hooks/prd.md) | done (14 tests; live detached launch on Windows; real SessionEnd in 10) | 07 |
| 09 | [release-prep](v3/tickets/09-release-prep/prd.md) | done (596 pass on Windows, uv build OK; tag + PyPI publish are the user's) | 01–08 |
| 10 | [eru-cutover](v3/tickets/10-eru-cutover/prd.md) | done (applied 2026-12-05; real SessionEnd digest from a T3 Code session, draft `^5f6859b6adf8`) | 09 + user publishes 0.5.0 |

## v4: deterministic checks (Erudition 0.5.3; done 2026-12-06)

| # | Ticket | Status | Depends on | Wave |
|---|---|---|---|---|
| 01 | [race-spike](v4/tickets/01-race-spike/prd.md) | done (spike.md: lost update 5/20 threads, 2/20 processes; Stop race 20/20 both modes, three git races) | – | 1 |
| 05 | [code-rules](v4/tickets/05-code-rules/prd.md) | done (R1–R4 pass; bite on render.py fails all four; 644 pass, ruff + mypy clean) | – | 1 |
| 02 | [single-lock](v4/tickets/02-single-lock/prd.md) | done (3 interleaving tests failed on HEAD, pass after; held lock → exact text, note unchanged; 653 pass, ruff + mypy clean) | 01 | 2 |
| 03 | [model-test](v4/tickets/03-model-test/prd.md) | done (ci ~55 s; deep 500 examples pass in 561 s; each of 5 lock removals finds a counterexample); CI green on 3 OSes × 2 Pythons (run 47626018629) | 01, 02 | 3 |
| 04 | [stress-test](v4/tickets/04-stress-test/prd.md) | done (5 consecutive local passes, 37.5–39.8 s; bites: one-attempt retry → git add failed on index.lock, no lock → w0-line3 lost; Stop race fixed in git_utils); CI green on 3 OSes (run 47626018629) | 01, 02 | 3 |
| 08 | [dailynote-atomic](v4/tickets/08-dailynote-atomic/prd.md) | done (triggered by 03 torn read); 658 pass; User-check (Obsidian) waived by the user | 03, 04 | 4 |
| 06 | [comment-pass](v4/tickets/06-comment-pass/prd.md) | done (comments 155 full-line + 42 trailing → 12 + 24, all `# platform:`/`# noqa`; R5 bite on render.py fails; MCP tool-schema diff empty; 663 pass, ruff + mypy clean) | 05; after 02–04, 08 | 5 |
| 07 | [mutation-score](v4/tickets/07-mutation-score/prd.md) | done (local WSL run: 1478/1856 killed, 79.6%; per-module table in Amendments; survivors triaged: equivalent or one backlog entry; official run 47630526510 matches) | 02–06, 09 | 7 |
| 09 | [acceptance-bugs](v4/tickets/09-acceptance-bugs/prd.md) | done (5/5 reintroductions fail a check, acceptance.md; R1 tightened after the timeout half slipped through) | 02–06 | 6 |
| 10 | [smoke-driver](v4/tickets/10-smoke-driver/prd.md) | done (pytest -m smoke 1 passed, 4.8 s; bite: append_log_line unregistered → 12 == 13 fails; real setup: doctor all ✅ on 0.5.2, list_tools 13, lint 1 vault-content error (Eru.md 13.5 KB); CI smoke job green on 3 OSes (run 47626018629); Mac smoke passed (user)) | 01–09 | 8 |

## v5: scopes (Erudition 0.6.0–0.6.1; done 2026-12-07)

| # | Ticket | Status | Depends on | Wave |
|---|---|---|---|---|
| 01 | [scope-config](v5/tickets/01-scope-config/prd.md) | done (test_scope + test_manifest 74 pass, junction escape test runs on Windows; bite writable→readable fails 4 shared-path cases; 760 pass, ruff + mypy clean) | – | 1 |
| 02 | [nested-projects](v5/tickets/02-nested-projects/prd.md) | done (test_render_nested 6 pass; bite depth=1 fails 3; real Eru render: ↳ Amblee, ↳ Amblee-Rewrite under Tuncarp, L13 none; 766 pass, ruff + mypy clean) | – | 1 |
| 03 | [mcp-scope-mode](v5/tickets/03-mcp-scope-mode/prd.md) | done (test_server_scope 36 pass incl. junction escape and broken manifest; bite (search filter off) fails the Fitness search; ERUDITION_SCOPE=nope → exit 1, stderr "Known scopes: tuncarp"; personal snapshot from main 0.5.4 identical, bite (list_notes reversed) fails; smoke 15 tools; 803 pass, ruff + mypy clean) | 01 | 2 |
| 05 | [bootstrap-scope](v5/tickets/05-bootstrap-scope/prd.md) | done (test_bootstrap_scope 21 pass; spike: deny keeps linked skills loading → link (Amendments); real claude CLI: build ✅, rerun all ↷, doctor --scope all ✅, removed skill link → ❌ exit 1; bite (no deny) fails 3; personal bootstrap byte-identical to main; 824 pass, ruff + mypy clean; CI bootstrap-smoke --scope ci-scope: see PR) | 01 | 2 |
| 04 | [scoped-hooks](v5/tickets/04-scoped-hooks/prd.md) | done (test_hooks_scope 22 pass: brief, index-note fallback, ≤1.2 KB cap, no renders, no mirror, scope-only lint with its own baseline, commit+push, fixed status strings, session-end launch without CLAUDE_CONFIG_DIR, gate off; scoped digest → one draft "- [[Amblee]] worked on it (auto:session@win) ^11111111aaaa", personal last_run kept, digest_git not called; bite (mirror on) fails; hooks joined the personal snapshot, one intended diff from 0.5.4 (Amendments); 846 pass, ruff + mypy clean) | 01, 02, 03 | 3 |
| 06 | [scope-cli](v5/tickets/06-scope-cli/prd.md) | done (test_scope_cli 12 pass as subprocesses; bite (export takes all Log lines) fails 2; real-vault copy + tuncarp block: `scope show` lists Tuncarp, Amblee, Amblee-Rewrite; 858 pass, ruff + mypy clean) | 01, 03, 04 | 4 |
| 07 | [leak-canary](v5/tickets/07-leak-canary/prd.md) | done (test_canary 14 pass: one sweep of 218 scope-mode outputs over 15 tools in-process + 15×2 over stdio, session-start ×4, stop ×3, session-end + digest, ticket-gate, scope show/export, bootstrap/doctor --scope, files written outside the vault read through links: 0 canaries; all 8 ALLOWED markers reached; 9 bites each leak through their own surface (Scope.readable→read_note, _scope_paths→search_notes, scope_lines→list_pending, read_log_lines filter→recent_log, scope_brief→session-start, scope_skips_mirror→mirror files, scope_status→stop, scope_session_filter→vault, export_log_lines→export files); canary snapshot from `main` 0.5.4 identical but the 02 Amblee line; no leak found) | 03–06 | 5 |
| 08 | [readme-release](v5/tickets/08-readme-release/prd.md) | done (user published 0.6.0 and tagged v0.6.0; `uv tool install --no-cache erudition-mcp==0.6.0` into a temp UV_TOOL_DIR imports 0.6.0; vault pinned to 0.6.0 (Eru 559a0ae), doctor ✅ version 0.6.0; test_readme_examples 2 pass: the manifest block equals what `scope add Acme` writes, all 5 Scopes commands run in a temp vault with the shown `scope show` output; bites: a wrong shown line and a changed manifest block each fail it; `uv build` → erudition_mcp-0.6.0 wheel + sdist, fresh venv imports 0.6.0; 874 pass, ruff + mypy clean) | 07 | 6 |
| 09 | [eru-cutover](v5/tickets/09-eru-cutover/prd.md) | done on both machines. Vault `7a05d01`: tuncarp scope, CLAUDE.scope.md, settings.scope.json, eru-note moved into skills_dir, scope sections in eru-catchup/session-end/note, nested-project location, Eru.md amendment, Tuncarp.md decision + gotcha. wingoat11: `doctor` all ✅ on 0.6.0; `doctor --scope tuncarp` all ✅, `login: logged in to Tuncarp Pte. Ltd.`; work settings.json deny = `Read(//d/GitHub/Eru/**)`, `Edit(//d/GitHub/Eru/**)`, additionalDirectories [] (56 hand rules gone); `claude mcp get eru` env ERUDITION_SCOPE=tuncarp; `scope show` projects Tuncarp, Amblee, Amblee-Rewrite; vault lint 0 errors; term grep over the rendered CLAUDE.md + 11 linked skills 0 hits (48 terms; Claude's own synced skills hold a license FITNESS and a generic list, not vault content); `claude -p "reply ok"` exit 0; a headless call of `mcp__eru__scope_info` returns scope tuncarp (`claude mcp list` won't check an untrusted folder). Mac (tuncarp001s-macbook-air, through a T3 delegate, output checked): 0.6.0 installed; `doctor` all ✅; `doctor --scope tuncarp` all ✅ with `login: logged in to Tuncarp Pte. Ltd.`; deny = Read/Edit(//Users/ralfhernandez/GitHub/Eru/**), additionalDirectories []; `claude mcp get eru` ✔ Connected, ERUDITION_SCOPE=tuncarp; `scope show` Tuncarp, Amblee, Amblee-Rewrite; term grep over the work CLAUDE.md + linked skills 0 hits (46 terms) | 08 + user publishes 0.6.0 | 7 |
| 10 | [smoke-run](v5/tickets/10-smoke-run/prd.md) | done on both machines. `pytest -m smoke` 1 passed on 0.6.0 (15 tools). Headless work session 650bcba4 in Tuncarp-Playground: catchup used Amblee + recent_log; the probe was declined, then on request `list_notes 02-Areas` and `read_note Memory/user_profile.md` refused and searches returned only scope + shared notes; objective added then removed; Log lines `[[Tuncarp]] Tested the work account's scope guardrail…` and digest draft `[[Amblee]] Added 'v5 smoke check'… (auto:session@win) ^650bcba4daf6` approved. Transcript grep: 4 hits, all `Japanese`/`Piano` from the shared `Memory/working-style.md` description (a search for Fitness matched it). User's call: generalise it; that and `System/Note-Interface.md`'s examples no longer name personal areas or projects (vault `4714a80`; shared files 0 hits). Re-run session: searches for Fitness, Japanese, piano and job search return only scope notes, tool results hold no personal word, grep 0 hits. Bite: a personal transcript that read Fitness.md → 68 hits; synthetic tool/skill/hook/refusal transcript → 0 hits. Personal session-start injects `# Current (rendered …)`, doctor 10 ✅ 0 ❌. Mac (delegate, output checked against the synced vault): `pytest -m smoke` 1 passed; headless session 2979af97: catchup read Amblee and skipped the Daily; `list_notes 02-Areas` and `read_note Memory/user_profile.md` refused; the Fitness search hit two scope notes holding "fits" (FTS stemming); objective added then removed (grep finds none); `[[Amblee]]`/`[[Tuncarp]]` Log lines 42–45 incl. digest draft `^2979af975f67`; transcript grep 0 hits (46 terms). Headless allow rules blocked the skill's compound `erudition lint` call (an allow-list detail of `claude -p`, not Erudition) | 09 | 8 |

## v6: accounts, zones and grants (Erudition 0.7.0; signed off 2026-12-08, building sequentially from 2026-12-08)

| # | Ticket | Status | Depends on | Wave |
|---|---|---|---|---|
| 01 | [access-model](v6/tickets/01-access-model/prd.md) | done (test_access 161 pass incl. v5 parity over all 20 lifted cases, junction/symlink refusal, plan example under jsonschema 4.26; bite (grants before deny) fails 4; `/code-review` on PR #51: 9 findings (6 important) fixed, each with a test that fails on the pre-fix code (11 fail); 1074 pass, ruff + mypy (darwin/linux/win32) clean) | – | 1 |
| 02 | [account-resolver](v6/tickets/02-account-resolver/prd.md) | done (test_access_account + test_access_lock 33 pass: every resolution branch, manifest edit can't change the account, narrowing, each LockProblem → `access not approved for this account: ask the user`, widened live table answered from the lock, cache reload on mtime; bite (table_for reads the live manifest) fails 7; test_hooks_scope account tests pass with an approved lock (3 updated to the v6 contract, see prd); `/code-review` on PR #52: 8 findings (6 important) → 7 fixed, each with a test that fails on the pre-fix code (8 fail); the 8th (no `access approve` CLI on main until 05) is the planned upgrade order; 1116 pass, ruff + mypy (darwin/linux/win32) clean) | 01 | 2 |
| 03 | [enforce-everywhere](v6/tickets/03-enforce-everywhere/prd.md) | done (server_scope + hooks_scope + digest* + refusals 159 pass on the v6 fixture: shared/reference write → `tuncarp has no grant to write this path`, user_profile/missing/denied/`.erudition` reads give one text, shared/kioku write + log allowed, Fitness and NoSuchProject log refusals alike, list_notes → Tuncarp + Kioku only, one refusal-log line per refusal with its full rule, 1 MB trim keeps the newest, lock deleted mid-session → `lock: missing`, scoped Stop holds a changed access.lock or manifest while personal Stop commits it, scope_info shows `Deny entries: 1` and no path; digest drop count in the canary sweep; personal + canary snapshots `diff -r` empty; bites (write check off → write test fails; zone in refusal text → same-text test fails); eval grep empty; `/code-review` on PR #53: 10 findings (8 important) → 9 fixed, each with a test that fails on the pre-fix code (10 fail), the remaining one (custom personal folder without a lock is refused) declined as 02's fail-closed identity; 1145 pass, ruff + mypy (darwin/linux/win32) clean, snapshots still identical) | 01, 02 | 3 |
| 04 | [provenance](v6/tickets/04-provenance/prd.md) | done (test_provenance 17 pass: each write tool stamps a shared/kioku note, a new or frontmatter-less note gets only the key, own professional zone unstamped, second professional zone stamped, sorted union never duplicated, personal writes unchanged and keep the key, tag round-trips through format/split, a tuncarp Log line for Amblee is `(manual, tuncarp)`, `source="manual, acme"` refused, a tagged draft keeps `, tuncarp` when approved or edited, lint L15 flags `nobody` in touched_by and a Log tag, no L5 on tagged lines; bite (no stamp in str_replace_in_note) fails 3; personal + canary snapshots `diff -r` empty; `/code-review` on PR #54: 7 findings (5 important) all fixed, each with a test that fails on the pre-fix code (5 fail); 1167 pass, ruff + mypy (darwin/linux/win32) clean) | 03 | 4 |
| 05 | [access-cli](v6/tickets/05-access-cli/prd.md) | done (test_access_cli 31 + test_prescan 11 pass as CLI subprocesses: migrate on the sanitised v5 fixture keeps every decide answer on the v5 truth table, comments and [hosts.*] byte for byte, rerun and per-scope `shared` refused; approve / purge --apply / scan with hits without a TTY exit 2 and change nothing, approve diff one line per change, regenerate spied once with the lock sha, work CLAUDE_CONFIG_DIR refused, lock sha256 = canonical(); clean Kioku share exit 0 with no prompt, email + personal-title hits listed (pty "n" exit 1, `--yes` writes), commit-message, secret-name and phone hits; transcript_grep --account tuncarp: shared note title 0, 02-Areas title 1, repo folder name 0; scope add Acme validates against json_schema(); show --path read ✗ with its rule, 3 refusals counted; export takes the touched shared/kioku note; purge lists exactly the tagged lines and stamped notes, --apply keeps every note; bites: purge without --apply writing fails the unchanged-tree test, skipping commit messages fails the commit-message test; temp copy of the real vault: migrate --dry-run exit 0 (only [scopes] removed, [access]/zones/account appended), access show tuncarp exit 0 and named the missing lock (fixed to say so); personal + canary snapshots `diff -r` empty; 1208 pass (README scopes test strict xfail until 08), ruff + mypy (darwin/linux/win32) clean) | 01, 02, 03, 04 | 5 |
| 06 | [repo-guard](v6/tickets/06-repo-guard/prd.md) | ready | 01, 02, 04, 05 | 6 |
| 07 | [canary-concurrency](v6/tickets/07-canary-concurrency/prd.md) | ready | 03–06 | 7 |
| 08 | [readme-release](v6/tickets/08-readme-release/prd.md) | ready | 07 | 8 |
| 09 | [eru-cutover](v6/tickets/09-eru-cutover/prd.md) | ready | 08 + user publishes 0.7.0 | 9 |
| 10 | [smoke-run](v6/tickets/10-smoke-run/prd.md) | ready | 09 | 10 |
