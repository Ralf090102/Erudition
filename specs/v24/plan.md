---
version: v24
status: planning
build: sequential
---

# v24: a small change ships in minutes (Erudition 0.26.2)

## Goal

From the opening of a small fix's pull request to PyPI it takes at most 25 minutes, and a change to texts alone is through in 5. Nothing is tested twice for the same files, and no test is dropped.

**Proof from outside:** 0.26.2 itself. It carries five small visible fixes, goes out on the new way, and GitHub's own times are written down beside those of 0.26.1.

| | 0.26.1 (2026-12-30) | Target |
|---|---|---|
| The full macOS run before the release PR may be opened | 50 min, 70 with a lost Mac | none |
| The release PR's checks | 48 min | 20 min |
| `main`'s run after the merge, which the release waits for | 19.5 min | under 1 min |
| Release run | under 2 min | the same |
| A pull request of texts alone | 14 to 27 min | 5 min |

## Where it comes from

The user, 2026-12-30: "The goal of 0.26.2 is to finally streamline shipping, no more waiting on hours just to ship small changes, no more running the whole test pipeline on things that wasn't touched". The code of 0.26.1 was on `main` at 06:05 UTC that day and on PyPI at 12:33. Nothing in `erudition/` changed in between. The time went to macOS runs of the same files, three of them red for what the tests did, and to one sentence of the README that started all 46 checks again.

## In scope

| Ticket | What |
|---|---|
| 01 once | A run asks first what is left to test: nothing, texts, the cells no run had, or everything |
| 02 texts | The tests that read the repo's own texts are known, and a change to texts alone runs only them |
| 03 shorter | `locked` in three parts; a test or a wait that came close to its limit is named |
| 04 mac-after | The full macOS run follows a release, starts a lost Mac again by itself, and a red one is told |
| 05 small-fixes | Five faults that a person can meet |
| 06 release-26-2 | 0.26.2 on the new way, with its times |

## Order

01 to 06, one at a time: 01 to 04 all change `tests.yml`. 01 and 02 are one pull request, 03 and 04 one each. 05 goes into the release pull request itself (D2), which is 06.

## Decisions

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | A release doesn't wait for the full macOS run. It starts right after the release, and a red one reaches the user and the thread that released (the user, 2026-12-30) | it was most of the hour; the three red ones of that day were all the tests' own faults. The price: a fault on Macs alone can be out for about an hour, or until the next release | waiting for it; macOS on every pull request |
| D2 | A fix and its version are one pull request, `release/<x>` | the second one tested the same files again | a release PR after each fix |
| D3 | `upgrade` on macOS stays in the release pull request | it is the one fault that can't be cured by the next release in the ordinary way, since the upgrade is that way. It took 14 minutes and runs beside the others | leaving all of macOS for later |
| D4 | A change to Python code runs the whole suite, once | the hooks, the guard, the page and the sync share much code; choosing tests by the file that was touched misses what breaks elsewhere, and the user would find it after the install | tests chosen by touched file |
| D5 | What was tested is known by the files' own hash (git's tree), never by a branch's name or a date. An answer that can't be read runs everything | a run too many costs minutes, one too few hides a fault | trusting that `main` hadn't moved |
| D6 | A required check always runs, and leaves its steps out when there is nothing to do | GitHub names a skipped matrix job without its values, so a required `smoke (ubuntu-latest)` would never come and the pull request would hang (01's first check proves it); `Speed` does it this way already | `if` at the job |
| D7 | The workflow starts a part again whose Mac GitHub lost, once, by `CLAUDE.md`'s three signs | about 1 of 20 Mac jobs is lost and a run has 13, so nearly every second run would call the user for nothing | telling the user of each; a rerun of anything else |

## Non-goals

Choosing tests by touched file (D4); fewer tests; a rerun of a test that failed; arm64 Macs; halving `CLAUDE.md`; tests that interrupt every writer (both are the next version's); anything that changes what the hooks or the page's server cost, which would blur v23's comparison of a week before and a week after.

## Needed from the user

**The user agreed to all of it on 2026-12-30** ("yes to all three"). Building begins once the critic's findings are settled; a finding that changes one of these three comes to the user again.

1. **The guard refuses one more command** (05, fix 4): a work account's write to `.erudition/ui-address.json`, as it does for the page's other files today. It changes what an account may do, so it took a yes of its own.
2. **Merging v24's pull requests and releasing 0.26.2** with `erudition pin 0.26.2`, without asking, once the checks and a fresh reviewer are green, as in v23.
3. **Reports on GitHub:** a red macOS run opens an issue in the public repo with the names of the tests that failed and a link to the run, nothing else. One issue at a time; it closes itself when the next run is green.

## Amendments
