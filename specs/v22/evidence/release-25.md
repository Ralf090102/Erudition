# v22/10: 0.25.0, released and installed

Begun on 2026-12-27, on the Mac this is built on (macOS, Python 3.15). The user's word on the switch between machines (tickets 01 and 06) came on 2026-12-27, before the merge that turned its constant.

## Before the merge

| Check | Result |
|---|---|
| the bug sweep, v0.24.1 to acab1634, `erudition/`, `scripts/attack.py` and the workflows | seven findings, none a leak or lost data; below |
| `scripts/attack.py`, with the page open to the owner's other machines (the tests' stand-in for Tailscale) | three runs as a work account looks for more than it may see, 35 questions to the door among them, with the owner's headers: nothing found. Three with one protection taken away: the planted text found each time, so the test can see a leak. With a shell: files found by reading them, the limit that the README names |
| the release texts, read against the code by a fresh reader | failed: four passages on the other machine's page (what it needs, how it is closed by hand, Tailscale's operator on Linux, what the health file says). All four are put right, and the smaller points but for two that are left to the page's own words |
| what no reader had seen, read by a fresh one at 202589dd | passed: nothing above the bar. One point that was worse than 0.24.1 is fixed (an objective unticked past the third done one went out of sight when another program ticked one), with a check that also holds the rest of the list to the note. The attack's sandbox now starts no real `tailscale`. Five sentences of the README are put right |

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
