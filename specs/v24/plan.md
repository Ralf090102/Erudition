---
version: v24
status: done
signed_off: 2026-12-30
build: sequential
---

# v24: a small change ships in minutes (Erudition 0.26.2)

## Goal

From the last push of a small fix to PyPI it takes about 25 minutes, 30 at most, and a change to texts alone is through in 5. Nothing is tested twice for the same files, and no test is dropped.

**Proof from outside:** 0.26.2 itself. It carries five small visible fixes, goes out on the new way, and GitHub's own times are written down beside those of 0.26.1.

| | 0.26.1 (2026-12-30) | Target |
|---|---|---|
| The full macOS run before the release PR may be opened | 50 min, 70 with a lost Mac | none |
| The release PR's checks | 48 min | 20 min |
| `main`'s run after the merge, which the release waits for | 19.5 min | under 1 min |
| Release run | under 2 min | the same |
| A pull request of texts alone | 14 to 27 min | 5 min |

The times are for an account with no other run going on. A play of the release pull request with the job times of 2026-12-30 gave 20 to 21 minutes as the middle value and 22 to 24 in nine of ten; with eight of the twenty places taken, 28.

## Where it comes from

The user, 2026-12-30: "The goal of 0.26.2 is to finally streamline shipping, no more waiting on hours just to ship small changes, no more running the whole test pipeline on things that wasn't touched". The code of 0.26.1 was on `main` at 06:05 UTC that day and on PyPI at 12:33. Nothing in `erudition/` changed in between. The time went to macOS runs of the same files, three of them red for what the tests did, and to one sentence of the README that started all 46 checks again.

## In scope

| Ticket | What |
|---|---|
| 01 once | A run asks first what is left to test: nothing, texts, the cells no run had, or everything |
| 02 texts | The tests that read the repo's own texts are known, and a change to texts alone runs only them |
| 03 shorter | The Linux parts on 3.11 take `uv.lock`'s versions, and the job that ran the suite there a second time goes |
| 04 mac-after | The full macOS run follows a release by itself, and a red one is told |
| 05 small-fixes | Five faults that a person can meet |
| 06 release-26-2 | 0.26.2 on the new way, with its times |

## Order

01 to 06, one at a time: 01 to 04 all change `tests.yml`. 01, 02 and 03 are one pull request and 04 is one. 05 goes into the release pull request itself (D2), which is 06.

## Decisions

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | A release doesn't wait for the full macOS run. It starts right after the release, and a red one reaches the user and the thread that released (the user, 2026-12-30) | it was most of the hour; the three red ones of that day were all the tests' own faults. The price: a fault on Macs alone can be out for about an hour, or until the next release | waiting for it; macOS on every pull request |
| D2 | A fix and its version are one pull request, `release/<x>` | the second one tested the same files again | a release PR after each fix |
| D3 | `upgrade` on macOS stays in the release pull request | it is the one fault that can't be cured by the next release in the ordinary way, since the upgrade is that way. It took 14 minutes and runs beside the others | leaving all of macOS for later |
| D4 | A change to Python code runs the whole suite, once | the hooks, the guard, the page and the sync share much code; choosing tests by the file that was touched misses what breaks elsewhere, and the user would find it after the install | tests chosen by touched file |
| D5 | What was tested is known by the files' own hash (git's tree), never by a branch's name or a date. An answer that can't be read runs everything | a run too many costs minutes, one too few hides a fault | trusting that `main` hadn't moved |
| D6 | A required check always runs, and leaves its steps out when there is nothing to do | GitHub names a skipped matrix job without its values (seen: `mac / smoke`), so a required `smoke (ubuntu-latest)` would never come and the pull request would hang; `Speed` does it this way already | `if` at the job |
| D7 | A run whose Mac GitHub lost tells nobody; the thread that released starts that part again, by `CLAUDE.md`'s signs | about 1 of 20 Mac jobs is lost and a run has 13, so nearly every second run would call the user for nothing | a workflow that does it: another token that can write, for what the thread does while it looks |
| D8 | `Tests summary` proves for itself what `look` took over | that one answer decides whether a version is published | trusting `look` |

## Non-goals

Choosing tests by touched file (D4); fewer tests; a rerun of a test that failed; arm64 Macs; halving `CLAUDE.md`; tests that interrupt every writer (both are the next version's); anything that changes what the hooks or the page's server cost, which would blur v23's comparison of a week before and a week after.

## Needed from the user

**The user agreed to all of it on 2026-12-30** ("yes to all three"). Building begins once the critic's findings are settled; a finding that changes one of these three comes to the user again.

1. **The guard refuses one more command** (05, fix 4): a work account's write to `.erudition/ui-address.json`, as it does for the page's other files today. It changes what an account may do, so it took a yes of its own.
2. **Merging v24's pull requests and releasing 0.26.2** with `erudition pin 0.26.2`, without asking, once the checks and a fresh reviewer are green, as in v23.
3. **Reports on GitHub:** a red macOS run opens an issue in the public repo with the names of the tests that failed and a link to the run, nothing else. One issue at a time; it closes itself when the next run is green.

## The critic's round

A fresh critic read the plan on 2026-12-30: fifteen findings, all taken. What would have gone wrong: the macOS run would have tested `main`'s newest commit and vouched for the released one (01 and 04 now go by the commit itself); `Speed` would have taken over a run that measured nothing; `Daily Mac` would no longer have started, for want of a right; a file moved out of `erudition/` would have passed for a text; and a red part would have handed in no names for the issue. Cut: the job `locked`, a watcher of which test reads which text, a workflow that starts lost Macs again, and the list of tests close to their limit, which the user had approved and which would have caught none of that day's faults (03, "Dropped").

## Amendments

- 2026-12-30, 01 and 02: a merge of texts alone runs only the tests that read them when `main`'s own run on what was there before it was green. Else everything runs: a merge that the Dependencies workflow makes starts no run on `main`, so the next one has to test it, and a red `main` isn't covered up by a text. A run that still goes on doesn't count either: it may end red after these texts were green on top of it (the reviewer of #240).
- 2026-12-30, 01: which cells an occasion has, and in how many parts, stands in `scripts/what_to_test.py` and no longer in the workflow's expressions, since "the rest" can be any of the four.
- 2026-12-30, 01: a run of the merged branch is relied on for two days. Most jobs install the newest packages, so the same files a month later aren't the same test (the reviewer of #240).
- 2026-12-30, 01: the first run of its pull request was red with a fault of Erudition's on Windows: the daily look at PyPI took a file that was held for a moment for an empty one and asked a second time. It is cured in that pull request, as `CLAUDE.md` wants.
- 2026-12-30, 04: a green macOS run closes the issue only when every commit that the issue tells of is in it, since a run of the version before, started by hand to see whether a fault is new, would have closed it. A red run is told also when a detail of it can't be read (the reviewer of #243).
- 2026-12-30, 04: lost Macs are started again once the run is over, and all at once when nothing else is wrong: GitHub refuses a second job while a run goes on (the reviewer of #243; tried on a run of a throwaway branch).
- 2026-12-30, 04: whether a commit is published is judged by `main`'s copy of the rules, and no longer by the commit's own, which a commit that never came to `main` could have changed (the reviewer of #243).
- 2026-12-30, 05: `erudition/bootstrap.py` changed too, which the ticket doesn't list: it holds the one question whether it would write a machine's section, which `doctor` asks now, and nothing that it does is another.
- 2026-12-30, 05: two page checks had passed by luck and were red once here (`a thread that stopped to ask shows the question first`, `a list read beside a change loses neither of the two`). Both are cured at the cause.
- 2026-12-30, 06: the reviewer read the release before it was pushed, and not while its checks ran. Their findings were cured in between, so the checks ran once, on what was released.

## Post-release

- 2026-12-31, 04: the issue about a red macOS run is assigned to the repo's owner. GitHub's mail about the trial issue never came, since it tells nobody who neither watches the repo nor is assigned; the mail about the next one did ([evidence](evidence/mac-after.md)).
