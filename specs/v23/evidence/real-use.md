# 15: 0.26.0 in real use

## The week before

Taken on 2026-12-30 between 11:25 and 11:29 (UTC+8) with `scripts/hook_speed.py --program <the installed one>`, with 0.25.0 installed and the machines in ordinary use. Without `--program` a checkout's `.venv` comes first on PATH: a first pass on the PC measured 0.24.1 that way and was thrown away.

**The two frequent hooks** (`--run`, medians of 25, in turns with a bare start of the same Python):

| | Mac, work account | Mac, the owner's | PC, work account | PC, the owner's |
|---|---|---|---|---|
| a bare start of Python | 12 ms | 12 ms | 51 ms | 50 ms |
| `git-guard` | 55 ms, 4.7 starts | 58 ms, 5.0 | 247 ms, 4.9 | 245 ms, 4.9 |
| `prompt` | 127 ms, 11.0 starts | 133 ms, 11.3 | 466 ms, 9.2 | 446 ms, 8.9 |

**What Claude Code wrote down** (`--real --days 7`, 2026-12-24 to 30): how often, the median and the 95th percentile.

| | Mac, work account | Mac, the owner's | PC, work account | PC, the owner's |
|---|---|---|---|---|
| `session-start` | 559: 2,143 and 4,075 ms | 1: 2,731 ms | 154: 6,018 and 22,456 ms | 3: 16,748 and 28,764 ms |
| `stop` | 897: 659 and 3,077 ms | 2: 1,646 and 2,894 ms | 179: 1,968 and 8,830 ms | 3: 4,421 and 4,471 ms |
| `repo-start` | – | 62: 1,870 and 4,557 ms | – | 47: 4,888 and 18,566 ms |
| `repo-stop` | – | 39: 182 and 5,268 ms | – | 93: 1,669 and 10,060 ms |
| `thread-filter` | 387: 146 and 370 ms | – | 9: 360 and 1,904 ms | – |

The owner's sessions in the vault itself are too few to compare (rule 4 of the ticket wants 100 starts); in code repos they were 62 and 47.

**The page's server** (`--server`): on the Mac 42.4% of a core over 30 seconds, with 17.4 questions and 12.1 documents built a second; since its start 33.9 hours before, 49.3%, with 16.6 questions and 10.1 documents. On the PC no server ran.

## The day of the install

**The Mac, 2026-12-30.** 0.26.1 was installed by the page's button in the evening. The PC follows [below](#the-pc-2026-12-31-with-0262).

- `erudition --version` says 0.26.1. Doctor fails nothing for either account: 13 checks are fine for the owner, 11 for the work account, whose one warning (the vault's own hooks) was there before.
- A new session of the work account started and ran its commands. `python3 -c "import erudition.access_plan"` was refused.

The two frequent hooks (`--run`, medians of 25), the work account's at 20:48 and the owner's at 20:58 (UTC+8), when a test run went on beside it:

| | Work account | The owner's |
|---|---|---|
| a bare start of Python | 11 ms | 18 ms |
| `git-guard` | 29 ms, 2.6 starts (4.7 before) | 48 ms, 2.6 (5.0 before) |
| `prompt` | 58 ms, 5.3 starts (11.0 before) | 92 ms, 5.1 (11.3 before) |

In bare starts, the only number that a busy machine leaves comparable, the guard takes 52 to 55% of what it took and `prompt` 45 to 48%.

**A quiet page that another account takes over** shows nothing of it within 2 s: played on a built vault with a server of its own (`scripts/ui_check.py --only quiet_tab_shows_nothing_more,quiet_tab_ends_with`), in nine views, and for a login that ends and an account that leaves the list. Both checks pass.

**The page's server**, whose tabs are beside the user's threads (about 31, reckoned from one ping a tab every two seconds; T3 Code lets a hidden tab's clock tick only that often):

| | Share of a core | Questions a second | Pings | Documents built |
|---|---|---|---|---|
| 20:49, three minutes after its start | 52.1% | 17.2 | | 16.0 |
| 20:57, twelve minutes after it | 64.5% | 12.1 | | 15.3 |
| 21:11 to 21:14, all tabs quiet (18 looks of ten seconds, 3 to 13%) | 7.7% | 2.2 | 15.3 | 1.1 |

Quiet tabs meet the plan's 12%. But they don't stay quiet. Between 21:01 and 22:36 all of them woke six times, at 21:01, 21:39, 21:58, 22:03, 22:24 and 22:31, and each time stayed awake for five minutes. Nobody had touched the Mac since 20:58. At each waking every tab pinged and loaded its view again, and pinged once more ten seconds later.

**The cause, played with a page of its own in T3 Code** (never shown, no agent at it, one change every 25 seconds, two rounds):

| What the page did | What it got |
|---|---|
| another title | `visibilitychange` and `focus` at once, `visibilitychange` and `blur` ten seconds later |
| another address (`history.replaceState`) | the same |
| a reload | the same |
| the same title again, another text, a request | nothing |

It was `visible` before and after each of them, and the events are trusted ones. Erudition's title holds how many things wait for the person, so when that number changes, every open page changes its title at one moment, T3 Code gives each the focus for ten seconds, and `live.js` takes both events for a person's. 10's look at a hidden tab (2026-12-29) missed it: it watched a page that wasn't logged in, whose title never changes. It said even then that it had the focus all the time: T3 Code's program, read afterwards, also lends it to a tab for as long as an agent works in it.

**The cure:** a tab counts as shown only when it was hidden before, and a focus makes a quiet page ask once and leaves it quiet. Played in T3 Code on 2026-12-30 with a tab of 0.26.1 and one of the cure side by side, both never shown, no agent at them, on built vaults, with one minute in place of the five. The number of waiting things changed twice:

| | 0.26.1 | With the cure |
|---|---|---|
| quiet, for each 15 seconds | 1 question, 7 pings | the same |
| the first 15 seconds after the number changed | 13 questions | 2 |
| until it was quiet again | 70 seconds | it stayed quiet |

What it doesn't cover: a page that is loaded anew still counts as touched for five minutes, and so does one that a person moves the pointer over in passing.

**What else changes with it:** a tab on Home or the Log counted as visited at each of those events, so lines lost their "new" with nobody there. That ends. In return a Home that stays open in T3 Code counts a visit only when it is opened, loaded or refreshed, and its lines stay "new" for longer. The views that don't follow the news by themselves (a search, Settings but for the owner's machines) were read again at each of those events too, by accident; in T3 Code they now stay as they are until they are opened again. The release's walks showed that: the walker told a tab that it is shown without hiding it first, as T3 Code does, and one saved path was red for it until the walker hid the tab before. All of this was measured with tabs that were never shown: what T3 Code says to a tab when a person opens its thread isn't known.

**Seen with the cure installed, 2027-01-01 (0.30.0):** the tabs stayed quiet for the 25 minutes they were watched ([v25's smoke](../../v25/evidence/smoke.md)).

### The PC, 2026-12-31, with 0.26.2

Installed by the page's button in the morning. Measured between 10:31 and 10:35 (UTC+8), 1 to 23% busy, one account after the other.

- `erudition --version` says 0.26.2. Doctor fails nothing for either account: 13 checks are fine for the owner, 11 for the work account, with the one warning that was there before.
- A new session of the work account started and ran its commands. `python -c "import erudition.access_plan"` was refused. No hook named an error in either session.
- No page server ran, as on the day before the update, so there is no number for it.
- **A push from the Mac was told there.** A session of the work account that had been open since before the push got "Newer notes arrived: read again what you rely on." once: at its second message after it, since the first one only began the fetch. Three messages before that said nothing, rightly: what had been pushed until then held no note that the account may read.
- The first session after the install was told that doctor's check of the version fails, though it didn't any more. 0.25.0's doctor had left that result in the seconds in which the version was changed. Most likely the page's old server ran it, which looks again by itself whenever its page shows a failed check. The next run of doctor put it right (backlog).

The two frequent hooks (`--run`, medians of 25, two runs that count for each account):

| | Work account | The owner's |
|---|---|---|
| a bare start of Python | 49, 48 ms | 49, 48 ms |
| `git-guard` | 173, 169 ms; 3.5 starts (4.9 before) | 170, 164 ms; 3.5 and 3.4 (4.9 before) |
| `prompt` | 261, 253 ms; 5.3 and 5.2 (9.2 before) | 238, 233 ms; 4.9 (8.9 before) |

The guard takes 67 to 71% of what it took: over the plan's 63, within the 72 that the owner accepted on 2026-12-29. `prompt` takes 52 to 58%, with 55 as the target: the owner's account meets it, the work account's stands at its edge. On a built vault 11 had measured 65 and 43% there.
