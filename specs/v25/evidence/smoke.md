# 0.30.0 as it is used

The installed version, the real vault, real sessions, 2027-01-01. Both machines went from 0.26.2 straight to 0.30.0, by the user's press on the page's button.

## The window didn't show, on either machine

The user: "installed on both, though the installing popup window didn't show for both windows and macOS".

That is as planned (plan.md, "The version in use does the installing"): an install is done and shown by the version that was there before, and the window came with 0.27.0. `state.json` says `from` 0.26.2, and 0.26.2 has no `installwindow.js` and writes no `steps.json`; there is none beside the versions of either machine. The first install that shows the window is the next one, from 0.30.0. The user had been told with 0.27.0 and 0.27.1, and not again in the message that asked for this install, which is where it belonged.

What is proven of that next install: on the Mac three real ones in a browser, with the window, its steps and its end ([release-27](release-27.md)). On Windows CI installs for real and holds the record of the steps and the page's document; that the window was *seen* there in a real install is still to come.

## The Mac

| What | What was seen |
|---|---|
| `erudition --version` | 0.30.0 |
| doctor for the work account | nothing failed; the one warning that was there before (the vault's own hooks) |
| Home, in a window of 1680 and of 400 | the working threads with their charts, what waits, today's Log beside or below; nothing wider than the window |
| a thread with 193 events, 13 times compacted | wide: one panel over the whole width, its chart with each compaction marked, the story beside what fills it and what waits; narrow: one column as before. "Asking what fills it" gets its answer after some seconds |
| Memories, 38 new | wide: the list with a reader, the first new one chosen and nothing marked as seen; narrow: the list as it was |
| three projects, 21, 3 and 0 open objectives | the panel leads with the draft that waits, with what is next, and with the four weeks alone; under it one line for each thing. The project with nothing open has no empty half |
| errors in the browser's console | none, in ten views at each of the two widths |

Looked at in a browser without a window, logged in with the page's own link and signed out at the end. Every request that changes something would have been stopped; none was made. Home was read as the sidebar reads it, which counts as no visit.

## The numbers

| | Before (the last version that was installed and measured here) | 0.30.0 |
|---|---|---|
| `git-guard` (`hook_speed.py --run`, medians of 25) | 29 ms, 2.6 bare starts (0.26.1) | 29 ms, 2.5 and 2.6 |
| `prompt` | 58 ms, 5.3 (0.26.1) | 59 and 58 ms, 5.1 and 5.2 |
| the page's server, tabs just loaded | 52.1 % of a core, 17.2 questions a second (0.26.1) | 52.6 to 60.5 %, 16.9 questions |
| the page's server, all tabs quiet | 7.7 % (0.26.1) | 9.0 %, 2.2 questions and 15.7 pings a second |
| the largest of 9 project pages (`page_speed.py`, limit 45 KB) | 26.4 KB (0.25.0) | 27.0 KB |
| Inputs of the project with most sessions, 200 (limit 200 ms) | 141 ms (0.25.0) | 53 and 49 ms |
| Home, the middle of ten polls | 40 ms at a load of 17 to 22 (0.25.0) | 12 ms |
| while nothing changes | | no vault file read, no document sent, over 20 s |
| a thread's document | | 153 KB in 133 ms, 104 KB in 65 ms |
| Memories' document | | 47 KB in 27 ms |

0.26.3, which the ticket names, was never installed here. Each view stood still after at most 0.6 s, but Memories once after 1.0 s, when two browsers loaded it at the same moment.

**The tabs stay quiet** (v23's open check): looked at every 15 seconds for 25 minutes, 12:16 to 12:41, with the user's own tabs open beside their threads. 2.2 questions a second in the middle and 3.6 at most, where all of them awake ask 17; 15 to 30 pings; 7.6 to 19.2 % of a core, 11.9 in the middle, the look itself among it. With 0.26.1 all tabs had woken six times in 95 minutes. Whether the number in the page's title changed in these 25 minutes, which is what woke them then, wasn't written down.

## The PC

Read by a session there, which changed nothing; its checkout had the scripts of 0.26.2. That it looks right is the user's to say, who has it open.

| What | What was seen |
|---|---|
| `erudition --version` | 0.30.0; `state.json` says from 0.26.2, and there is no `steps.json` |
| the page's server | one, of 0.30.0, since the install |
| doctor for the work account | the same one warning as on the Mac |
| `git-guard`, by the launcher | 166 and 167 ms, 3.5 bare starts (173 and 169 ms, 3.5, with 0.26.2 on 2026-12-31) |
| `prompt`, by the launcher | 248 to 250 ms, 5.2 and 5.3 (261 and 253 ms, 5.3 and 5.2) |
| both, straight from the version's folder | 115 and 116 ms, 195 to 197 ms, with 0.30.0 and with 0.26.2 alike: the launcher takes about 50 ms of each call, as it did before |
| `page_speed.py` | no file read and no document sent while nothing changes; the largest project page 27.1 KB; Home 38 ms |
| Inputs of the project with most sessions (82) | **204, 200, 193 and 202 ms, where under 200 is asked.** The files that read them are the same in 0.26.2 and 0.30.0, and the limit is that of the Mac; the PC was not measured before |

## What was found

| What | Whose | What becomes of it |
|---|---|---|
| a Markdown link in a note's line is shown as it is written, with its address; where such a line is a project's next objective, it is the largest text of the page | older than v25: 0.26.2 writes objectives and State that way too | backlog, "The page, by the walker" |
| on the PC, Inputs take as long as they may, or 4 ms longer | older than v25: nothing that reads them changed | backlog, "The page, by the walker" |

No fault of v25, so there is no 0.30.1.
