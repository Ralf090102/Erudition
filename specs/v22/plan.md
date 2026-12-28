---
version: v22
status: building
build: orchestrated
---

# v22: Groups on Home, the other machine's page, a cleaner page (Erudition 0.25.0)

## Goal

Home shows the threads grouped in T3 Code as groups, each machine's page can be opened from the other one, a work account's command is never run unchecked, and the page has been walked by a program until an hour of walking finds nothing new.

## Where it comes from

The user, 2026-12-25: the scope of five items (in the thread that closed v21), then two rounds of questions the same day (Q6 to Q16). What was measured that day is in [evidence/connection.md](evidence/connection.md) and here:

- `t3 thread list --json` answers for one project in 0.6 s (85 KB for 55 threads). A grouped thread has `group` {id, name}, any other lacks the key. It lists no subagents and no archived threads. `group.id` is the same across projects and machines.
- Today nothing asks for that list: the page asks `t3 thread show` for each thread, 0.2 s each.
- The page's server takes only `Host: 127.0.0.1:<port>`, and every POST must carry the same as its `Origin`. A login lives in one tab for 7 days.
- Behind Tailscale's `serve` a request can carry any `Host`, also `127.0.0.1:<port>`, and it arrives with it. So the server can't tell a local request from one of another machine by its headers.
- A damaged file of Erudition: since 0.22.0 the launcher turns every failure behind it into a refusal. What is left is an install without the launcher (`pip`, or `uv tool install` before the first upgrade), a launcher that can't start (on Windows, when its Python is gone), and a program that isn't there.

## In scope

| Ticket | What |
|---|---|
| 01 door | A second entrance to the page's server for other machines, its switch and the pairing |
| 02 guard-hook | A work account's command is refused whenever Erudition can't judge it, whatever is broken |
| 03 walker | The map of the page, the rules that always hold, and a program that walks random paths |
| 04 stranger | A clean install, timed, as someone does it who knows only the public page |
| 05 backlog-sort | Every open entry of `specs/backlog.md` is marked fix, keep or delete |
| 06 machines-page | The machines in the sidebar lead to each other's page |
| 07 groups | A row for each T3 Code group on Home and on a project's page |
| 08 first-fixes | The everyday fixes the backlog already names, and what 05 marks as "fix" |
| 09 walks | Walking, and curing what the walks find, until an hour finds nothing new |
| 10 release-25 | Docs, sweep, 0.25.0 |
| 11 smoke-run | Both machines, both accounts |

## Order and cut line

- Waves: 01 to 05, then 06 and 07, then 08, then 09, 10, 11. 01, 02 and 03 begin first; 04 and 05 write no code.
- **No new fix starts after 2027-01-03** (Q14). What 08 and 09 haven't started by then stays in the backlog. Lost data and an account that sees too much are the exception: they are fixed before 0.25.0 goes out, whenever they turn up.
- 01 and 06 are dropped together if the security review finds something that can't be closed (the user, 2026-12-25: "drop the item if it can't be made safe"). 07 and the rest don't depend on them.
- 0.24.2 is made only for a bug that can't wait.

## Decisions

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | A group is one row with its name, its number of threads, its most urgent state (waiting first, then working) and its fullest thread; folded at first; an opened one stays open (Q6) | many threads of one topic took Home over | a heading over loose cards |
| D2 | The big panel stays the fullest thread, also one of a group, which still counts in its group. A waiting thread keeps its own line under "Waiting on you" (Q6) | a folded group must never hide a question | the panel for ungrouped threads only |
| D3 | A group shows while one of its threads is on Home by today's rule. "3 more open" are its other threads that are neither settled nor snoozed in T3 Code (Q12) | settle and snooze in T3 Code are the one place for that | a list of every open thread |
| D4 | On Home a group is one row across projects; a project's page counts its own threads and says "2 more in other projects" (Q12) | groups in T3 Code span projects | one row per project on Home |
| D5 | Only threads that Home could show count: those of this machine that the viewer's account may see (Q6, Q12) | a number may not tell of a hidden thread | T3 Code's own count |
| D6 | A machine's name in the sidebar opens its page in the same tab; the machine's name stands at the top; Back returns. When it can't be reached, the page you are on says so and stays (Q7) | one tab, and never a browser's error page | a new tab |
| D7 | Another machine is paired once, with a code shown on the machine whose page it is. It ends after 30 days without use, or when it is removed there (Q8) | that page shows the whole vault | trusting every device of the Tailscale account |
| D8 | **The pairing is kept by the other machine's Erudition, not by its browser.** A click asks the paired machine for a link that works once, within a minute, for that tab | a login kept in a browser for 30 days would be open to every agent that can use that browser, a work account's too; this keeps today's rule of one link, one tab. The price: the pairing's secret lies in a file on the paired machine (`.erudition/ui-paired.json`, readable by the user only), and who takes that file to a machine of the same Tailscale account opens the other's personal page until the pairing is removed | Q8's wording, "pair the PC's browser" |
| D9 | Each account sees through the other machine what it sees at that machine: a personal page leads to the personal page, a work page to the work page (Q10) | the same accounts and the same approved access hold on both | the personal account only |
| D10 | Both directions, each with its own switch and its own pairing (Q11) | the user wants both | the Mac's page only |
| D11 | Off until the personal account turns it on in Settings at that machine. From another machine everything works but changing access, installing or going back a version, the switch and the pairings (scope, Q10) | the riskiest writes stay where the person sits | a setting for what is allowed |
| D12 | Nothing starts the page at login, and nothing keeps the machine awake: that is the user's (Q9). While the switch is on the server doesn't end for want of use | the user keeps the Mac awake; a start at login works differently on each system | a start at login |
| D13 | Requests of other machines come in at a port of their own, and what they may ask is a list of what is allowed | headers can't tell them apart (measured); a route added later is closed until someone opens it | telling them apart by `Host`; a list of what is refused |
| D14 | Erudition adds and removes its own entry in Tailscale's `serve` by its port, never port 443, and never resets | T3 Code serves its own page there | `tailscale serve reset`; a listener on the network of our own |
| D15 | When Erudition is broken or missing, every shell command of a work session is refused, with the command that repairs it. The personal account's go on (Q13) | an unchecked command is the worse end | a warning |
| D16 | A finding of a walk counts once it fails as a test. We fix lost data, access leaks, a false "done" and everyday annoyances; rarer ones go to the backlog, or nowhere when nobody would ever meet them (scope) | of agents' own bug reports 56% were real (arXiv 2510.09907) | fixing whatever is reported |
| D17 | Saved paths run on every pull request; the random walk is run by hand, before a release | a random red would stop an unrelated pull request | the walk in CI |
| D18 | Nothing is deleted from the backlog or from Erudition's notes in the vault before the user has said yes to the list (Q15) | their word | deleting by the rule and telling afterwards |
| D19 | The clean install is measured, and only wrong sentences in the README are fixed. The bar for a launch: under 10 minutes without help (Q16) | v22 finds out what a launch needs, the launch plan does it | building `erudition init` now |
| D20 | **A tab that belongs to a T3 Code thread opens no other machine:** the machines are links in a page opened with `erudition ui` | when a thread passes to the work account, today's page in it is logged out at once, since its agent shares that browser. This machine can't end a login on the other one, so the owner's page there would stay open to it for up to 7 days | links everywhere, with a login over there that ends unless this machine renews it every few minutes (more to build and to get wrong; a candidate for later) |
| D21 | **A work account's shell may ask `tailscale` but change nothing with it** | with `tailscale serve` it could put a program between the two machines, which would then see everything the page sends | leaving it to the README |

**Settled by the coordinator** (say so if you disagree):

- A group of which Home would show one thread and that has no other open one is an ordinary card with the group's name on it.
- When T3 Code doesn't answer, the groups known last stand for ten minutes, so that rows don't scatter for a moment's silence.
- From another machine "Open in Obsidian" opens the vault of the machine you sit at, by the vault's name; the button says so.
- After a restart of a machine its page is back with its first thread or with `erudition ui`. Until then the other one says "Erudition isn't running on <name>. Start a thread there, or run `erudition ui`."

## Non-goals

A list of every open thread; an archive in Erudition; update alerts for other projects; desktop and phone apps (a phone isn't a paired machine); the guard's rare forms; a start at login; waking a machine; both machines' threads on one Home; settling or snoozing from Erudition; `erudition init`; Bombadil as a dependency.

## Dates that aren't tickets

- 2026-12-30: the hints on real prompts (v20 D12).
- from 2027-01-01: count "The page wasn't ready in 5 s" again (08 rule 5).
- 2027-01-02: whether digest drafts may be approved by themselves.
- 2027-01-06: hints against the baseline (v20 D11).
- 2027-02-01: the four working rules of v21/17.

## Needed from the user

Asked in one go at the sign-off. **The user agreed to all of it on 2026-12-25**, D8, D20 and D21 included, and wants it built in one go.

1. **Build mode:** orchestrated.
2. **Reviews:** v21's bar, against 0.24.1. A review fails for one of five things only: an account that sees or does something it shouldn't, lost data, a "done" that isn't true, an everyday case that goes wrong, or anything worse than 0.24.1. A rarer form of a known fault goes to the backlog. Rounds go on without asking while each finds fewer and smaller faults; each round fixes only what was found, and a fresh reviewer reads those fixes.
3. **Merging and releasing without asking:** every ticket but 01 and 06, and 0.25.0 itself, pinned from the work account.
4. **One stop:** 01 and 06 aren't released before the user has seen them on a built vault and has said yes. Until then a constant keeps the switch from being turned on. A fix that changes what an account may see or do comes to the user first, too.
5. **Steps in a personal-account thread that the coordinator starts, on both machines, and no others:** `erudition bootstrap --scope <work account>` after 0.25.0 (the guard's new command in the settings, 02), with its dry run shown first; `erudition doctor` for both accounts; `erudition upgrade` where the Install button can't be used; and one line on each machine, before the build, to see that the login works.
6. **The user's own:** yes or no to the list of deletions (05); the switch and the pairing on each machine once 0.25.0 runs there (11).

## Rules for every ticket

- What shows vault data or another account's work asks `AccountView` and joins the sweep in `tests/test_canary_v6.py`.
- The shared test files (the canary sweep, `test_ui_routes.py`, `page_world.py`, `ui_world.py`, the recorded fixtures) may be touched by any ticket: each adds its own functions at a file's end, and the coordinator resolves the merge.
- `README.md`, `DESIGN.md`, `DIRECTION.md` and `CLAUDE.md` are changed by 10 only, `specs/backlog.md` by 05, 08, 09 and 10; a builder returns the sentences it needs there.
- A time limit in a test is held to the machine's own pace (`tests/pace.py`).
- A test, a check or a walk never calls the real `tailscale` or `t3`: stand-ins on a path given to it. The real ones are used only where a check of 01, 06, 07 or 11 says so. No one runs `tailscale serve reset`, touches port 443 of `serve`, or uses `funnel`.
- A probe that writes runs inside pytest, from a file in the worktree's `tests/`, and asserts that `Path.home()` is a temp one. Generated shell commands run in v21's cage only (`specs/v21/evidence/cage.sb`), with limits on memory, processes and time.
- Several agents test on one machine at once: end only processes you started, each by its own pid.
- The repo is public: no private project, account, machine, tailnet or note name in specs, evidence, tests or commits.

## Amendments

- 2026-12-25: signed off by the user.
- 2026-12-25, the user's yes to the coordinator's four questions from 05's list:
  - 150 points of the backlog are deleted, and it is written anew.
  - Three fixes may change what a work account sees or does: personal repos named with a dot are closed (fix 21), the guard stops three everyday commands that reach the vault from above (fix 25), and it lets harmless searches with the word "python" through (fix 7). 08 may touch `erudition/guard.py` and `erudition/access_plan.py` for them and for fixes 17 and 23.
  - One old repo that no zone claims is shut to work accounts, by the personal account in the vault's manifest.
  - Erudition's own notes in the vault are tidied. What a work account may not write there (two sentences in the note interface, two finished reviews to the archive) is done in a personal-account thread that the coordinator starts, beside the steps named in "Needed from the user".
- 2026-12-25: 05 also wrote `backlog-judged.md`, the evidence for each verdict; it is on the ticket's list now.
- 2026-12-25: 08 starts in parts before 06 and 07 are merged, with the fixes whose files no running ticket touches ([parts](tickets/08-first-fixes/parts.md)).
- 2026-12-26: the walker keeps its map as JSON and needs a claim in `oracle.py` for each control that writes, so 06 and 07 may touch those files of `scripts/walks/` for what they add themselves. They start from 03 merged on trial, while its checks 1, 2 and 7 and its critic are still running.
- 2026-12-26: 07's rule 10 asks T3 Code's lists every 60 s in place of 15 for a project with a thread on Home, and every 10 minutes in place of 60 s for one that has nothing to do with Home. Measured with the first numbers: a list costs 0.84 to 0.95 s of processor time, not the 0.6 s the plan went by, so an open page took 17 to 22% of a core, where 0.24.1 takes none while no thread works. Threads that work are as current as before.
- 2026-12-27, the user's answers to the coordinator's four questions:
  - PR #208, which holds 01 and 06, goes into `main` while the switch is locked (`door.RELEASED = False`). The one stop stays: nobody can turn it on before the user has seen it and has said yes.
  - A pairing opens the personal page of the other machine without a further code, as built. That a program which runs as the owner, a work account's hidden script among them, can use it is said plainly in README and in Settings, where one pairs. Not chosen: a PIN each time, pairing for the work page only, no switch.
  - A work account's command is refused too when its guard hangs or is killed (`"onFailure": "block"` in the hook, Claude Code 2.1.295 or newer). So 02's files `erudition/bootstrap.py`, `tests/test_bootstrap_scope.py`, `tests/test_hook_net.py` and `specs/v22/evidence/hook-shells.md` were opened again for that ([evidence](evidence/hook-shells.md)).
  - T3 Code runs on the PC again: 06's check 7 and 08's part D3 are at work.
- 2026-12-27, the user's yes to the one stop (01 and 06), after a made-up vault to try on both machines, two pictures and the second security reading: the switch is released with 0.25.0. It stays off until it is turned on at each machine. They knew by then that a program on a paired machine can also change what the personal page can change, and that what it changed stays after Remove. `door.RELEASED` is True since; it stays in the code as the way to shut every door at once by a release.
- 2026-12-28: 03's check 7 wanted the saved paths played on a pull request in under 5 minutes. There are 262 of them now, where the check was written for a few dozen, and the job takes about 9 minutes, the one with the broken pages 7 to 8. It delays no merge: the job that runs all tests in one piece takes 23. Left as it is; more runners would buy nothing.
- 2026-12-28: 03 had four readers in place of two. The third planted ten faults and found three that the walker walked past ([evidence](evidence/walker.md)); the fourth reads their cures alone.
