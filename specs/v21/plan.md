---
version: v21
status: building
build: orchestrated
---

# v21: Live page, hands-off releases, deeper context, access from the page (Erudition 0.21.0 to 0.24.0)

## Goal

The page is always there and always current, a release reaches both machines without hand work, a thread shows what it lost and what its subagents read, and access can be changed from the page.

## Where it comes from

The user, 2026-12-23: "a huge ticket where it should tackle as much as we can to take advantage of the holidays", after a thread they had just started didn't show in an open page. Three rounds of grilling the same day, every recommendation accepted (Q1 to Q21).

Facts measured that day, on this repo's work account and the running page:

- The last 13 threads of the work account each got a page server on a port of its own, within nine hours. The server of the newest listed the thread as working; a tab opened before it talked to a server that had stopped.
- `/api/home` takes 180 ms at each 30 s poll and reads the whole vault each time. `/api/thread` sends 43 to 101 KB every 5 s, whatever changed. `/api/project` is 94 KB, 57 KB of it old decisions. Inputs answer in 2.5 s first, then 650 ms.
- On 1,000 built notes, finding out whether any changed takes 3 ms and reading them all 153 ms.
- In the last 60 sessions, 466 shell commands read a `.md` file and about 90 calls of the read tools did. Story shows only the second kind. 63% of the 5,681 commands are routine.
- PyPI tells which repository, workflow and environment published each file of a release (its integrity API, asked for 0.18.3 and 0.20.0).

## In scope

| Ticket | What | Release |
|---|---|---|
| 01 address | One address, tabs that reconnect and stay logged in | 0.21.0 |
| 02 changes | "Has anything changed?" for a few milliseconds; the vault is read once for every tab | 0.21.0 |
| 25 live-page | Every open tab follows within 2 seconds | 0.21.0 |
| 03 page-speed | The project page and Inputs, and a check of the speed targets | 0.21.0 |
| 04 story-reads | Story shows what the shell read, and hides routine commands | 0.21.0 |
| 05 small-fixes | Known small bugs with a known fix | 0.21.0 |
| 28 guard-reader | git-guard reads commands as the shell does and refuses a work account what it can't read | 0.21.0 or 0.22.0 |
| 06 release-21 | Docs, sweep, 0.21.0 | 0.21.0 |
| 07 install-facts | Spike: how versions can sit side by side on Windows and macOS | 0.22.0 |
| 08 pins | A pins file, `erudition pin`, who published a version | 0.22.0 |
| 09 versions | Each version in its own folder, a launcher, a check | 0.22.0 |
| 26 move-and-back | The move from today's install, and a way back | 0.22.0 |
| 10 update-button | The page says a version is ready and installs it at a click | 0.22.0 |
| 11 dependencies | Small dependency updates merge on green | 0.22.0 |
| 12 release-22 | Docs, sweep, 0.22.0 | 0.22.0 |
| 13 compaction | What a compaction's summary no longer names | 0.23.0 |
| 14 subagents | A subagent's window and what it read | 0.23.0 |
| 15 memory-hygiene | Memories that say the same, or that no thread opens | 0.23.0 |
| 16 correction-count | Do corrections repeat? Counted before anything is built | 0.23.0 |
| 17 promotion | Only if 16 passes its bar; planned with the user then | 0.23.0 |
| 18 release-23 | Docs, sweep, 0.23.0 | 0.23.0 |
| 19 access-plan | Approve, grant and revoke split into a plan and an apply | 0.24.0 |
| 20 access-page | The same three from Settings | 0.24.0 |
| 21 rule-checks | Unenforced rules get a check or the words "prose only" | 0.24.0 |
| 27 guard-checks | No commit with a token in it; no refusal of a harmless read | 0.24.0 |
| 22 scoped-lint | A work account lints its own notes | 0.24.0 |
| 23 release-24 | Docs, sweep, 0.24.0 | 0.24.0 |
| 24 smoke-run | Both machines, both accounts, and the two outside checks | last |

## Order and cut line

- Releases in this order. A release takes what is merged on `main`; only a ticket that is done and reviewed is merged, so a release may carry a finished ticket of the next one.
- **No ticket starts after 2027-01-03** (Q3). What hasn't started then goes to `specs/backlog.md`, the last release first. 24 runs whatever was built.
- If the personal account's part of 12 can't happen early, 18 goes before 12 (Q5). Versions are numbered in the order they go out, since a release can't be lower than the one before.
- 25, 26 and 27 were split from 02, 09 and 21 after the spec critic; their numbers say nothing of the order.
- 05, 07 and 16 run beside 01; 07 and 16 change no product code. 16 is done before 2027-01-04: transcripts of early December may expire then on an account that keeps them 30 days.

## Decisions

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | One plan, four releases (Q1) | the live page arrives first, and a part that sticks doesn't hold the rest | one release at the end |
| D2 | Built, merged and released without asking, but for two stops: 20 before its merge, and anything that lets a work account see or write more (Q4). 22 is agreed as written (Q21) | the user is away; access is the riskiest write | asking at each release |
| D3 | The page's server keeps one address and stops after 8 hours without use (Q7) | a tab must find the server that comes back; 65 MB of memory is the cost | always on; 10 minutes as today |
| D4 | A login lasts 7 days or until signing out; only its hash is on disk (Q8) | a restart must not end every tab | the key on disk; a new login after each restart |
| D5 | Home, the sidebar, the open thread and the open project follow within 2 seconds. Health and the roadmap are read when opened. No sound, no pop-up, nothing moves while typing or selecting (Q9) | what the user looks at while working | everything live |
| D6 | The page asks "anything new?" once a second. No open stream | `EventSource` can't send the login's header, an open stream holds the server's shutdown and outlives a revoked account; a question costs a few ms | server-sent events |
| D7 | Speed targets, checked on the real vault (Q12): nothing changed → no vault read and no page data; Home under 50 ms; the project page under 45 KB; Inputs asked again under 200 ms. No compression | the answers stay on this machine, so repeated work is the cost, not size | gzip |
| D8 | Story says "Read plan.md · specs/v20", "Searched …" for a search; a vault note opens the peek, a repo file is only named (Q10) | many files share a name; a search brings in only the lines it found | names alone |
| D9 | Routine commands are a fixed list in the code, counted in one line that opens (Q11). Commands that can destroy work (`rm`, `kill`, `git reset`, `restore`, `stash`, `rebase`) are never routine | nothing disappears without a word | a setting; a blacklist by first word, which hid `git commit` behind `git add` |
| D10 | A version may be installed only if Erudition's own release workflow published it, and never an older one but by going back (Q13). Asked of PyPI at `pin` and again at each install | the pins file isn't held for the owner's approval, so the file alone isn't trusted | trusting the file |
| D11 | Alerts and one-click install for Erudition only (Q14) | it has to work here for a few releases first | every non-work project now |
| D12 | After a compaction Story lists what the summary doesn't name; nothing is loaded again by itself (Q15). The words are "not named in the summary" | what a model still knows can't be proved | "forgotten" |
| D13 | A subagent's reads are counted apart from the session's own (Q16) | the look of 2027-01-06 compares with a baseline that had none | one number |
| D14 | Memory hygiene flags near-duplicates and what no thread opened in 60 days; the person decides (Q17) | contradictions need a model and would often be wrong | automatic merges |
| D15 | Promotion is built only if at least three corrections each recur on three days and no rule or skill covers them yet (Q18) | December's count found two, both fixed by hand | building first |
| D16 | From the page: approve, grant, revoke, by a personal login on a server the personal account started; the exact effect is shown first and a change in between refuses it (Q19). Zones are made in the terminal | the riskiest write | the whole of `erudition access` |
| D17 | Every "No" row of the rule audit gets a check or is marked prose only; new must/never lines without either are linted. The guard stops refusing harmless reads. No guard on `rm -r` and the like until there is a real near-miss (Q20) | prose failed each time it mattered | guarding everything |
| D18 | A work account's lint says "can't be checked" of a link it can't follow, whether the note is hidden or missing (Q21) | the answer must not tell that a personal note exists | "points at no note" |
| D19 | Outside checks (Q6): a thread that starts appears in a tab that was open before it, without a reload, ten times out of ten; and a release after 0.22.0 reaches both machines with no pin edited by hand and no script written for Windows | judged by what happens, not by Claude | the test suite |
| D20 | The words L17 looks for are in a file in each account's config folder, not in the vault | the vault must not hold what the rule forbids; versions before 0.24.0 fail on an unknown key of a zone; an account can't test for another's words | `client_terms` in the machine manifest |
| D21 | The steps a work account is refused are done in personal-account threads that the coordinator starts: those listed under "Needed from the user", and no others. The grant's exact commands are shown to the user first | each release would wait for the user otherwise | the user runs them by hand |
| D22 | Changing access from the page is held by what holds `erudition access`: the guard refuses a work agent's plain attempts, and the README says that a hidden one gets through | the terminal has the same limit today; a separate OS user is the real boundary | a one-time word from the terminal |
| D23 | A work login may click Install, which takes only the pinned version that Erudition's workflow published. "Go back" is the personal login's | going back puts both accounts on an older version | both for both |

## Non-goals

Desktop and phone apps; `erudition init`, 1.0 and posting; the orchestrator bot; embeddings; a second-model reviewer (no Codex login yet); inputs in area notes (after the look of 2026-12-30); contradictions between memories; creating zones on the page; closing the race between "Compact now" and a question that opens at that moment (T3 Code's `thread send` can't refuse). Changing how hints work before the look of 2027-01-06.

## Dates that aren't tickets

- 2026-12-30: the hints on real prompts (v20 D12).
- 2027-01-02: whether digest drafts may be approved by themselves (the vault's four-week readout).
- 2027-01-06: hints against the baseline in `v20/evidence/smoke.md` (v20 D11), with the session's own reads only (D13).

## Needed from the user

- **Personal account:** `upgrade`, `doctor`, the manifest and the approve refuse a work account, so each of these is done in a personal-account thread, on the user's word (given 2026-12-23, D21): 06 rule 5; 12 rule 4 (the exact commands are shown first); 16 rule 3; 18 and 23 where the button can't do it; 24 rule 2. In no other case does a ticket use that account.
- **Windows:** reachable from T3 Code on 2026-12-23. 07 and 24 need no Claude session open there but their own.
- **20:** a look at the built page before it is merged.

## Rules for every ticket

- What shows vault data or another account's work asks `AccountView` and joins the sweep in `tests/test_canary_v6.py`.
- The shared test files (the canary sweep, `test_ui_routes.py`, `page_world.py`, `ui_world.py`, the recorded fixtures) may be touched by any ticket: each adds its own functions at a file's end, and the coordinator resolves the merge and records the fixtures again.
- `README.md`, `DESIGN.md`, `DIRECTION.md` and `CLAUDE.md` are changed by the release tickets only; a builder returns the sentences it needs there.
- A time limit in a test is held to the machine's own pace (`tests/pace.py`).
- Several agents test on one machine at once: end only processes you started, each by its own pid, never all that a name or a folder pattern finds.
- **A probe that writes runs inside pytest, from a file in the worktree's `tests/`,** so that `conftest.py` gives it a temp home, and asserts that `Path.home()` is one. A probe run from elsewhere on 2026-12-23 overwrote the machine's own `~/.gitconfig`.
- **Generated shell commands run in a cage only** (`specs/v21/evidence/cage.sb`, macOS `sandbox-exec`): no network, no home folder, no program but a named few and the stand-ins, no write outside its own folder. Stand-ins on `PATH` alone don't hold: on 2026-12-23 `env -i PATH=…` in 28's own check reached the machine's real tools and home.
- Independent checks run side by side in one call, so that a full round takes minutes.
- The repo is public: no private project, account, machine or note name in specs, evidence, tests or commits.

## Amendments

- 2026-12-23, during wave 1: 05 gets a thirteenth fix, keys that begin with `sk_` or `rk_`, which `redact` didn't know (found by 16 in a real prompt).
- 2026-12-23: a wave is merged on a branch of its own (`v21/wave-N`), checked there whole and brought to `main` as one PR.
- 2026-12-23, 07 answered every question on macOS and Windows (`evidence/install.md`): 09, 26 and 12 are amended. Nothing has to be closed on either system, for an upgrade or for the first move, so the last upgrade "the old way" falls away. The package will hold a 108 KB launcher stub for Windows, with its licence. A launcher that finds no version refuses a work account's command in place of skipping the guard.
- 2026-12-23, wave 1: 05's one red run (`test_no_link_is_kept_anywhere`, connection refused) came from another builder's script that ended every page server of any test vault. Ending the server between the link and its opening gives the same failure at the same line. Hence the new rule on ending processes.
- 2026-12-23, 01's first review failed it: a tab that closed or reloaded before it noticed the stop gave its key to whatever held the port. Now a login counts only at the port it was made at, and a leaving tab sends a value that is good for its goodbye alone. It beat logging a tab out whenever it is reloaded while the server is stopped, which would undo D4.
- 2026-12-23, 05's first review failed it: a line break got its new page rule past, and older rules too, so 05 gets 14 (split commands), 15 (no command slow enough to outlast the hook) and 16 (a quoted value hid the git command after it; two of the coordinator's own commits passed that way). All three make the guard stricter and change nothing an account may do.
- 2026-12-23, on the user's word after two failed reviews of 05: its guard part (12, 14, 15, 16) becomes **28 guard-reader**, with another approach: today's checks stay untouched, one real reader stands beside them, and what it can't read is refused for a work account. That covers the class; chasing single forms had grown to 830 lines and didn't end. The other twelve fixes ship in wave 1.
- 2026-12-23, on the user's word: a work account's shell may not read the vault as a whole (28 rule 7).
- 2026-12-23, on the user's word: 01 gets a third round for six small findings, fixed by the coordinator and reviewed by a fresh critic for those only.
- 2026-12-23, 01's third round failed on one point that a fix of the round had broken: text typed in the filter on Memories was lost at a version's change, as that view is drawn anew at each letter. Fixed with four small ones of the same review, and read again by another critic for those only.
- 2026-12-23: 02's timing on the user's own vault moves to 06, after 0.21.0 is installed. No development build runs on the real vault.
- 2026-12-23: 11 is built beside wave 2, since it shares no file with the tickets before it and its live check needs days. It is merged after 0.21.0, as the board says.
- 2026-12-23, 11 changes its way, not its aim. GitHub now blocks `pull_request_target` in public repos by default, the one event that gives a PR's check a token that can write. A daily run from `main` judges and merges in one step instead: no default is loosened, no auto-merge is left on for a commit nobody judged, and no job is added to every PR. A merge can wait a day for it. Updates of actions always wait for a person, as the workflow's own token may not merge them.
- 2026-12-23, 02: "one walk a second at most" (rule 4) holds for the questions. A load always looks afresh, so that what a person just did is on the page; five tabs that load five documents each walk 25 times, about 9 ms a walk at 1,000 notes.
- 2026-12-23, 02's first review failed it on six points: a value shared by two accounts, a transcript that became a link to another account's, access judged otherwise with the kept scan, files in dot folders without a stamp, a file that couldn't be opened for a moment, and tests that couldn't fail. The second review passed it; its four missing tests are in.
- 2026-12-23: 03's live check moves to 06 for the same reason. 03 and 04 are built while 25 is in its second round, and take it in before their reviews.
- 2026-12-23, 02 on Windows: its builder and both critics ran it on a Mac only, and its PR's first run failed about 60 times on Windows. Three faults were real: a question in the same 15.6 ms step of the clock as the last look got the old answer (Python 3.11 and 3.12), a junction that came to lead elsewhere went unnoticed, and a note that was just being replaced made its project "not there". From now on a ticket that compares times or files, or follows links, runs on the Windows machine before its review; on a Mac its tests also run with clocks that move in steps of 15.6 ms.
- 2026-12-23, 04's first review failed it on three points of reading commands: a work account's Story named a hidden file under its own repo after `pushd` or through a link; `git checkout` with a glob or `Makefile` was routine; `cat gone.md | head` said "Read gone.md". Decided with it: a path must pass as written and with its links followed; what the text of a `git checkout` can't decide, its result does ("Updated 1 path from …" is shown); a read that may not have happened is left out, since a wrong row is worse than a missing one. The context data of a work account's thread, which named files outside its repos in full against the README, says "a file" from now on.
- 2026-12-24, 02 on Windows, the rest: with the faults above, a note in use is waited for together and once, a junction counts as a link, and two flaky checks older than the ticket were fixed. One fault came to light on `main` only (Windows with Python 3.15, PR #184): where file times move in steps of 2 s and run up to 16 ms behind, a second save of the same size in one step went unseen. That walks go through junctions, and that a look costs 45 ms there against 9 on a Mac, is a small ticket of its own on Windows (`v21/02-windows-walk`).
- 2026-12-24, 25's second review failed it, with all twelve points of the first closed. New: after the browser's Back a kept button acts on the thread before it; Space let go while Option is held stops every redraw; a project whose two reads take more than 5 s together never appears; "Compact" on Home says "No compaction seen" for every thread but the fullest; a "Reword" that nobody changed shows the note's old line as lost text. The ticket waits for the user's word on a third round.
- 2026-12-24, 03: the 650 ms had other causes than the prd supposes. An unchanged answer built again cost 110 ms; a running session read again from its start cost 635 ms, and any changed note had every session's folder placed anew (3.9 s). Both are gone. Its own review runs before 25 is merged, since 25 waits; the page part is judged again in a trial merge.
- 2026-12-24: 08 is built beside waves 3 and 4, as 11 was: it shares no product file with them. It is merged after 0.21.0.
- 2026-12-24, 28's second review failed it on one point, with the five of the first closed: `find` from above the vault with a pattern for everything in the `.erudition` folder still opens the page's logins, which rule 6 names. 0.20.0 lets it pass too. The rest held: of 351,085 commands none is judged more loosely than by 0.20.0, and no work command ran late. The ticket waits for the user's word on a third round.
- 2026-12-24, the rest of 02 on Windows is built and merged: a look at 1,000 notes there costs 10.5 ms in place of 42 on Python 3.11 (1.3% of a core at one look a second, D6 allows 3), as it takes a file's time and size from its folder's list and asks each file every 15 s. No walk goes through a junction, so notes behind one are no longer listed, as those behind a symlink never were.
- 2026-12-24, 03's first review failed it: when a project's note, or a worktree's `.git`, can't be opened in the moment a session's folder is placed, "belongs to no project" was kept until the server restarts. From now on what is kept follows only from things whose change is noticed. 03 may also touch `sessionrepo.py`, which no other ticket changes, so that folders are placed from the kept notes. Decided with it: a transcript that grew and was changed in its middle too is accepted, since no known program does that.
- 2026-12-24: 15 is built beside, too. It shares two routes in `ui.py` with the others and is merged after 0.21.0.
- 2026-12-24, 08's first review failed it on four points: uv could take another build of the judged version from an index or its cache; five rows of the table of PyPI's answers couldn't fail; the page's Health still said "expected" above the pin; a time limit left out an answer's headers. It also found that git's own words after a failed commit name notes a work account can't see; `write_note` of the released version does the same, and both are mended with 08. For that 08 may also touch `git_utils.py` (`commit_write`), `server.py` (`_after_write`), `ui_static/health.js`, its page check and the canary sweep. The rest of what Windows showed about today's upgrade goes to 09, which replaces it (its rules 9 and 10).
- 2026-12-24: **29 own-programs** is new, a small ticket from 08's run on Windows: a program that lies in the current folder is never the one Erudition starts.
- 2026-12-24, 15's check 5: the work account has 7 memories of its own here, no two of which share more than 1% of their runs, so it finds no group, and its sessions reach back 16 days, so it says "too few to tell". That is right and tunes nothing. The memories the vault holds are looked at on the installed copy after 0.22.0, and the 60% is judged then. The builder's script asked as the personal account; run as a work account it needs that account's own view.
- 2026-12-24, 03's second round: nothing the disk says about a session's place is kept any more; each question places its sessions from the scan's notes and asks the disk again. That also took the first question about Inputs from 18.4 s to 0.4 s in a world of 195 sessions in 150 folders, and from 1.1 s to 0.2 s with 60 sessions. A question asked again there costs 76 ms in place of 31.
- 2026-12-24, to do when 25 meets 03: in `project.js` keep both sides of `P`'s declaration, 03's `unread("earlier lines", kept.error)` and 25's `earlier(doc.path)`.
- 2026-12-24, 08 passed its second review: five versions of uv, eight ways to stall PyPI, nine points to kill a run, 121 cases of a commit against the old code. Four of nine small findings are fixed by the coordinator; three about the mark of a cut-short run go to 09, which replaces it (its rule 9); two about git go to the backlog. It is merged after 0.21.0.
- 2026-12-24, 04's second review failed it: a work account's Story names a file it may not see when a read tool was given a path that starts with `~`, or a relative one while the shell stood elsewhere, since such a path is counted from the session's first folder. None of the 437 file calls in this repo's 57 newest sessions has such a path, but Claude Code takes one and writes it down as given (tried). The shell reader held: no wrong read in 109 results. It stops here until the user has decided on a third round.
- 2026-12-24: 09 is built ahead on 08's branch, as nothing it touches waits for 0.21.0.
- 2026-12-24, 15's first review failed it on four small points: the notes that Erudition gives every session stood under "not opened"; the account's page used the personal words when Memories was opened first; a refused Undo inside "To tidy" said nothing; words with combining marks were split. No way was found to tell an account of a hidden memory. On 280 real sessions 24 of 43 shell reads of a memory don't spell the file out, so such a command now counts for the whole folder.
- 2026-12-24, 03's second review: every point closed but half of one. A transcript whose middle is edited at the same length *and* that gets new lines kept its old counts, which the builder had written down as a limit; the reviewer passes the ticket with that limit accepted. No program is known that does this. The coordinator closed it all the same, as it takes a dozen lines and a few milliseconds: a transcript is read on only while the bytes read before still have the same sum. With it four tests that were missing; all of the reviewer's probes pass. The user is told, as 03 can't be merged before 25 anyway.
- 2026-12-24, 08's second run on Windows passes on both Pythons, the upgrade with a real uv and a killed one among it. It found that a note written under another letter case with an umlaut or a ß was saved and not committed at once: git folds only a to z. `commit_write` now names a note as the disk spells it.
- 2026-12-24, 08's last check on Windows: 80 of 80 ways to write a note in another letter case are right. What was renamed on disk to another case and never committed is told apart by the next Stop, as before. 08 is ready to merge after 0.21.0; its test about a renamed note in a folder with an ß has still to run once on Windows, which the PR's CI does.
- 2026-12-24, 04 on Windows: of 730 spellings of a hidden file 27 (Python 3.11) and 42 (3.15) were told to the account, by 15 kinds of path; 0.20.0 tells most of them in "How it got here" already. All have one cause with the Mac's review: what doesn't look absolute is counted from the session's folder. A third round turns that round (a path has a known place, or none and isn't told); its list is `tickets/04-story-reads/third-round.md`. It waits for the user's word.
- 2026-12-24, 29 is built: `ssh` joined it, a `.cmd` that Erudition starts takes nothing from the current folder either, and git under the MCP server no longer reads the server's own input, which had made every auto-commit there fail on Windows after ten seconds. Its review runs on Windows.
- 2026-12-24, 15's second round is built; its review and its run on Windows are going. A page check of the shell takes a port back a moment after it freed it, so another process of a split run can take it in between ("Address already in use", once): the coordinator fixes it with 25, whose files these are.
- 2026-12-24, 09 is built and green on the Mac: a start through the launcher costs 6.5 to 8.7 ms more (40 allowed), and each point where an upgrade can be killed ends in a whole version. None of its Windows code has run yet; that run and its first review are going. It takes nothing new from the user until 26, which moves an install into the version folders.
- 2026-12-24, 29 also covers Python itself, which 09's builder noticed: the digest was started with `python -m erudition` in the folder of the repo a session was open in, on every system, so a repo's own `erudition` folder was run in its place. It gets `-P` as the page's server has, and R7 asks for it everywhere.
- 2026-12-24: 22 is built ahead too. It shares no product file with the tickets that wait or are in review, but for `cli.py` with 08 and 29, a line each. Its check on the real vault runs on the installed copy at 23.
- 2026-12-24, 03 on Windows: 374 of 381 tests pass on both Pythons with the whole canary sweep, and the seven that didn't were wrong about Windows themselves (how a transcript spells a path; a worktree's `.git` is hidden there). The test without the kept places took up to 581 s, as it asked for all 42 projects, and asks for one now. On that busy machine an unchanged question about Inputs took 198 ms with 60 sessions and up to 489 ms with 200 folders; D6's numbers are for the Mac, and Windows is measured once more on the installed copy, when nothing else runs. A last short run covers what was changed since.
- 2026-12-24, 15's second review failed it on half a point: a memory read as `git -C <vault> diff Memory/…` stands under "not opened", since a path isn't counted from a program's own folder option. The first round had it too, and nobody had looked. The rest is closed, and no account learns of a hidden memory. What a third round has to close is `tickets/15-memory-hygiene/third-round.md`; it waits for the user's word with 04, 25 and 28.
- 2026-12-24: 19 is built ahead as well, on wave 3's branch. It shares only a line of `guard.py` with 28 and one of `access.py` with 29. Its security review comes before its merge, as its eval says.
- 2026-12-24, 03 is on wave 3's branch, green on Windows with both Pythons at `399730b`. That run found that a session which is written to while it is read was read from its start at the next question, 3 to 5 s for one of 50 MB, again and again while it runs. Now a transcript is summed once before the reading and what was added joins the sum afterwards, so it is read on; a question about a long session sums it once in place of twice. This last change ran on the Mac with Python 3.11 to 3.15; Windows runs it in the wave's PR.
- 2026-12-24, 15 on Windows: 555 tests and the whole canary sweep pass on 3.11, and on 3.15 all but one that fails now and then by its own fault. Junctions, clocks in steps and two servers at once are right. Several PowerShell forms that read a memory aren't counted (`$env:CLAUDE_CONFIG_DIR\…`, `gc (gci …)`, `$t = gc …`), which is the second review's fault once more; they are in the same third-round list, and the reader is turned round there: a command that names the folder has opened it unless it is known to list only.
- 2026-12-24, 29 passed its review on Windows: 20 commands beside 28 planted names in four forms each, none of which was started; before the ticket nearly every command started one. The reviewer found one more of the same kind, older than the ticket: the digest took its settings from the repo a session was open in. It takes the machine's now, and runs in the vault (`hook_digest.py` joins the files 29 may touch). A code rule, R8, has every start name its stdin. 08's R7 becomes R9 when it is merged.
- 2026-12-24, 09's first review failed it, and its first run on Windows found one fault: the wheel that was judged is read again before uv gets it and isn't compared once more; a work account's guard lets a command through when the version in use can't start; a session started by another path isn't seen as one; names that only begin as ours are deleted; a folder that is half deleted can get its name back. The launcher costs 8.2 ms on the Mac and 50 on Windows (80 allowed). The second round is being built.
- 2026-12-24, 22 is built. Every rule of the lint is handed an object that holds only what the account may read, so that one written later (21) can't reach the rest. It also ends something older: at the end of a work session the lint could name a folder that holds a second note of the same name, which the account may not see. For that reason it is merged as soon as its review and its Windows run are through, into the next release and not only into 0.24.0.
- 2026-12-24: 03 and 29 are on `main` (PR #186). Its first run was red for four faults of tests alone: three asked for pytest's own folder name, which CI changes, and one still wanted a session's end to read the repo's `erudition.toml`. 25, 04 and with them 0.21.0 wait for the user.
- 2026-12-24, 22 on Windows: its own 265 tests pass on both Pythons with the whole canary sweep. The run found two older faults. A note that another program holds is skipped without a word, so the lint says a project folder has no note of its name: that goes into 22's fixes. And Windows' names were compared as a Mac compares them, where `ß` is `ss`: a grant of `Straße` covered a folder `Strasse`, which is another folder there. The coordinator fixed it: a grant now covers only what the disk opens as the same file, asked of the disk itself for every letter that has another spelling (the Mac's comparison holds for all 13,829), and a refusal stays as wide as it was.
- 2026-12-24: 19 is built. The commands' 80 recorded runs match byte for byte, and two changes at once no longer lose one without a word, as they did. Its review and its run on Windows are going; the security review its eval asks for comes after them, over the final diff.
- 2026-12-24, 22's first review failed it on two points: a shell that names one vault in its environment and another with `--vault` was judged by the first and shown the second, so a work account could get the whole personal view; and the first changed Stop after the upgrade compared with what the old version had left, which knew of hidden notes. The rule from now on, for every command that is the personal account's alone: a process is personal only if every vault concerned says so, this machine's and the named one. All else held, 60 pairs of vaults that differ in hidden things only among it.
- 2026-12-24: 13 is being built ahead, on 04's branch with wave 3's merged into it, as it needs only 04's `filesight` and its form of an event.
- 2026-12-24, 19's first review failed it on two narrow points. One is older: a first approval that is killed while the deny rules are written leaves rules that nobody owns, so a grant made later doesn't take effect (nothing is shown that shouldn't be). `denyrules.py` joins the ticket's files for it. The other: on Python 3.12 a config folder that can't be entered ended the apply in an error although the access was approved. 352 more recorded runs, 240 pairs of tables and 9 pairs of commands at once held. 20 needs a plan that sets a row exactly, so 19 gets `plan_grants`. The guard's gaps the reviewer saw (`py -3 -c`, `ipython -c`, a script on standard input) go to 27.
- 2026-12-24, 19 on Windows: the ticket's own code does what the old did there, in 68 more runs of both and 60 rounds of two commands with one killed. The disk was asked about every letter too: it pairs capital and small by a table older than Python's, so a grant still covered another folder in Cherokee, Georgian and some rare Latin letters. Letters newer than Unicode 3.2 are now compared as they are written, which leaves a grant narrower than the disk for some of them and never wider. What the run found in the commands (a manifest that another program holds ends in a traceback, a note named `UP.MD` is missing in what a grant opens, a lock that can't be read twice counts as unchanged) goes to 19's second round.
- 2026-12-24, 22's second round is built; its last review and its second run on Windows are going. A named vault that doesn't call the account personal is refused, which tells less than a lint as that account would.
- 2026-12-24, 13: its rule for what a summary names is widened by two spellings that real summaries use, braces (`{prd,eval}.md`, 4% of the entries) and names in capitals without their ending ("README", 2%).
- 2026-12-24, 09's second round is built: all 21 points of its first review, 52 broken variants caught, and a start through the launcher costs 3 to 7 ms more (40 allowed). On wave 3's branch its rule R7 is R9. 26 gets one more rule: after going back, a `current` that can't be read must not bring the held version back.
- 2026-12-24, **the user's word: 25, 04, 28 and 15 get a third review round, and so does every later v21 ticket whose second review finds only small points.** Only what the reviewers found is fixed, and a fresh reviewer checks only those fixes.
