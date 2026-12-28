# v22/10: 0.25.0, released and installed

Begun on 2026-12-27, on the Mac this is built on (macOS, Python 3.15). The user's word on the switch between machines (tickets 01 and 06) came on 2026-12-27, before the merge that turned its constant.

## Before the merge

| Check | Result |
|---|---|
| the bug sweep, v0.24.1 to acab1634, `erudition/`, `scripts/attack.py` and the workflows | seven findings, none a leak or lost data; below |
| `scripts/attack.py`, with the page open to the owner's other machines (the tests' stand-in for Tailscale) | three runs as a work account looks for more than it may see, 35 questions to the door among them, with the owner's headers: nothing found. Three with one protection taken away: the planted text found each time, so the test can see a leak. With a shell: files found by reading them, the limit that the README names |
| the release texts, read against the code by a fresh reader | failed: four passages on the other machine's page (what it needs, how it is closed by hand, Tailscale's operator on Linux, what the health file says). All four are put right, and the smaller points but for two that are left to the page's own words |
| what no reader had seen, read by a fresh one at 202589dd | passed: nothing above the bar. One point that was worse than 0.24.1 is fixed (an objective unticked past the third done one went out of sight when another program ticked one), with a check that also holds the rest of the list to the note. The attack's sandbox now starts no real `tailscale`. Five sentences of the README are put right |
| the last cures of the walks through the page itself (what an account lost goes from the way back and from Home's cards; a refusal is told where the person is; Compact only where the server does it), read by a fresh reader | passed |
| the cures of the machines' walks ("Try again", Pair, a late off, a second refusal), read by a fresh reader | passed: 350 tests, 71 page checks and 1,562 random rounds of the switch; each cure's test fails without it |
| the walks through the switch, the codes and the pairings, read by a fresh reader | failed on what they can't see: nine of fifteen planted faults went by, all about codes and pairings. The door's own tests hold the first three of them. The walks got an account of their own of each code and pairing; [walker.md](walker.md) |
| the cure of the last lost text (a "Reword" whose save nobody heard of), read by one fresh reader after another | six rounds: failed, passed with notes, passed with notes, failed, failed, passed. Each cure had left or brought another order of events, the fifth an everyday one (ticking the objective whose form is open). The last cure takes the others' bookkeeping away, and each case has its page check; the last reader ran 2,542 random steps on it without a fault. [walks.md](walks.md) tells of every round |
| a pairing code that is only nearly right (its first or second half, its first or last sign wrong, one sign too many) | refused, each counts as a wrong try, and the fifth ends the code. The door's test had tried only a code with every sign wrong; with the comparison cut to one half, to the first seven signs or to a beginning, it fails now |
| 0.24.1 on a vault that holds 0.25.0's `ui-machines.json`, `ui-paired.json` and a machine file with `page` | doctor for both accounts, lint, the rail, Home, Settings (Machines, Versions) and Health say the same as without them |
| the README's commands on Windows, in a home of their own, with 0.25.0 from its wheel | every command does what the README says, `access`, `zone` and `erudition ui` left out, which a work account may not run. Two sentences are added: an install from source goes on in the background there, and `bootstrap` registers plain `erudition` |
| every page check on Windows, at a2dc2411 | 608 run, 597 pass. The other 11 fail for what the checks do (the backlog names each), and pass with that put right |
| the first run of v22's tests on CI's Macs | two true faults, one test that rested on the clock, and five jobs over their 30 minutes. The first fault: on a Mac whose Python is python.org's, Homebrew's or Apple's, an upgrade said that nothing ran from uv's old install any more while sessions did, and offered the command that deletes it. `ps` names another program there than the one that was started; its environment has the right one, which is read now (`_commands` in `versions.py`). The second, rare and as in 0.24.1: Stop warned "git commit failed: On branch main" when another git, as Obsidian's plugin runs one, committed in the moment in which Stop's own had found nothing to commit. It tries again now, and a test plays that moment by git's own recorded answer. The time: `cryptography` has had no wheel for Intel Macs since June 2026, and each cold cache compiled it for 3 to 6 minutes |
| every page check, on c747e97b's page | 594 run, one failed: a killed server's port was still held, by a program that it was just starting (found by trying: 1 of 269 kills beside such programs, 0 of 290 without, 0 of 100 beside open connections). `kill` waits for the port now, and the check passes three times over |
| the second run on CI's Macs | the upgrade, and the shards that ended, passed but for three tests: two of the first run's cures rested on the clock themselves, and are cured by what git said and by which start is counted. The third copied the walks' made-up world while git tidied its remote in the background: a push leaves the tests' switch for that behind, so each repo of that world has its own now, with a test |
| the saved walks on CI, a slower machine | one path fell once, after two runs in which it held: the answer to one memory's "Delete" closed the question that was open at another. Nothing was lost, and 0.24.1 does the same. It closes only its own now, with a page check that fails before it |
| every page check, on the release's page | 609 run, one failed under load and passed alone: a roadmap's answer that came once its view was left had the roadmap asked twice on coming back. Found by playing that order; cured in `live.js`, and the check holds the order fixed. A second check fell under the same load, since it measured a line that a redraw had just taken away: it measures in one step now |

## What the sweep found

| Finding | What became of it |
|---|---|
| a machine whose page was opened and closed before doctor ever ran shows on the others as "report can't be read" | fixed: such a file is removed, which 0.24.1 reads right too |
| an image that never comes keeps its placeholder: its limit was lost when `ask` got named options | fixed, with a page check |
| a project folder that goes away while a work account reviews drafts ends the whole review | fixed at the listing that was new in v22; the two that 0.24.1 had too are in the backlog |
| a held `ui-machines.json` that just changed ends the logins of the other machines' tabs, and doctor then says the page is closed | backlog: it takes more than five seconds of another program's hold in one moment. One press opens the page again, or, if doctor ran just then, the next doctor run or server start brings the address back |
| a message with a line "User message:" of its own, under a notice of T3 Code's, is cut at that line | backlog: the other cut would harm the commoner notices that quote an agent |
| `machines.js` has a timer of its own beside `live.js` | no change: made on purpose, and CLAUDE.md names it with this release |
| "Look again" asks for a sync with `read` | no change: a sync that is asked for twice does no harm, and the page says when no answer came |

And by the reader of the texts, in the code: doctor failed the README's own `vault_path = "~/my-vault"` (fixed), and on Linux the refused switch named no way on (fixed).
