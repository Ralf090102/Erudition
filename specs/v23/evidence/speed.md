# What is slow, measured on 2026-12-25 and 26

One Mac, one of its accounts, the last 8 days; other work was going on. The hooks and the running page server are the installed 0.24.1 on Python 3.15. The replay is the v22 branch, on a built vault of 1,000 notes with copies of real transcripts. **Windows wasn't measured.**

No single function was found that is ten times too slow. The time goes into work that is done again and again.

## The page's server

- 490 minutes of processor time in 15 h 41 min: about half a core, day and night. Two later looks of 30 s: 41% and 51%.
- Since its start: 1,007,215 questions, 406,849 documents built, 5,354 sent (76 built for each one sent), 391,279 walks through the vault.
- 17.7 questions a second, so about 18 tabs that ask once a second (reckoned from the rate, not counted). T3 Code opens a page beside each thread.
- `live.js` asks only while `document.visibilityState` is `visible`. A tab in T3 Code that wasn't on screen said `visible`, had the focus and drew 74 frames in 1.5 s. So the page can't tell that way that nobody sees it.

| Replay over HTTP | Share of a core |
|---|---|
| 18 tabs, as today | 29.1% |
| 1 tab | 8.4% |
| 18 tabs, one look a second for all | 14.3% |
| 1 tab, one look a second for all | 5.1% |

`Documents.ask` takes a look of its own for each document it builds on a kept look (`if look.kept: look = self.look()`), and for a reason: whose a file is, is judged by a look, so what is read is read right after one. The replay's shared look didn't keep that; a real one has to.

## The hooks

| Hook | Times | Median | 95th percentile | Together |
|---|---|---|---|---|
| `session-start` | 613 | 1.9 s | 6.3 s | 23.7 min |
| `stop` | 1,218 | 0.47 s | 2.7 s | 16.9 min |
| `git-guard` | 27,622 | 104 ms (measured apart) | – | about 48 min |
| `prompt` | 1,287 | 0.27 s (one run) | – | about 6 min |

**`git-guard`:** the check takes 1.6 ms. 104 ms through the launcher, 95 without it. Of a start that imports all its modules: Python itself 22 to 27 ms, the standard library about 27, 40 dataclasses about 20, 93 regular expressions 8 to 13, the rest our own code. A start with only a small set of the standard library takes 40 ms. A question from `sh` to a process that runs already: 17 ms there and back, without any check in it.

**`session-start`:** two runs watched, 2.6 and 1.8 s. In the second, `git fetch` took 1.1 s. 47% of the starts come within 5 minutes after another start on the same machine, 24% within one.

**`session-start` and `stop`** ask git for the origin of each repo in the projects folder, one after another (`denyrules.survey`): ten such questions take 121 ms, and 44 ms when asked at once. One `stop` that was watched took 0.74 s and started 22 programs: deny rules 166 ms, lint 205 ms.

## Smaller

- **The MCP server's start:** 0.7 s for each session, of which 0.56 s is the `mcp` library.
- **The first read of a transcript of 161 MB** after the server starts: 3.4 s, spread over many functions, 0.47 s of it JSON. The next look takes 1 ms.
