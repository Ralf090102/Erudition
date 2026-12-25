# The backlog, point by point (v22/05, 2026-12-25)

Every point of `specs/backlog.md` as it stood at 4a03991, found by its first words, with its verdict and what it rests on. The list to say yes to is [backlog-list.md](backlog-list.md).

- **gone**: done, taken into a version or dropped. The commit, ticket or place in the code was looked up on 2026-12-25.
- **fix N**: still so and worth curing; N is the row in "The fixes" below.
- **keep**: still so, rarer, or waiting for what it names. The text here is the text that would stay.
- **delete**: nobody would meet it, or nobody wants it.
- An entry that holds several points says **in parts**, and each part has a verdict of its own.
- "Run" means a probe of 2026-12-25 under pytest with a temp home, not committed. A verdict that names no run and no place in the code, and each one marked "Not run", rests on the entry's own account of how rare the case is.
- Where an entry begins with the name of a private machine or project, square brackets stand in its place.
- Line numbers are those of 4a03991.

## The fixes

| # | What | Size | Files | The test that would fail first |
|---|---|---|---|---|
| 1 | T3 Code's own notices count as prompts the person typed | a day | `erudition/transcript.py`, `erudition/sessions.py`, `scripts/corrections.py` | `test_transcript.py`: a transcript of the eight kinds of notices gives no typed prompt and no draft; `test_sessions.py`: none is "Your prompt" |
| 2 | The note, Objectives, Memories and Settings keep what they first showed | a day | `erudition/ui.py`, `erudition/ui_static/note.js`, `objectives.js`, `memories.js`, `settings.js`, `scripts/ui_checks/views.py` | a page check: a note changed on disk, and one whose access was taken, change on the open page |
| 3 | "How it got here" names a subagent "Subagent" and files by their whole path | small | `erudition/loadtree.py`, `erudition/ui_static/loadtree.js` | `test_loadtree.py`: a subagent of a skill has the skill's name, and a file of the thread's repo its path in the repo |
| 4 | While an install runs, the page says "Erudition has stopped" and Home says nothing | small | `erudition/updates.py`, `erudition/home.py`, `erudition/ui_static/server.js`, `health.js`, `waiting.js` | `test_updates.py`: the state "installing" is an item on Home; a page check for the bar |
| 5 | What an upgrade says at its end is unclear or wrong | small | `erudition/upgrade.py`, `erudition/updates.py` | `test_upgrade.py`: the last lines name the accounts' own commands, and `bootstrap` only when the hooks differ |
| 6 | The access page doesn't say beside Apply that nothing has changed yet, and offers Log where it does nothing | small | `erudition/ui_static/access.js`, `erudition/accesspage.py`, `scripts/ui_checks/settings.py` | a page check: the line stands beside Apply; no Log box for a zone without a project |
| 7 | A work session's harmless command is refused because it has the words "python" and an access module's name in it | a day | `erudition/guard.py` | `test_guard_python.py`: `grep -rn "python" . \| grep access_plan` passes, and every form that runs the module stays refused |
| 8 | "Keep" on a memory can say "busy" though it was kept | small | `erudition/memoryuse.py`, `erudition/ui.py` | `test_memoryuse.py`: with the list's files held after the write, the answer says that it was kept |
| 9 | The Story shows housekeeping commands and folds others that it should fold | small | `erudition/commands.py` | `test_commands.py`: one row for each command named in the entry |
| 10 | `bootstrap` can write a settings file that holds only Erudition's part, and overwrites a change of the manifest made meanwhile | a day | `erudition/bootstrap.py` | `test_bootstrap.py`: a settings file that is held for one read keeps the person's own keys; a manifest changed between the read and the write is not overwritten |
| 11 | `doctor` says all is well while every hook is switched off | small | `erudition/doctor.py` | `test_doctor.py`: `disableAllHooks`, an `async` guard and a settings file that isn't UTF-8 each give a line |
| 12 | `bootstrap` tells an account set up long ago to log in, and its dry run hides what it would change | small | `erudition/bootstrap.py` | `test_bootstrap_scope.py`: no "Log in" when the account has a login; the dry run names the settings |
| 13 | `erudition zone add` takes a path that isn't there without a word | small | `erudition/access_cli.py` | `test_access_cli.py`: the answer names the missing path |
| 14 | Temp files of a killed run stay for good | small | `erudition/dailynote.py`, `erudition/memories.py`, `erudition/memory_sync.py` | `test_memories.py`: an hour-old leftover of each kind is removed at the next write |
| 15 | Four walks over the vault still go through Windows' junctions | small | `erudition/logline.py`, `erudition/search_index.py`, `erudition/server.py` | `test_logline.py`: a junction that leads in a circle is not followed (Windows only) |
| 16 | Dropped: the case is caught already (`erudition/roadmap.py:50`; run on 3.11 and 3.13) | | | |
| 17 | A crafted text stalls the scan before an approval | small | `erudition/access_plan.py` | `test_prescan.py`: 20,000 signs of brackets and digits are read in under 0.1 s |
| 18 | Test runs fill the disk | small | `pyproject.toml`, `scripts/ui_check.py` | none: one setting, seen by the size of pytest's folder after a run |
| 19 | Six tests are red on every Windows run inside a virtual environment, and a suite started with `&` is red on the Mac and Linux | small | `tests/test_ui_server.py` | the six themselves, on that machine; the Ctrl-C tests in a suite started with `&` (the test's child sets its own handler) |
| 20 | A function nothing calls, and a lost last line break after a purge | small | `erudition/ui_static/health.js`, `erudition/dailynote.py` | `test_access_cli.py`: the Daily still ends in a line break after `access purge` |
| 21 | A personal repo whose name starts with a dot stays open to work accounts | small | `erudition/denyrules.py` | `test_denyrules.py`: a personal repo named with a dot has its rules |
| 22 | No command and no page names a repo that is open to every work account because no zone claims it | small | `erudition/access_cli.py` | `test_access_cli.py`: `access show <account>` names this machine's unclaimed repos |
| 23 | A byte order mark, which Windows' own PowerShell writes, makes the manifest, the note interface and the settings unreadable, and the message doesn't name it | small | `erudition/manifest.py`, `erudition/interface.py`, `erudition/config.py`, `erudition/pins.py`, `erudition/access_plan.py`, `erudition/bootstrap.py`, `erudition/doctor.py` | one test over each reader with a marked file |
| 24 | An older decision that is reworded stays as it was in an open "All" | small | `erudition/project.py` | `test_project.py`: the project's document changes with any decision (a short hash of them all) |

10 (lost data) and 21 (an account that sees too much) are of the two kinds that v22's plan never cuts. 7 and 17 are in files that ticket 08 may touch only when the coordinator lists them. 7 and 21 change what a work account may do or see, so they wait for the user. 17 and 23 touch `access_plan.py`.

**Read again.** A blind reader judged twenty points; five came out otherwise, so all 158 to delete were read again by two more, one of them on Windows. What they found is worked in below, marked "(second reading)". Along with 6 goes a sentence that the ticks above aren't applied yet; along with 8, that Keep says "There is no such memory" of one that is held; along with 14, making one function of the two check-and-replace ones if that comes out shorter; 21 takes in only dot folders that hold a `.git`.

## The first four lines

- "`erudition doctor --json`: moved" → **gone** · `erudition/doctor.py:1005`, v7/02.
- "Automatic install of third-party skills" → **gone** · dropped 2026-12-09. Its "shape to revisit" (skills pinned by hash) was never asked for.
- "Obsidian install/verification in" → **gone** · dropped 2026-12-09; `erudition/bootstrap.py` has no such step.
- "Redaction module" → **gone** · v3/02, `erudition/redact.py:39`.

## From v3

- "Nightly lint + size-budget report" → **delete** · the Stop hook and the page's Health show lint findings since v3/08 and v13/03.
- "Weekly stale-project report" → **delete** · not built, never asked for again; the project page says when a project was last touched (v17/11).
- "Weekly/monthly synthesis from Logs" → **delete** · not built, never asked for again.
- "Codex sessions as a source" → **keep** · Another provider's sessions as a source: once one is in use. (One line for this, "A second provider's adapter" and the two second-model reviewers.)
- "Baseline counter" → **gone** · `erudition/digest.py:417`.

## From the 2026-12-05 architecture review

- "Deepening candidates, pick one" → **gone** · `erudition/dailynote.py:88` (v4/08), one loader and the split hooks (v19/08), digest state in `erudition/digest.py:349`.
- "Atomic writes for authored Daily notes" → **gone** · v4/08, `erudition/logline.py:274`.
- "Lock tests are single-process only" → **gone** · v4/03 and v4/04.

## Project brief at session start in code repos

- "Today a session in a code repo" → **delete** · the scoped half is v5/04; a personal session in a repo gets hints and pointers since v20/04 (`erudition/hook_inputs.py`), which is the measured form of the same wish.

## Auto-approve digest drafts

- "Decide at the Eru v2.1 4-week readout" → **keep** · 2027-01-02: count how many digest drafts were discarded and edited (`erudition digest --stats`), then decide whether drafts go straight into the Log.

## From the 2026-12-05 council on archive and one-shot work

- "Correction mining" → **gone** · v21/16 and v21/17.
- "Evidence, 2026-12-06" → **gone** · counted anew in v21/16.
- "Transcripts expire after 30 days" → **gone** · fixed 2026-12-06 in the vault's settings, by the entry; the later count in v21/16 read December's transcripts.
- "Design input (pstack" → **gone** · used by v21/17.
- "`check.md` verdict files" → **delete** · not built. Its first use is met by other means: lint findings show at Stop and in Health, and nobody has missed the rest since 2026-12-06.
- "`search_notes` with the archive" → **gone** · `erudition/server.py:422`, `include_archive`.
- "Split candidates from v4/06's comment pass" → **delete** · a wish about the code's shape; hooks and access were split as they were worked on (v19/08, v21/19).

## Orchestrator digest

- "Idea: a bot that takes over choosing" → **keep** · A daily message with two or three proposals for the next piece of work. Starts, if at all, after the readout of 2027-01-02; first only the message, and a threat model before any reply may start something.
- "Brain:" → **delete** · said in the line above.
- "Mouth:" → **delete** · said in the line above.
- "Hands (later)" → **delete** · said in the line above.
- "Ship order" → **delete** · said in the line above.
- "Required ticket, threat model" → **delete** · said in the line above.
- "Note: the existing `list_pending`" → **delete** · a detail of a plan that doesn't exist yet.

## From v5 planning

- "Nested project folders" → **gone** · v5/02.
- "`erudition scope remove`" → **keep** · A command that takes an account or a zone away. Today it is done by hand, and an account taken out that way keeps the access it last had; build it after the first real offboarding. (`erudition/access_cli.py` has no such command.)
- "Hiding out-of-scope tools" → **delete** · refusing has been enough since v5/03.
- "Filtering scoped search inside SQL" → **delete** · a scoped search that takes over 0.3 s is noticed by the code itself (`erudition/server.py:464`); none was reported.
- "Nested projects deeper than two levels" → **delete** · nobody has one.
- "`tests/test_prescan.py::test_a_missing_repo" → **gone** · v7/03, `tests/conftest.py:108`.
- "`tests/test_stress.py` flakes" → **gone** · v7/03; what wasn't diagnosed hasn't been written down again since.
- "`tests/test_server_scope.py::test_search" → **gone** · v7/03.

## v6 candidate: flexible access control

- "Drafted into `specs/v6/`" → **gone** · v6.
- "Raised by the 2026-12-08 scope leak" → **gone** · v6.
- "First ticket: the scope applies" → **gone** · v6/02 and v6/03.
- "0.6.5 shipped the resolver" → **gone** · v6/02; `erudition/access.py:1069`.
- "Finer grants" → **gone** · v6/01.
- "`erudition scope show --effective" → **gone** · `erudition/access_cli.py:107`, `access show`.
- "Self-escalation" → **gone** · v6/05: the approved lock counts, not the file.
- "The config is the UI's data model" → **gone** · v21/20 edits it from the page.
- "Rejected for v6: sparse checkouts" → **gone** · dropped in v6.

## From v6 planning

- "Grant expiry" → **delete** · nobody described a need for it, then or since.
- "A session-start line counting refusals" → **delete** · `access show` and `doctor` show them.

## Left from v6 at close

- "Windows install, bootstrap and smoke steps" → **gone** · v6/10; `specs/v6/plan.md:144`.
- "v6/10 step 7 on Windows" → **delete** · a check of version 0.7, whose rules were rewritten in v21/19 and tested on that machine.
- "v6/10 cross-machine" → **delete** · the same.
- "v6/09 vault docs" → **fix in the vault** · (second reading) the interface note names neither `touched_by` nor the account's tag on a Log line: two sentences, from the personal account.
- "v6/09 on the Mac: confirm" → **gone** · (second reading) `erudition/access.py:1035`, and the rerun in v6/10's row of the board; the machine's name was settled in the manifest on 2026-12-25.

## From the v6 smoke run

- "`access export <zone>` copies every note" → **gone** · v7/01.
- "The rendered work CLAUDE.md lists zones" → **gone** · v7/06, `erudition/hook_start.py:223`.

## From the v6 Windows smoke run

- "Fixed in 0.7.4" → **gone** · 54b2f70, `erudition/guard.py:337`.
- "The fresh-eyes probe quoted personal note" → **in parts**
  - the specs → **gone** · (second reading) 32ecb1d.
  - old Log lines of 2026-12 → **delete** · for the personal account to rephrase or leave.
- "[A repo of the owner's] (owner" → **fix 22** · (second reading) unclaimed by design, but nothing shows it: the table lists what zones claim (`erudition/accesspage.py:88`), and an approval names a repo only when it opens it (`erudition/access_plan.py:706`). Whether this one is claimed or shut is the user's to say.

## v7 candidate: 0.8.0

- "Planned into `specs/v7/`" → **gone** · v7.
- "Plan with `/ticket`" → **gone** · v7.
- "Link-derived read access" → **gone** · v7/04.
- "`erudition doctor --json`. Machine-readable" → **gone** · v7/02.

## From the gstack/astack audit

- "git-guard covers non-git destructive commands" → **keep** · Stopping `rm -r`, a dropped database table or a cloud deletion: only after a real near-miss.
- "A second-model reviewer in" → **delete** · the same wish as "Codex sessions as a source", kept there.

## Scoped lint

- "`erudition lint` read-only in a scope" → **gone** · v21/22.

## From v8 planning

- "A second-model (Codex account) reviewer" → **delete** · kept in one line with "Codex sessions as a source".
- "Installing from a hook or from doctor" → **gone** · rejected in v8; the Install button is v21/10.
- "`bootstrap --project`" → **delete** · no second project has asked for the release flow.
- "Hash-pinned installs" → **gone** · v21/08, `erudition/pins.py:264`.
- "GitHub Release objects" → **delete** · still nothing reads them.
- "Required checks in `strict` mode" → **delete** · the red it waited for hasn't come up twice.

## auto:git counts worktree branches

- "`auto:git` lines count only" → **gone** · v9/02, `erudition/gitsource.py:135`.
- "a worktree branch's commit counts" → **gone** · v9/02.
- "a deleted branch keeps its commits" → **gone** · v9/02.
- "a cherry-picked or rebased copy" → **gone** · v9/02.
- "two distinct commits with the same" → **gone** · v9/02.
- "a GitHub squash merge pulled" → **gone** · v9/01 and v9/02.
- "`--dry-run` reports what the real run" → **gone** · v9/02.

## Digest summariser eval

- "T1. No draft for work" → **keep** · No draft for a session that did nothing, or whose work the day's Log already has. Decide with the count of 2027-01-02; the private harness miscounts trivial sessions, so mend its rule first. (`erudition/digest.py:42` skips only sessions that logged themselves.)
- "T2. Keep each draft" → **gone** · v9/03.
- "T3. `record_for_llm`" → **keep** · The digest sometimes takes a side item or the wrap-up for a session's main work, since the last reply is cut first (`erudition/transcript.py:341`). Needs the private eval to judge a change.
- "T4. Summariser default environment" → **gone** · v10/01, `erudition/manifest.py:49`. The harness stays private by decision.

## From the v9 smoke run

- "Fixed in 0.10.1. `upsert_log_line`" → **gone** · cbe8627, `erudition/logline.py:233`.
- "Fixed in 0.10.1. The digest's run lock" → **gone** · cbe8627, `erudition/digest.py:349`.

## Left from v9 at close

- "Done 2026-12-12" → **gone** · 0.24.1 (23ac958) has long replaced that version.
- "Fixed in 0.10.1. `bootstrap` doesn't" → **gone** · cbe8627, `erudition/bootstrap.py:1227`.

## From the digest prompt climb

- "T1, now with the trivial rule" → **delete** · said in "T1. No draft for work".
- "The eval's trivial rule miscounts" → **delete** · said in "T1. No draft for work".
- "main_work is a record question" → **delete** · said in "T3. `record_for_llm`".
- "Outcome states the result's meaning" → **keep** · A next round on the digest's prompt: the outcome says what the result means first, with at most one reference (the owner's preference, 2026-12-11).

## From the v11 deletion probe

- "`bootstrap._toml_string` writes" → **gone** · v21/05, `erudition/bootstrap.py:767`.
- "`resolve_pending` drops" → **gone** · v21/05.
- "The share prescan skips a file" → **gone** · v21/05, `erudition/access_plan.py:555`.
- "The git guard refuses a commit after two" → **keep** · in the line "What the guard refuses without need" (see v21/27's entries). Run: still refused.

## v11 ticket 13, the smaller test suite

- "Finish the test floor" → **delete** · the branch holds 1,875 tests of December's middle; the suite has been rewritten in large parts since, and the proof takes 20 hours.

## Left from v10 at close

- "Mac, first real draft on 0.11.0" → **delete** · a check of a version that thirteen later ones replaced.
- "[The Windows machine] checks after the 0.11.0" → **delete** · the same.

## From v12 planning

- "Template git fixtures" → **delete** · the parallel run (v12/03) was enough.
- "Hook import time on Windows" → **keep** · Each hook pays for what it imports, most of all on Windows. Measure before the next module joins.
- "An agent-side `pytest -n auto --lf`" → **delete** · a habit, and never this repo's work.
- "The ticket gate sorts versions" → **gone** · v21/05, `erudition/gate.py:71`.

## From the UI/1.0 council

- "Settled by v21/28 and v21/27" → **gone** · v21/27 and v21/28. Run: `grep -n access.lock erudition/guard.py` passes.

## From v13 planning

- "The home screen as a desktop app" → **delete** · the same wish stands in v22's own line, kept there.
- "The home screen on a phone" → **delete** · the same.
- "Editing access from the page" → **gone** · v21/19 and v21/20.
- "One shared way to load config" → **gone** · v19/08.
- "First run for a stranger" → **keep** · What a stranger's first run lacks: v22/04 measures it, the launch plan cures it (`erudition init`).
- "A real design for the home screen" → **gone** · v17/02.

## After v15

- "Changing what is in the context" → **gone** · v16/07.
- "Searching T3 Code threads from the page, and" → **gone** · dropped in v17 (D11): T3 Code searches its own threads.
- "A second provider's adapter" → **delete** · kept in one line with "Codex sessions as a source".
- "Approving access changes in the page" → **gone** · v21/20.
- "One check-and-replace function" → **delete** · both work; it would only please a reader of the code.
- "The vault's own Stop" → **gone** · `erudition/git_utils.py:389` checks for a merge, a conflict and the branch.

## From v16 planning

- "A subagent's own context window on the page" → **gone** · v21/14.
- "Removing a built-in tool" → **gone** · dropped in v16 (D10).
- "Removing one message or tool result" → **delete** · Claude Code has no way to do it.
- "Changing user-level context settings" → **gone** · dropped in v16 (D11).
- "Fixed in 0.17.2. The split cache" → **gone** · 980a591.
- "Context-setting change records" → **gone** · v21/05, `erudition/contextsettings.py:429`.

## From the v15 smoke run sweeps

- "`tests/test_thread_hook.py`'s wall-clock" → **gone** · 9001178 gives each limit 10 s of slack for a busy machine (`tests/test_thread_hook.py:50`). Not run under load.

## Left from v15 at close

- "Ctrl-C on Windows ends" → **gone** · run on Windows in v21/09 (`specs/v21/evidence/install-windows.md:18`) and mended in v21/01.

## From v17 planning

- "Searching T3 Code threads from the page (S1)" → **gone** · dropped in v17 (D11).
- "A subagent's own context window (S2)" → **gone** · v21/14.
- "Approving and editing access from the page (S3)" → **gone** · v21/20.
- "The page as a desktop app (S4)" → **delete** · kept in v22's own line.
- "Unlinking a machine from Settings" → **delete** · T3 Code links and unlinks machines; v22/06 brings a removal for the machines that Erudition pairs itself.
- "A whole-vault graph" → **delete** · Obsidian has one; nobody asked again.
- "More built-in themes" → **delete** · a theme of one's own can be added in the vault.
- "Editing Why, State and Decisions" → **delete** · "Open the note" is one click away; nobody asked again.
- "The other separations drawn in planning" → **delete** · the ruler was picked.
- "Adding an objective or an inbox line" → **gone** · v19/01 and v19/02.
- "What a compaction dropped (suggested" → **gone** · v21/13.
- "Memory hygiene (suggested" → **gone** · v21/15.

## Digest drafts from T3-relayed messages

- "Fixed 2026-12-22 (ships with 0.19.0)" → **gone** · 82526a1. What T3 Code writes without that header is fix 1.

## From v18 planning

- "unslop's option B" → **delete** · the labels were never called too small.
- "The council's order after v17" → **gone** · all four are done (v19, v20, v21/15 to v21/17).

## Asked for v19

- "A roadmap on the project page" → **gone** · v19/03.
- "Commands and a peek" → **gone** · v19/04 and v19/05.

## From v19 planning

- "Approving and editing access from the page stays" → **gone** · v21/20.
- "D, context depth, is v20" → **gone** · v20/03.

## From the v19 review

- "Between v19 and v20, a cleanup" → **gone** · v19/08.
- "Taken into v20/01, all but the title" → **gone** · v20/01; the title takes a typed prompt first (`erudition/sessions.py:1474`).
- "Signing out within 6 s" → **gone** · v21/05, `erudition/ui_static/settings.js:277`.
- "`redact`'s assignment rule" → **gone** · v21/05, `erudition/redact.py:39`. Run: 20,000 signs in under 0.01 s.
- "A repo's own git config can lie" → **gone** · 45c962c, `erudition/denyrules.py:224`.
- "`log.js` exports `storyPart`" → **gone** · used now, `erudition/ui_static/thread.js:14`.

## From v19/08, the loader

- "The MCP server reads an `erudition.toml`" → **gone** · v21/05, `erudition/server.py:56`: only for the personal account.
- "A vault with a `manifest_path`" → **keep** · A vault whose config names another `manifest_path` has no accounts, no pin and no mapped projects for `access`, `bootstrap`, `upgrade` and the guard. Support it or take the key out before strangers install Erudition.
- "A session-start judges the version pin" → **gone** · (second reading) a0fef36: the pin is read after the pull (`erudition/hook_start.py:89`). The host and an account's brief go by the older manifest on purpose.

## From v20 planning

- "What a compaction dropped, and" → **gone** · v21/13 and v21/14.
- "Inputs in area notes: \"areas after" → **keep** · Declared inputs in area notes: after the look of 2026-12-30.
- "The walk test reads the comparison's numbers" → **delete** · the page shows the comparison; nobody has built or missed the test.
- "A relayed message as the thread's title: what" → **gone** · a typed prompt comes first (`erudition/sessions.py:1474`); only a thread nobody typed in is named by what was relayed.

## From v20's smoke run

- "An agent can't upgrade the Windows machine" → **gone** · v21/09 and v21/26.
- "`scripts/ui_check.py` in parallel parts" → **keep** · The page checks run one after another; five parts at once took a quarter of the time (3.9 minutes for 317).
- "What to do with a macOS job" → **gone** · decided 2026-12-25; `CLAUDE.md`, "Flakes".

## From v21 planning: taken

- "01, 02, 25: a page" → **gone** · v21/01, v21/02, v21/25.
- "03: the project page's size" → **gone** · v21/03.
- "05: signing out drops" → **gone** · v21/05.
- "07 to 10, 26" → **gone** · v21/07 to v21/10, v21/26.
- "11: dependency updates" → **gone** · v21/11.
- "13: what a compaction" → **gone** · v21/13 to v21/15.
- "16, and 17" → **gone** · v21/16 and v21/17.
- "19, 20: editing access" → **gone** · v21/19 and v21/20.
- "27: the guard's refusal" → **gone** · v21/27, v21/21, v21/22.

## From v21 planning: left out

- "Closing the race between" → **keep** · "Compact now" can meet a question that opens at that moment; T3 Code's `thread send` can't refuse then. Take it up when it can.
- "Contradictions between memories" → **delete** · needs a model and would often be wrong.
- "Making a zone from the page" → **delete** · done a few times in a vault's life, and the command does it.
- "Alerts and one-click install for other projects" → **delete** · the same wish stands in v22's own line, kept there.
- "Sounds, pop-ups and live Health" → **delete** · nobody asked again.
- "A setting for the routine commands" → **delete** · fix 9 mends the list itself.
- "A guard for `rm -r`" → **delete** · kept once, under the gstack audit.
- "Inputs in area notes: after" → **delete** · kept once, under v20.
- "A relayed message as the thread's title, unlinking" → **delete** · a list of entries judged above.

## Found while building v21

- "`transcript.py` takes notices" → **fix 1** · Run: all eight kinds of notices count as typed prompts (`erudition/transcript.py:41` knows only the relay header; `scripts/corrections.py:54` has the pattern).
- "A `.git` file that points at another repo's" → **delete** · needs someone to build such a folder on purpose, in a shell that could read the other repo anyway.
- "(`digest --stats` and `cli.account_refusal`" → **delete** · still so (`erudition/digest.py:382`, `erudition/gate.py:39`), but only a person who runs the digest by hand in a repo with a planted file would meet it.
- "Small leftovers of v21/05" → **in parts**
  - the last line break after a purge → **fix 20** · `erudition/dailynote.py:250` still deletes it.
  - `healthPanel` → **fix 20** · `erudition/ui_static/health.js:153`, called nowhere.
  - `commands.py`'s docstring → **gone** · the word is no longer in the file (`erudition/commands.py:77`).
- "`access.notes_under` raises before Python 3.14" → **gone** · `erudition/access.py:1211` looks at each folder itself.
- "Four older test files undo" → **delete** · what they write goes to temp paths; no harm was ever seen.
- "Small leftovers of v21/01's last review" → **in parts**
  - the reload waits while the focus is in a field → **delete** · it reloads as soon as the focus moves. Not run.
  - signing out as another version starts → **delete** · the tab is signed out either way. Not run.
  - a goodbye to a frozen server → **delete** · needs a server that is alive and answers nothing. Not run.
  - an inbox line whose undo time a sign-out in another tab cuts short → **delete** · a matter of seconds, in two tabs. Not run.
- "A second Ctrl-C while the page's server" → **delete** · `erudition/ui.py:1771` expects a second one, and the next start recovers from what is left.
- "The Ctrl-C tests depend on how" → **fix 19** · (second reading) agents here start suites with `&`. Run: a time-out after 15 s, and none with a handler in the test's child (`tests/test_ui_server.py:33`).
- "Small leftovers of v21/11's review" → **in parts**
  - an upload time in the year 9999 → **delete** · PyPI sets that time itself. Not run.
  - a push between the clone and the list → **delete** · the next day's run corrects the comment. Not run.
  - "the same publisher" is the repository's name → **delete** · (second reading) it takes both names of an abandoned package, and a release that stands for seven days. Dependency updates trust a repository by its name; someone who takes over a PyPI project and registers its abandoned GitHub name anew would pass.
- "Views that follow nothing" → **fix 2** · `erudition/ui_static/app.js:188`; only home, a project and a thread have `follows`.
- "A line being read moves down" → **delete** · new lines at the top move the older ones; that is what a live list does. Its second point, an objective unticked for a moment, needs a load under way at the click, and the next load corrects it.
- "Small leftovers of v21/02's review" → **in parts**
  - a file that can never be read costs 20 to 70 ms a second → **delete** · nobody notices. Not run.
  - `settings:` stays old when a config folder is deleted → **delete** · the account is gone then. Not run.
  - a turned link leaves an old label → **delete** · cosmetic and rare. Not run.
  - the kept vault takes eight times its text in memory → **keep** · The page's server holds a vault in about 8 times its size (264 MB at 10,000 notes). Look again when a vault gets there.
- "A deleted transcript keeps its last state" → **delete** · until the server restarts, on the page of a thread whose record is gone. Not run.
- "A repo a work account may not see counts as its own" → **delete** · the account's own shell can read that folder already.
- "Small leftovers of v21/25's second review" → **in parts**
  - an open tip closes → **delete** · one hover opens it again. Not run.
  - nothing is said after 15 s when one question fails → **delete** · the next question is answered. Not run.
  - the card of a deleted project → **delete** · a stretched card, once. Not run.
- "A test run that crosses midnight" → **keep** · A test run that crosses midnight can fail: eight test files read the day when they are loaded. One clock for a whole test would end it.
- "An old decision that is reworded" → **fix 24** · (second reading) Run: the list changed, the project's document didn't (`erudition/project.py:100`).
- "Rare forms the guard's reader leaves open" → **in parts**
  - the vault read by `git grep`, `du -a`, a shell fed by `<(…)`, `source /dev/stdin`, `trap`, a function's own words, quoted `xargs` → **gone** · v21/27. Run: all refused.
  - `git -C <vault> grep`, `git ls-files | xargs cat`, `os.walk`, `caffeinate sh <<E`, abbreviated git options, names built from variables or escapes → **keep** · in the line "What the guard lets through" (see "What still reads the vault from above"). Run: all pass.
- "Small leftovers of v21/28" → **in parts**
  - `fd -e md . <folder>` in the vault → **keep** · in the line "What the guard refuses without need". Run: refused for the vault, not for a folder in it.
  - a slow git's advice to split the command, a question that outlives the refusal, thousands of `git push` in one line → **delete** · nobody writes these. Not run.
- "Some walks on Windows still go through junctions" → **fix 15** · `erudition/logline.py:170` and `:357`, `erudition/search_index.py:294`, `erudition/server.py:154`; `access.py` is done (`erudition/access.py:1211`).
- "`test_ui_server.py` has six failures" → **fix 19** · needs a run on Windows.
- "A repo's file that another program holds open" → **delete** · 5 s on Windows while another program locks a repo's file. Not run.
- "A project whose repo is a junction" → **in parts**
  - the link to itself → **gone** · (second reading) caught at `erudition/roadmap.py:50`. Run on 3.11 and 3.13.
  - folders written with `\\?\` → **delete** · nobody writes a project's folder that way.
- "An auto-commit leaves two rare cases" → **delete** · nothing is lost; the next Stop takes them. Not run.
- "`uv tool upgrade --reinstall erudition-mcp`" → **keep** · `uv tool upgrade --reinstall` fails after an install of Erudition's own, and uv names the setting. Belongs in the README's Recovery section.
- "Commands the Story could call other" → **in parts**
  - the lists of routine and shown commands → **fix 9** · Run: as the entry says.
  - `cat specs/{plan,board}.md` and a `for` loop give no read → **delete** · an agent opens notes with its own tool nearly always.
- "An account's answer takes longer" → **in parts**
  - the time tells how many memories are hidden → **delete** · 6 ms between none and 400.
  - a killed write's temp file → **gone** · `erudition/dailynote.py:158` removes it after an hour. The other two kinds are fix 14.
- "On Python up to 3.12 a work account's" → **delete** · needs a folder that can't be entered for one moment. Not run.
- "Inputs asks the disk about each session's" → **delete** · measured with a disk made slow on purpose.
- "`erudition upgrade --check` could compare" → **delete** · only a file changed by hand in Erudition's own folder.
- "R7 knows the usual ways" → **delete** · a rule for this repo's authors; none of the forms is in the package.
- "The lint at a turn's end compares" → **delete** · two saves within one tick of the disk's clock. Not run.
- "A work account's lint follows links" → **delete** · nobody has called it slow.
- "`bootstrap` still writes a new machine" → **fix 10** · `erudition/bootstrap.py:135` writes without `access_plan.write_manifest` (`erudition/access_plan.py:340`).
- "Two accounts that swap their config folders" → **delete** · nobody swaps two accounts' folders.
- "Two accounts' settings held for over 5 s" → **delete** · needs two files locked at once in the moment of an approval.
- "A projects folder written as a share" → **delete** · nobody here keeps repos on a share.
- "Small leftovers of v21/19's security review" → **in parts**
  - a crafted text stalls the phone pattern → **fix 17** · Run: 20,000 signs take 0.54 s and the time grows with the square; a bound of 40 in the pattern ends it (`erudition/access_plan.py:602`).
  - a repo behind a disk that isn't mounted → **delete** · right again at the next start. Not run.
  - `.mirror-*` and `.memory-*` leftovers → **fix 14** · `erudition/memory_sync.py:285`, `erudition/memories.py:395`.
  - T3 Code's home is denied as written only → **gone** · (second reading) 991e572, `erudition/denyrules.py:766`. Run on Windows with a junction.
  - the memory folder is denied as written, a lost record, `git init` in a linked folder → **delete** · each needs an odd setup. Not run.
  - `bootstrap` refuses a byte order mark → **fix 23** · (second reading) as above.
- "Small ones from v21/22's review" → **delete** · 8 to 17 ms, a home folder of nobody, letters composed two ways.
- "Two ways a work account's lint still tells" → **delete** · tell only whether a file is there, to someone with a shell who sets it up. Not run.
- "A vault that is itself replaced" → **delete** · nobody replaces a vault while a command reads it.
- "A folder that can't be listed is skipped" → **gone** · 299e003, `erudition/lint.py:397`: the lint's answer names the folder.
- "On Windows a launcher whose Python is gone" → **gone** · taken into v22/02.
- "Six tests of `tests/test_ui_server.py` fail" → **fix 19** · the same six.
- "A `current` that another program holds" → **gone** · (second reading) 593c726 and 7f152e7, `erudition/upgrade.py:1379`.
- "Ending the guard's launcher alone" → **delete** · it judges one command and ends.
- "A signal to the guard's launcher" → **delete** · only the session's own user can send one.
- "A command line with a `\` or a `?`" → **delete** · an old version's folder stays a little longer.
- "A home folder of more than about 220" → **delete** · nobody has one.
- "Test runs fill the disk" → **fix 18** · the setting isn't in `pyproject.toml:54`.
- "Story's list of what a summary doesn't name" → **delete** · one line in nine of a folded list.
- "A command that prints several files" → **delete** · `erudition/sessions.py:1823`; the account's own session saw the whole output.
- "Around 2027-02-01: do the four rules" → **keep** · 2027-02-01: count the corrections again with `scripts/corrections.py`. A cause that is still half as frequent as in December gets an automatic check.
- "Two can hold a lock of the access files" → **delete** · needs a process that stops for 5 s between two lines, beside a dead one's lock. Not run.
- "What a page keeps of loaded files" → **delete** · seen with 400 compactions; real threads have a handful.
- "Small ones of the page's loads" → **delete** · each is right at the next question or refused by the server. Not run.
- "Beside a thread that no session has started" → **delete** · until the thread's first session starts; Home is current.
- "Once, a page's server hadn't ended" → **delete** · once in 97 closings, on an overloaded machine.
- "Small ones of the thread's page on Windows" → **delete** · an unreachable machine, short folder names, `pushd` before `cat`. Not run.
- "Small ones of the Story's shell reads" → **delete** · a name shown a little differently in rare commands. Not run.
- "On Windows a guard whose Python was removed" → **gone** · taken into v22/02.
- "Small ones of the sweep before 0.23.0" → **in parts**
  - findings told again after a folder couldn't be listed → **delete** · told twice, once. Not run.
  - a note that may not be read makes every Stop lint all → **gone** · 299e003, `erudition/lint.py:642`.
  - a subagent isn't shown after 40 newer turns → **delete** · it stands in "How it got here".
- "Small ones of the upgrade" → **delete** · each needs a kill or a held file in one moment, and the next run finishes. Not run.
- "A link that leads nowhere for a moment" → **delete** · until the next hook. Not run.
- "An origin changed by a file" → **delete** · nobody moves a repo's address through an included git config.
- "Checks the page's loads still lack" → **delete** · tests of cases that work. Not run.
- "Small ones of a long session's list" → **delete** · chains of 40 to 400 links, and short Windows names.
- "Small ones of the paths of a long session" → **delete** · each only hides a line. Not run.
- "Small ones of an account's lint" → **delete** · a vault just moved away, a home folder of nobody. Not run.
- "What the guard's reader of `find` still" → **in parts**
  - refused though they only count (`awk`, `sed`, `tee`, `tac` and the rest) → **keep** · in the line "What the guard refuses without need". Run: refused.
  - let through (`find … | cat $(cat)` and its kind) → **keep** · in the line "What the guard lets through". Not run.
- "The child of a git that hangs" → **delete** · 5 s in place of 3, beside a git that hangs.
- "Small ones of the memories to tidy" → **delete** · the next question is right; Delete asks first and can be undone for 30 days.
- "Small ones of the commands that open a memory" → **delete** · commands nobody types; at worst a memory is listed as unopened.
- "Small ones of the rules' lint" → **in parts**
  - a hyphen between a client name's words → **gone** · 599a58d, `erudition/lint.py:97`.
  - no space at all, `%20`, bold inside the name, a curly apostrophe, `&amp;` → **keep** · The search for client names misses one written without its space, with `%20`, with a curly apostrophe or with bold inside.
  - the rest (a linked config folder, odd marks, repeated lines, a common word as a term, guessed lines) → **delete** · needs a shell and intent, or costs one line. Not run.
- "Sessions whose folder is gone leave Inputs" → **keep** · Inputs may leave out sessions whose worktree is deleted. The code places such a folder by its repo's name (`erudition/sessionrepo.py:76`), which speaks against the entry: count once more before the look of 2027-01-06.
- "A count can tell whether two hidden paths" → **delete** · needs a transcript written for it, and tells neither name nor place.
- "Small ones of a subagent at work" → **delete** · numbers that stand still for minutes, in one of fifteen. Not run.
- "Small ones of the subagents' files on Windows" → **delete** · a count that is off by one, for short names and junctions. Not run.
- "Small ones of the PowerShell guard" → **delete** · two readers in the code, a message that says a thing twice. Not run.
- "More small ones of the deny rules" → **delete** · too much is closed, never too little, or an account was renamed. Not run.
- "Small ones of an approval (v21/19" → **in parts**
  - an account taken out of the manifest keeps its last rules → **gone** · (second reading) 820935c; `tests/test_access_plan.py:1829`, case "gone": run, passes.
  - links that close a folder too many, an emptied settings file, names that differ in case only → **delete** · nearly all close too much. `.mirror-*` is fix 14. Not run.
- "More Windows spellings the guard lets through" → **keep** · in the line "What the guard lets through". Run on macOS: `C:/../Users/…` passes. Needs a run on Windows.
- "The canary's forms run a Windows machine out" → **gone** · (second reading) 4c7ad0b. Run on Windows with six workers: at most 903 waiting connections of 16,384.
- "More of the guard's rare forms" → **keep** · in the line "What the guard lets through". Not run.
- "Small ones of the update button" → **in parts**
  - "Erudition has stopped" during an install, and nothing on Home → **fix 4** · `erudition/ui_static/server.js:45`, `erudition/updates.py:48`.
  - doctor's older line under "To fix" → **delete** · until doctor runs again.
  - "Erudition has stopped." beside Install → **fix 4** · the same text.
- "Memories asks by a timer of its own" → **fix 2** · `erudition/ui_static/memories.js:40`.
- "What the first move leaves behind" → **in parts**
  - a start while `current` is swapped ends with 1 and a call gets through → **gone** · (second reading) taken into v22/02, rule 1.
  - the rest → **delete** · the move from 0.20 to 0.22, done on both machines (v21/26).
- "\"Keep\" can say busy though" → **fix 8** · the answer is built after the write (`erudition/ui.py:1594`). Not run.
- "More small ones of the rules' lint" → **in parts**
  - a held file with a client's name in its title is named in full → **delete** · in the person's own terminal. Not run.
  - a term with an umlaut saved as `?`, a file named twice `.txt` → **delete** · a slip in the person's own list. Not run.
  - a killed Stop's `.write-*.tmp` → **gone** · `erudition/dailynote.py:158`.
  - a state file that may not be read makes a Stop wait → **gone** · bfffb9c, `erudition/lint.py:1586`.
  - 5,000 everyday words as terms, a second's wait on a slow file → **delete** · nobody does this.
- "PowerShell forms the guard doesn't follow" → **in parts**
  - `FileSystem::` paths, `Start-Process gh -WorkingDirectory` → **gone** · v21/30. Run: refused.
  - all others → **keep** · in the line "What the guard lets through". Run: the ones tried pass. Needs a run on Windows.
- "Settings files that bootstrap and doctor" → **in parts**
  - a held or read-only file, a file that isn't UTF-8, a change between read and write → **fix 10** · Run: a settings file that is held for one read is replaced by Erudition's part alone, and `bootstrap` ends with 0; only its backup has the rest (`erudition/bootstrap.py:117`).
  - `async` and `disableAllHooks`, and `doctor` with a file that isn't UTF-8 → **fix 11** · Run: doctor prints the same lines as for a sound file, and ends in a traceback for the last (`erudition/doctor.py:373`).
- "Rare states of the move and the way back" → **delete** · as "What the first move leaves behind". Not run.
- "A note that was held at one Stop" → **delete** · a finding told once too often. Not run.
- "Small ones of an approval's lines" → **in parts**
  - a repo whose name starts with a dot is never denied → **fix 21** · Run: of three copies of one personal repo, the one named with a dot gets no rule (`erudition/denyrules.py:294`).
  - repos that open without a line in the approval → **keep** · An approval doesn't name every repo that opens: a linked repo's own place outside the projects folder (3 of 260 made-up tables), or one that opens at a later start because the projects folder was away.
  - thousands of links, names that look alike, a pipe in place of a settings file, a run under another machine's name → **delete** · nobody has these. Not run.
- "A plan of access takes seconds" → **keep** · A plan of access takes about 3 s at 1,500 notes and 10 zones, 9 s at twice that. Cure: keep a zone's path in its comparable form (`erudition/access.py:137`).
- "Small ones of access on the page" → **delete** · the page names the command to use, and counts what it doesn't list. Not run.
- "More small ones of access on the page" → **delete** · each is named by the plan before Apply. Not run.
- "Small ones of the page's server on Windows" → **in parts**
  - `ui-check-*` folders stay → **fix 18** · `scripts/ui_check.py:915`. Needs a run on Windows.
  - six tests that compare a pid → **fix 19** · the same six.
  - a byte order mark → **fix 23** · (second reading) as above.
  - every file held, a paused server → **delete** · the page waits or says so. Not run.
- "Small ones of links that outlive the server" → **delete** · a held file, a step back to 0.22.0, a clock set back. Not run.
- "Small ones of the deny rules on Windows" → **in parts**
  - a manifest with a byte order mark → **fix 23** · (second reading) Run on Windows: `Set-Content -Encoding utf8` writes the mark, and the manifest is "invalid" at line 1.
  - another machine's name, network paths, junctions made on purpose → **delete** · Not run.
- "What the first move to 0.22.0 left unclear" → **in parts**
  - `upgrade --back` and uv's old version → **fix 5** · `erudition/upgrade.py:1142`.
  - `zone add` and a path that isn't there → **fix 13** · `erudition/access_cli.py:285`; only `doctor` tells of it.
  - which session still uses uv's folder → **fix 5** · `erudition/upgrade.py:1429`.
- "Links that close more than they need to" → **delete** · a folder closes, none opens. Not run.
- "A held manifest and a review" → **delete** · needs the manifest locked for a second in the moment of a merge. Not run.
- "A version that was started by a link" → **delete** · only a link that the person made by hand.
- "`upgrade` says that a hook new" → **fix 5** · `erudition/upgrade.py:133`.
- "What the guard's search for tokens" → **keep** · in a line of its own: The search of a commit for tokens doesn't see an alias of git, `git stash pop` or `git apply --index` just before, a UTF-16 file, or a password without a known form.
- "What still reads the vault from above" → **in parts**
  - `cd ~ && grep -r x $PWD` → **gone** · Run: refused.
  - all others → **keep** · **What the guard lets through:** a work account's command that reaches the vault by a way the reader doesn't follow: a folder in a variable, `find ~ … | xargs grep`, `-exec cat`, `git -C <vault> grep`, `os.walk` in code, a loop over `ls`, a program it doesn't know (`rclone`, `rga`, `parallel`), odd Windows spellings, PowerShell built from parts. Run: all pass, as in 0.22.0. The user set the guard's rare forms aside on 2026-12-25.
- "Refused from above the vault though" → **keep** · **What the guard refuses without need:** `cd ~/Projects && git clone <url> .`, `rsync -a host:~/ backup/`, `install -d ~/Projects`, `rg -A 2 / src`, counting a vault's notes through `sort`, `awk` or `tee`, `fd` over the vault, and a commit after `cd $X`. Run: all refused.
- "A mention refused as \"from Python\"" → **fix 7** · Run: `grep -rn "python" . | grep access_plan` and three like it are refused (`erudition/guard.py:221`). It also refused a command of this ticket's own.
- "What a work account's Python code can still" → **keep** · in the line "What the guard lets through". Run: a `subprocess` that starts `erudition access approve` passes the guard. Started with the account taken out of its environment it could count as the personal one, which makes this the gravest form of the line; it needs intent.
- "A damaged file of Erudition other than" → **gone** · taken into v22/02.
- "What 0.23.0's install left unclear" → **fix 5** · `erudition/upgrade.py:133` has no `--scope`; `:1089` and `:1429` as the entry says. Health's 8 s without a line go with fix 4.
- "\"How it got here\" and its subagents" → **fix 3** · `erudition/ui_static/loadtree.js:94`.
- "Small ones of the sweep before 0.24.0" → **in parts**
  - `psread.py` cut off → **gone** · taken into v22/02, which decides what each account's command gets when a file is damaged.
  - Google's Slovak voice names → **delete** · Run: two of three are taken for a key. Nobody here writes them, and the refusal says how to pass.
  - a link after a step back, `git commit --dry-run`, a hand-written guard, a hook with a full path, the boxes for 50 ms, a new folder's first commit → **delete** · each harmless or seen once. Not run.
- "Small ones of the review of access" → **delete** · old findings told once more after a grant; the plan says that it speaks of this machine. Not run.
- "Small ones of the access page on the real" → **in parts**
  - nothing beside Apply, and the Log box → **fix 6** · `erudition/ui_static/access.js:153`.
  - a folder counted as one → **delete** · the plan counts the notes before Apply.
- "What `bootstrap` says for a work account" → **fix 12** · `erudition/bootstrap.py:1214` prints it always.
- "\"The page wasn't ready in 5 s\"" → **gone** · taken into v22/08.
- "A document that is built while threads" → **delete** · 30 ms with 380 threads.
- "An objective is sent to the project's page" → **gone** · taken into v22/08.
- "A start of the page right after" → **gone** · taken into v22/08.
- "The rail says \"0.24\"" → **gone** · taken into v22/08.

## From v22 planning

- "Taken into v22: the guard's gap" → **gone** · v22/02, v22/04, v22/08.
- "A list of every open thread" → **delete** · decided; it stands in v22's plan as a non-goal.
- "An archive in Erudition" → **delete** · decided; it stands in v22's plan as a non-goal.
- "Update alerts for other projects" → **keep** · Not now, by the user: update alerts and one-click install for other projects, a desktop app, a phone (which needs a way in of its own and a threat model).
- "Starting the page at login" → **delete** · decided; it stands in v22's plan as a non-goal.
