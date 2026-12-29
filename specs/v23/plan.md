---
version: v23
status: building
signed_off: 2026-12-25
build: sequential
---

# v23: a red run means something, and less waiting (Erudition 0.26.0)

## Goal

A red CI run means that something is really wrong, and the tests take less time, with no correctness check dropped. And Erudition makes nobody wait for work it could leave out: with the page open in every thread its server takes a quarter of the processor time while nobody uses a page, and its hooks take about half to three quarters of their time.

The first half (01 to 07) was signed off on 2026-12-25. The second (08 and 10 to 15) was scoped and signed off on 2026-12-26. 16 and 17 were added on the user's word on 2026-12-29, from what v22's release taught.

**Proof from outside:** of the first 40 finished runs of Tests after ticket 06 is on `main`, and the runs of Speed in the same days, at most one is a false alarm: red for a time, a clock, a port or a busy machine, with nothing wrong in the change. Ticket 07 counts them. The daily runs of 16 and 17 look for such tests, so theirs are listed beside the 40 and not among them.

**And for the speed:** what the machines themselves wrote down, a week of real use before 0.26.0 against a week after it, on both machines and for both accounts. Ticket 15 compares them.

| On the Mac | Before (2026-12-26) | Target |
|---|---|---|
| The page's server with about 18 tabs open, while no page is used | about 50% of a core | 12% |
| The same while one page is used | about 50% | 20% |
| `git-guard`, each shell command | 104 ms | 65 ms |
| `session-start` | 1.9 s | under 1 s |
| `stop` | 0.47 s | 0.35 s |
| `prompt`, each message | 0.27 s | 0.15 s |

Medians. Windows hasn't been measured: 08 does it, and the PC's targets are the same shares of its own numbers (25, 40, 63, 53, 75 and 55%). The server's two targets were "under 10%" at first; a better replay (evidence, "The replay done again") showed that this isn't in reach by what the plan allows. 65 ms for the guard is at the edge: a first try reached about 70. Up to 75 is accepted (the user, 2026-12-29), as long as it refuses all that it refuses today.

## Where it comes from

The user, 2026-12-25: is it a problem that there are so many test files, and is there a better way to test? What was measured that day is in [evidence/measured.md](evidence/measured.md). In short:

- From 2026-12-22 to 24, 31 of 148 finished runs were red. Of the 14 on 12-24, eleven were false alarms: five about how fast something ran, six about a clock, a port or a busy machine. Four of the eleven were pull requests that only updated a dependency. The ten runs of 12-25 were green, too few to call it cured.
- The slowest 9% of the tests take 78% of the time.
- The tests aren't empty: of 438 new ones in five past pull requests, 27 passed on the code from before.

The user, 2026-12-26: a friend who read Erudition's code saw room for ten times the speed; where is it? The profile is in [evidence/speed.md](evidence/speed.md). No single function is ten times too slow. The page's server builds 76 documents for each one it sends, since every open tab asks once a second whether anybody looks at it or not, and a hook takes most of its time to load code that it doesn't use.

## In scope

| Ticket | What |
|---|---|
| 01 fold-files | The tests of five files named after sweeps and fixes move to the files of their area, and such names are refused |
| 02 canary-first-leak | A canary test that wants to see a leak stops at the first one |
| 03 flaky-tests | The two tests that still fail now and then, cured at the cause |
| 04 midnight | A test run always starts at least four hours before midnight, so none crosses it |
| 05 speed-run | Speed limits leave the pull request's check for a run of their own |
| 06 new-tests-report | A pull request says what its new tests cost, and which of them fail when the machine is busy |
| 07 real-run | Real pull requests through the new checks, then the count of 40 |
| 08 measure | One script that gives the same numbers on both machines, and the numbers before |
| 10 quiet-tabs | A page that nobody touched for 5 minutes asks every 15 seconds, all such pages at the same moment |
| 11 lean-hooks | The guard and the prompt hook load only what they use |
| 12 session-start | A session starts without waiting for the network |
| 13 stop | The end of a turn asks git its questions at once |
| 14 release-26 | Docs, sweep, 0.26.0 |
| 15 real-use | Both machines, both accounts, a week before against a week after |
| 16 daily-mac | The whole suite on a Mac each day that `main` changed, so that no release is the first to see one |
| 17 stalls | A daily run in which the machine pauses here and there on purpose, and that can be played again |

## Order

One ticket at a time, 01 to 06, then 16 and 17, then 08 and 10 to 15; 07 counts meanwhile, and the pull requests of 08 to 14 are among its 40. The tests come first, since 05 gives the speed limits of 10 to 13 their place, and 16 and 17 before the speed work, so that its pull requests meet a Mac and a slow machine from the first on. Within 01 to 07: 05 and 06 share `tests/test_release_workflow.py`, 01 and 05 share `tests/test_code_rules.py`, 04 and 05 share test files. **Building starts once 0.25.0 is merged, before v22 is closed** (the user, 2026-12-29): its code is finished then, and what v22 still changes (`scripts/walks/`, its own specs, the board, the backlog) none of 01 to 06 touches. Until the tag `v0.25.0` is on GitHub, no pull request of v23 is opened and nothing of it is merged: GitHub runs at most 20 jobs of this account at once, the release needs them, and `main` stays what is being released.

Pull requests: 01 with 02, 03 with 04, 05 with 06; then one each for 16, 17, 08 and 10 to 13, and the release.

## Decisions

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | No folders in `tests/`: names group the files already (`test_guard_*`, `test_ui_*`) (Q4) | about 40 paths and 240 imports between test files would change, and old specs would name files that are gone | one folder per area |
| D2 | A speed limit is checked on `main` and on release pull requests, where a miss blocks; on `main` it only reports (Q2) | the 50 MB test turned CI red four times while its limit was rewritten three times | looser limits; reruns |
| D3 | Speed targets and hostile inputs move; timeouts stay (Q8) | a timeout that doesn't end is a wrong answer. The price: code that hangs on a hostile text can reach `main` before the speed run says so. It can't be released | keeping hostile inputs in the pull request's check |
| D4 | Speed limits block on Linux and Windows. macOS is run on the user's Mac before a release (Q9) | GitHub's Intel Macs took 0.20.0 through five rounds, one over a limit missed by 0.03 s | blocking there too |
| D5 | One job reports on new and changed tests: their time, and five copies at once (Q3, Q5, Q10) | the time is the cost of a test, and a test that fails under load is best found before it is everyone's | a list of new tests that pass on the old code: 27 of 438, many of them rightly |
| D6 | The report never blocks and writes no comment. Whether it should block is decided at the count of 40 (Q10) | a comment needs a token that can write, which no job that runs a pull request's code may have | a comment on the pull request |
| D7 | A flaky test that shows a fault in Erudition is cured there, and goes out with the next release (Q11) | the test was right | a test that looks away |
| D8 | ~~No release (Q7)~~ Replaced by D10 | nobody who installs Erudition would have got anything new | 0.25.1 |
| D9 | A speed test that misses is measured twice more in the same run, alone, and counts as a miss when all three miss; the summary shows all three (Q12) | a release has to have a way past a slow moment of GitHub's machine that isn't a raised limit. `pace` takes the best of three runs for the same reason | one try; a rerun by hand |
| D10 | The speed work joins v23, which goes out as 0.26.0 (2026-12-26, Q1) | 05's `Speed` run keeps what is won, and these pull requests are the ordinary ones that 07 has to count | a v24 of its own |
| D11 | In: the page's server, `git-guard`, `session-start`, `stop`, `prompt`. Out: the MCP server's start and the first read of a very long transcript (Q2) | 0.56 of the 0.7 s are the `mcp` library; the long read comes once after a restart, and keeping it on the disk would be a second copy of private transcripts | all seven |
| D12 | A page nobody touched for 5 minutes asks every 15 s instead of every second, and at once when it is touched (Q3) | T3 Code says of a hidden tab that it is visible, so use is all the page can go by. The price: a page that is only watched is up to 15 s behind | asking only while visible, as today |
| D13 | `git-guard` stays a program of its own that loads less (Q4) | the same check in the same place, for about half of what a resident one would save | the page's server answers for it: about 20 ms, but a security check would hang on another process that has to be proven genuine |
| D14 | A session starts with the notes this machine has; the other machine's come in the background, and the next message says so (Q5) | the network took 1.1 of 1.8 s. The price: the opening summary can miss the other machine's last minutes; what a pull brings for the start itself (a newer pin, a changed manifest, the digest's setting, an account's `CLAUDE.md`) counts from the next start on; and a change of access made there holds here once the merge behind the start is done, some seconds later | waiting at every start |
| D15 | No shared look at the vault for documents that are built one after another (09, dropped on 2026-12-26) | whose a file is must be judged right before it is read. What can be shared without weakening that saves 14% with 18 tabs in use and 3% beside quiet tabs, for the one change that touches what an account may see | the first replay's form, which took half away and didn't keep that rule |
| D16 | macOS runs each day on `main` as it is, and on release pull requests as before (2026-12-29) | v22 took ten runs in a day, since its release was the first Mac to see three days of work | macOS on each pull request: about 50 minutes each, with five Macs at once for all of them |
| D17 | A slow machine is played by pauses at the places where one part waits for another, drawn from a seed (2026-12-29) | under a load of 40 the walk that CI had failed passed nine times of nine, and answers that came 1.2 s late failed it at once; a seed can be played again | load alone: it seldom finds them, never the same twice, and slows the machine it runs on |

**Settled by the coordinator** (say so if you disagree):

- **A quiet page still learns within a second that its thread went to another account.** The question that a tab asks once a second is also how the owner's page beside a thread is closed when the work account takes the thread over, and how one is that lost its access. 10 keeps that part as often as today for every tab, without the documents. It costs about a tenth of the server's work today.
- A Stop whose push is refused because the other machine was first merges and pushes once more, instead of a warning. Without that, 12 would bring that warning more often than today.
- A page doesn't say that it has gone quiet, and there is no setting for it.
- What git says of a repo's origin is asked anew each time, all repos at once. Nothing is kept: ten questions take 44 ms that way instead of 121, and a kept answer about whose a repo is could be old.

- `test_canary_v6.py` keeps its name, as the one exception to 01's rule: `CLAUDE.md`, `README.md`, four test files and many old specs name it.
- `test_lint_scope.py::test_the_run_takes_no_longer_for_what_is_hidden` stays in the pull request's check though it measures time: it holds what an account can learn from how long a run takes.
- The page checks (`scripts/ui_check.py`) stay as they are.

## Non-goals

Fewer tests for the sake of the number; folders; running only the tests a change touches; a rerun plugin; mutation runs; Gherkin; faster page checks. In the first half any change to what Erudition does, but for D7; in the second any change to what it says, shows or refuses, but for D12 and D14. A resident guard; closing tabs for the person; the MCP server's start; the first read of a long transcript; the time a plan of access takes.

## Needed from the user

Asked at the sign-off. **The user agreed to all of it on 2026-12-25**, D9 included:

1. **Build mode:** sequential.
2. Merging the three pull requests without asking once their checks are green.
3. `Speed` as a required check of `main`, set in the repo's settings after 05 is merged.

**Asked on 2026-12-26 for 08 and 10 to 15. The user agreed to all of it that day** ("yes to all three"), the corrected targets included:

4. The second half as it stands here, the corrected targets of the page's server among it, built one ticket at a time like the first.
5. Merging its pull requests and releasing 0.26.0, with `erudition pin 0.26.0` from the work account, without asking once the checks and a fresh reviewer are green. What would change what an account may see or do comes to the user first.
6. Threads that the coordinator starts, on both machines and for both accounts, for these steps and no others: `scripts/hook_speed.py` and `scripts/tabs_replay.py`; on the PC the checks of 11 to 13, with a version built from the branch in a folder of its own, on built vaults and never the real one; the install of 0.26.0 where the page's button can't be used; `erudition bootstrap --scope <work account>` with its dry run shown first, if a hook's command changed; `erudition doctor`.

**Asked on 2026-12-29 for 16 and 17. The user signed them off that day** ("I'm already signing them off"):

7. Both as they stand here, and merging their two pull requests without asking once the checks and a fresh reviewer are green.

## Rules for every ticket

- What v22 changed counts: read each file anew before the ticket starts, and measure the "before" again on that day's `main`.
- No test is dropped. A ticket that moves, renames or marks tests shows the list of test IDs before and after.
- A limit is never raised to make a red run green, and no run is started again for it. A miss of `Speed` on a release that is still thought false after D9 goes to the user.
- A probe that writes runs inside pytest, from a checkout's `tests/`, with its temp home.
- **A cure that failed twice** isn't patched a third time: the pull request first says in a sentence what both cures took for granted, and the third begins from the design. At v22 one lost text took six readers, and what held was less code.
- **A fault that loses data or shows an account too much** and is in the released version doesn't wait for 0.26.0: it goes to the user at once, with the offer to release its cure by itself.
- The repo is public: no private project, account, machine or note name in specs, evidence, tests or commits.
- `specs/backlog.md` is changed when v22 is closed. "The release tests ask the real PyPI at each install" stays there unless 16 shows that it still fails. One entry comes in from v22's release: `CLAUDE.md` holds over a hundred lines of rules, and each that a test can hold should become one, as R1 to R9 did. From before: "A test run that crosses midnight can fail" goes out with 04, "Each hook pays for what it imports" with 11, and four come in: a page's server that builds Home less often (each document takes about 19 ms, and Home is built for nearly each line of any running transcript) or shares its walks (D15's numbers); a resident guard (about 20 ms a command by a rough reckoning, needs proof that the answer comes from Erudition, and helps Windows less); the MCP server's start (0.7 s, of which 0.56 s is its library); the first read of a transcript of 161 MB (3.4 s, once after a restart).
- **08 to 13:** before (0.25.0, unless a check names another version) and after are measured on the same machine, in turns, on a version built from the branch, and never on two at once. The processor's load is written beside the number. A target that isn't reached stops the ticket and goes to the user with the numbers.
- **08 to 13:** before a hook or the page's server is changed, the pull request names the one fact that makes the change safe, and shows it by running it.

## Amendments

- 2026-12-25: signed off by the user, who wants nothing built before v22 is closed. `status` stays `planning` until that day. Then: bring this branch up to `main`, set `status: building`, take the midnight entry out of `specs/backlog.md`, and begin with 01.
- 2026-12-26: the user adds the speed work (D10 to D14, Q1 to Q5 answered "yes to all"). Tickets 08 to 15 are written and wait for a sign-off of their own. A spec critic read them against the code (23 points), and a second one read 11 and 12 again (9 points); all are taken up. The largest were a push that would have been refused (12, rule 7), a change of access that a start could have missed for a whole session (12, rule 2) and a guard that could have allowed when something didn't load (11, rule 4). A replay done again dropped 09 and corrected the server's targets.
- 2026-12-26: from v22, for 04: v22/08 already keeps test runs away from midnight on the Mac and on Linux, with one of two time zones. A zone that is always at noon, as 04 has it, makes tests fail at some hours, since they hold a fixed time in UTC against a day. 04 is read anew against that before it starts; what is left may be Windows alone.
- 2026-12-26: 08 and 10 to 15 signed off by the user, with "Needed" 4 to 6. As for the first half, `status` stays `planning` until v22 is closed.
- 2026-12-29: the user asks for what v22's release taught to join v23 ("maybe you can add those in"). 16 and 17 are written, with two rules for every ticket and one entry for the backlog (which of `CLAUDE.md`'s rules a test could hold). 14 looks at the last daily runs before the release. 03 may use 17's four known pauses as leads. They wait for "Needed" 7.
- 2026-12-29: the user signs off 16 and 17 and wants v23 begun in a thread of its own as soon as 0.25.0 is merged, with v22's smoke run still to come. That replaces "nothing is built before v22 is closed"; `status` is `building`, and the branch holds 0.25.0's code. A reader went through 16 and 17 against the code and found 17 points, all taken up. The largest: a daily run that skips by the clock would have missed commits, since GitHub starts it hours late, so it skips by what was already tested (16, rule 3); the pauses as first written could not reach one of the four known tests, so locks joined them and they are drawn by line (17, rules 3 and 4); and 17 had no end (rule 10). One walk that falls on 0.25.0 was judged that day: no account sees what it shouldn't (17, "A fifth").
- 2026-12-29: the user accepts up to 75 ms for `git-guard` (11), if it still refuses everything it refuses today. 65 stays the aim.
- 2026-12-29: **03's two tests had been cured before v23 began**, on 2026-12-24 (`1b05e07f`, `94c77a69`), minutes after the runs that they turned red, and [measured.md](evidence/measured.md) still called them open. Each was played: the old form fails as on CI, today's passes. What was left was one wait of 10 s in the test of doctor that rounded a half-counted run down.
- 2026-12-29: **04 keeps v22's two zones** instead of a zone that is always at noon: a run begins at least four hours before midnight, in UTC or in UTC+8. Noon everywhere isn't possible while tests hold a fixed time in UTC against a day. What 04 adds: a zone that is set in a running Python on Windows too, through the C library's own `_tzset`, so that a run without workers has one; and tests that play a day which isn't UTC's, since most runs are now in UTC, where nobody sees the two mixed up.
- 2026-12-29: **05, as built.** Files beyond its list: `tests/within.py` (how a speed test holds a time and says what it took), `scripts/speed_run.py` with `tests/test_speed_run.py` (a miss measured twice more), `tests/conftest.py` (the fixture) and `tests/test_guard_page.py` (one more test of time). Only a time over its limit is measured again: a speed test that fails for another reason is red at once, so nothing is run again to get a pass. An ordinary pull request gets two short jobs and not one, since a job left out by an `if` of its own is no success to the merge gate: one that says where speed is measured, and `Speed`, which sums up. After the review: a speed test claims its answer as well, at the full length (the ordinary test beside it only has a short text, and a reader that stops half way passed both); a run of pytest that died is red at once and says where, and its times count for nothing.
- 2026-12-29: **16, as built.** Files beyond its list: `scripts/already_tested.py` with `tests/test_already_tested.py` (whether this commit was tested in full, asked with the workflow and its last job, since 17's needs the same; without an answer everything runs). `Tests summary` names each job with its result, so a red one says which. The tests work out the expressions of `tests.yml` for every event and hold the jobs' names; for an ordinary pull request, a release and a push they are the ones GitHub showed for three runs of 2026-12-28. The trials of checks 1 and 2 ran on throwaway branches with a `push` trigger of their own, so the ticket's branch never had one.
- 2026-12-29: **Two flaky tests, cured with 16.** `test_a_hanging_claude_is_killed_with_its_child` was red on `main` after #218, on Windows 3.15. The program was gone, as the loop that waited for it had ended; an instant later its number was there again, since Windows gives it away at once. That test and the one of the summarizer now know a program by a connection that ends with it (`tests/lifelines.py`). And 17's fifth known test, the walk's path of a group, was red in the first full daily run: an answer is now held to what the server had heard when it was asked. The prd said that the walker asks again until the server has heard T3 Code's new word; that would have waited for the very fault that the path is for. Played with pauses, it had a second cause: a split of the context whose question was taken but not begun counted as nothing at work. It counts now until it is made.
- 2026-12-29: **17, as built** ([what it found](evidence/stalls.md)). Files beyond its list: `erudition/ui.py` with `tests/test_page_data.py`, under D7 (a server whose watch over T3 Code began late asked it twice for one wish; 03's runs under load had made four tests fall by it; it cost about a second of processor time for each working thread). Two things of the plugin that the prd doesn't have, both found by its own first runs: a file that is no program gets no pause, since the shell that delays a program would run it as a script; and slow programs cost a test a minute together, since one that starts hundreds of them ran into pytest's 300 s. Ten seeds over the whole suite, played twice, made 18 tests fall; in none of them was anything lost or an account told too much. 14 are cured, four fell by the plugin's own two faults. So nothing goes to the backlog, and the mark `falls_when_stalled` of rule 10 isn't there. 03's five leads are judged: four were one helper that took the first round for over, the fifth a clock moved by exactly 15 s, which can be less than 15 in floating point. Of row 3's eight seeds two were played again on the Mac: 92 falls in 10 of 10 tries, 17 in 5 of 10, below check 3's seven.
- 2026-12-29: **08, as built, and what the targets mean now** ([before.md](evidence/before.md)). The plan's "before" was taken while the Mac did other work and a bare start of Python took 22 to 27 ms. On the quiet Mac it takes 11, and there 0.25.0 needs 57 to 60 ms for `git-guard` (the target was 65), 128 to 137 for `prompt` (150), and its server 9% of a core with its tabs unused (12%). Three targets would be met with nothing built. So 10 to 13 are held to the plan's **shares**, old and new side by side on one machine in turns, as the plan already has it for the PC: at most 63% of today's for the guard, 53% for `session-start`, 75% for `stop`, 55% for `prompt`. For the server 10's check 8 stays as it is (at most 40 and 25% of what 18 used tabs take); played on 0.25.0's server, quiet tabs that only ask less often came to 45 and 28, so 10 has to save more than that. Told to the user the same day; it stands unless they say otherwise.
- 2026-12-29: **08's replay:** 20 threads with transcripts of 2 MB, of which four grow by a record every two seconds, since that is about what one person's sessions do at once. `tabs_replay.py` has no test of its own: it is a measurement run by hand, and 08's check 6 is what holds it.
- 2026-12-29: **10's look at a tab that isn't on the screen:** opened in T3 Code, never shown, watched for 14.9 minutes. It got none of rule 1's events, so 10 is built as written. It said `visible` and that it had the focus all the time, its timers ran on time (893 ticks of a second), and it drew no frame. On 2026-12-26 such a tab had drawn; whether frames tell a hidden tab reliably isn't known, and 10 doesn't go by them.
- 2026-12-29: **10, as built.** Whether a login still stands costs one request, not two: a quiet tab names its login by a word that it made at the last right proof and that is good for `/api/ping` alone, and the answer brings the server's own proof with it. With the proof asked first, as for every other question, a ping took nearly as much as the question it replaced, since what costs is the connection. The key still goes nowhere without a proof, and a stolen word opens nothing (tests in `tests/test_ui_accounts.py`, each seen red). The ping also says an account's `rights`, so that one whose access was narrowed loses what it may no longer see within a second, as today, and not at the next quarter. Files beyond its list: more of `erudition/ui.py` than rule 9, `erudition/ui_static/health.js` (an install), `scripts/tabs_replay.py`, `tests/test_changes.py`, `tests/test_ui_accounts.py`. Not built: a listener for a finger, which every browser tells as a pointer too. What gets later with all pages quiet: what the server learns by a page's question alone, a group's new member in T3 Code among it, by up to a quarter of a minute.
- 2026-12-29: **10, after the review.** A note that is moved out of an account's zones stays readable on that account's quiet page until the next question, by up to a quarter of a minute (a used page: a second): a ping knows of no note (rule 5), so this follows from rule 2, and the owner was told. A touch no longer waits for a ping that hangs. A page whose rights were narrowed counts as used until it reloads, so that one lost answer doesn't cost a quarter of a minute. A field that is half filled in keeps the page awake, as an open edit does (rule 4). The word that a quiet tab names its login by says nothing of a thread: its login's own counts.
- 2026-12-29: **11, as built** ([its numbers](evidence/lean-hooks.md)). What the guard before an ordinary command saved: modules that only some commands need are loaded where those are judged; the classes that it loads are made by `erudition/records.py` (new), since a dataclass costs 0.2 ms each and `dataclasses` itself loads `inspect`; its patterns are compiled at their first use. `prompt` finds a folder's project in `projectnote.py` and loads nothing of the page. The two lists of rule 5, the damage of every module that its commands load late (check 4, Python's own among them; not `summarise`, which is loaded only to end a git that hangs) and the speed test stand in `tests/test_hook_loads.py` (new). Files beyond its list: `erudition/records.py`, `tests/test_records.py`. Not touched, though allowed: the launchers, `hook_inputs.py`, `psread.py`, `dailynote.py`, `git_utils.py`, `inputs.py`, `interface.py`, `logline.py`, `pins.py`, `syncing.py`. In today's tests a name that moved is named at its new place, and `tests/test_hook_net.py` tells apart what the guard loads at once and what it loads late: when a late module is damaged, an ordinary command is judged as ever.
- 2026-12-29: **11, after its review** (`ship with fixes`, all five fixed). Rule 4 holds for a hook whose command names no account too, as one in a repo's own settings: when the guard fails, it looks whose session it is, and refuses for anyone but the personal account (0.25.0 did so for some modules and not for others). The two catches round a merge by a tool are held by tests. `records.record` refuses a class that needs more of `dataclass` than fields. The speed test's limit on a Mac is 4 bare starts, not 9, which even 0.25.0's guard would have passed. A record takes about a microsecond longer to make than a dataclass: 5 ms for a command of a thousand parts, of the 0.6 s that a judgement has.
- 2026-12-29: **11's limit** for the speed test comes from two of GitHub's Linux machines, not one: the same guard took 4.7 bare starts on one and 5.2 on the other.
- 2026-12-29: **12, as built** ([what was run](evidence/behind-the-start.md)). New files: `erudition/catchup.py` (the program behind a start), `erudition/arrivals.py` (what came in, written down by whoever merged and told by a message) and `tests/test_catchup.py`. Files beyond its list: `README.md`, `tests/conftest.py` (a start's program is counted, not run, but where a test plays it), `tests/repo_world.py`, `tests/test_declared_files.py`, `tests/test_doctor_brief.py`, `tests/test_hook_loads.py`. What the prd left open: a merge that uncommitted notes stand in the way of is left to the Stop without a line at a start as well; where git tracks a file that a start renders, only a start that renders waits for its pull, and a session in a code repo doesn't; a session in a code repo still hears at its start which notes are in conflict. A conflict or a failure is told only while it lasts: once somebody has resolved the merge by hand, no session is told of it any more, also one that began before.
- 2026-12-29: **12, after its review** (`ship with fixes`, all nine fixed, each with a test that was seen red).
  - *Rights.* A work account's start reads its rights again after it waited for the merge, whoever merged: one that waited for another program's merge went on with those from before, and its brief could show a zone that had just been taken away.
  - *A remote that hangs.* Whatever talks to it is ended with all that git had started. On Windows a helper that lived on held git's pipes, so the program behind a start, and every fetch after it, waited as long as that helper liked.
  - *Overtaken fetches.* A start that waits for its pull tries again as the program does. Overtaken twice, a fetch is no failure (rule 8 says why); that had also made a test of this ticket fail now and then.
  - *A failure of last time.* While a fetch is being tried again, no message tells that the last one failed, and a personal start says it as what it is: "The vault's last fetch failed, and it is being tried again: …". A fetch whose program was killed is told so by the next start.
  - *A vault that the machine's config names and that is gone* no longer stops a session in another vault. A vault that is moved during a fetch leaves no folder behind.
  - Rule 4's line now says where: "Pulled 3 commits **into the vault** since this session began.", since a session in a code repo has commits of its own. `erudition/bootstrap.py` is on the list of what this ticket leaves alone; one sentence of a docstring there was no longer true and is mended.
- 2026-12-29: **13, as built** ([the programs of a Stop, and the comparison](evidence/stop.md)). Beside the origins at once: git starts on macOS without a copy of Python's process (half a millisecond, not three to five; `git_utils.run_git`), a work account's Stop asks for the upstream only when the comparison with it fails, and a Stop loads no set-up code any more, for which `vault_rule` moved from `bootstrap.py` to `denyrules.py`. Files beyond its list: `erudition/bootstrap.py` (that move alone), `tests/test_programs.py`, `tests/test_bootstrap_scope.py` and `tests/test_code_rules.py` (a name's new place; `denyrules.py` may use `Popen`, since a survey ends the gits that its threads wait for).
- 2026-12-29: **13 and the vault that is read twice.** With rules 1 to 3 alone the owner's own Stop came to 79 to 85% of 0.25.0's on the busy Mac, and the work account's to 69%. What is left is lint and the Dashboard, which each read the whole vault. The Dashboard now takes the vault as lint has read it, when a look at every file's time shows that none changed since, else it reads for itself: 68%. That is three lines in `lint.py`, which this ticket leaves alone, so it is a commit of its own and went to the user with the numbers.
- 2026-12-29: **13's target for a start** (53%, check 6) can't be held against a remote on the same disk: there a fetch costs next to nothing, and the fetch is what 12 took out of the start. It is measured in both ways: with the remote on the same disk, and with one that answers after 1.1 s, as the fetch took in the start that was watched.
