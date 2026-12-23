---
version: v20
status: done
build: orchestrated
---

# v20: The context load tree (Erudition 0.20.0)

## Goal

See how a thread's context came to hold what it holds, write in a project's note what a session on it should read, have the session hinted at it when a prompt calls for it, and see on the project's page whether it was read.

## Where it comes from

The user's decision of 2026-12-21 (declared inputs in a project note's `## Links`; a parent and a cause per context item; declared against actual), the spike of 2026-12-22 (`specs/v19/evidence/load-tree.md`: read it before building any ticket), and the grilling of 2026-12-22, whose ten recommendations the user accepted whole, with sign-off for the build, the release and both machines in advance.

## In scope

| Ticket | What | Wave |
|---|---|---|
| 01 causes | The reader keeps what brought each item in, which files a shell command read, and a session's whole reading | 1 |
| 02 declared-inputs | `### Inputs` read from a project note, and lint L16 | 1 |
| 03 how-it-got-here | A second view of a thread's context: turn by turn, each item with its cause | 2 |
| 04 hints | `always:` inputs named at session start, a matched `when` input named at the prompt | 2 |
| 05 read-or-not | The project page's Inputs: each declared input, how often it was read, and what is read often undeclared | 2 |
| 06 release | Docs, bug sweep, `release/0.20.0` | 3 |
| 07 smoke-run | 0.20.0 on both machines, inputs declared in three notes | 4 |

Between waves 1 and 2 the coordinator commits the seam below. Wave 2's tickets then share no product file. They share four test files (the canary sweep, `test_ui_routes.py`, `page_world.py` and the page's recorded fixtures): each adds its own functions at a file's end, 05 merges after 03, and the coordinator resolves the merge and records the fixtures again.

## The seam (coordinator, after wave 1)

- `ui.py`: `POST /api/load-tree` `{thread}` → `{"tree": …}` from `loadtree.document(config, session, view)`, and `POST /api/inputs` `{path}` → `{"inputs": self.inputs.document(path, view)}`, refusals as `/api/roadmap`'s.
- `threadpage.py`: `Threads.session(thread, view) -> KeptSession | None` finds the bound session and its record as `_context` does, with the split already kept (`sessions.kept_split`; it never asks the program). `loadtree.py` imports `threadpage` (it needs `Shown`), never the other way round; its `document` returns None until 03.
- `inputsread.py`: `class Comparison(config)` with `document(path, view)` and `stop()`; both do nothing until 05. The server keeps one and stops it beside `warmer`.
- `sessionrepo.py`, with its tests: the two rules 03 and 05 share, in a module of their own.
  - `of(config, folder, view) -> SessionRepo(note, repo) | None`: `threadpage.project_of`, and for a folder that is gone (a deleted worktree) the project whose repo's folder name is a part of its path below the home folder, case aside;
  - `roots(config, repo, folders)`: where the repo's files lie for a session that was in `folders`: the checkout of each folder that `repo_of` gives this repo, the worktree a folder that is gone was in (else the outermost of the gone folders the rule above gives this repo), and the repo's folder under `projects_root`. A folder of another repo, the home folder or a folder above the repo is never one. `repo_path(path, roots) -> str | None` compares as `transcript._inside` does (letter case, separators).
- `sessions.py`: `named_by` gets `hint: true` when a hint line in a hook's text named the file (`inputs.hinted` gives what such lines name, without the project's own note), and only then does a hook's mention win over a later one; `Record.words` uses `inputs.prompt_words`.
- `peek.js`: a note's link inside `.how` and inside `.inputs` opens the peek, as one in Story does.
- `CLAUDE.md`: the two modules in the page's layers.

## Non-goals

- What a compaction dropped, and a subagent's own window (both measured in the spike, § 6; their own version). A file only a subagent read counts as unread, and the page says so.
- Inputs in area notes ("areas after", user 2026-12-21).
- Following an input's own inputs (2026-12-21).
- Putting an input's text into the context: hints name, the model reads.
- Editing inputs from the page.
- Scoring what was read undeclared once or twice: that is the work itself.
- Files the person attaches with `@`: 113 transcripts of this repo hold none, so what they look like isn't known.
- A setting for hints: a note without `### Inputs` gives none.

## Decisions

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | Only a declared input never read and an undeclared one read in three sessions or more are called out; the rest is shown without a verdict | 80% of what sessions read is undeclared and is the work itself (spike § 4; user) | both count against the note, as the proposal said |
| D2 | The note's author writes the trigger words: `when planning, version, backlog:`. A word matches a whole word of the prompt, case aside. One word per entry; an entry that can't match (a phrase, `ui.py`) matches nothing and L16 says so | the words are seen and tuned where the inputs are; "accounts" matched 47 sessions of which 19% followed (user) | the model matching a phrase; fuzzy matching |
| D3 | A `when` input is hinted once per session, again after a compaction; at most three lines per prompt. The `always:` inputs are named at every session start, a compaction's included | a hint is worth its tokens once, and a compaction loses it (user) | every prompt |
| D4 | A work account gets hints and the tree, limited to what it may read: an input it can't read isn't mentioned at all, and in the tree it reads names only of notes it may read and files in its own repos | the same rule as everywhere (user) | personal only |
| D5 | "What fills it" stays; "How it got here" is a second view in the same place, swapped by a text button in the section's head, as Story's "Show commands" | adds no panel, divider or tab, which DIRECTION.md makes ask-first (user: "a second view beside it"; the placing is Claude's) | a section of its own; tabs |
| D6 | The direct cause is exact, from the transcript. What named a file before it was read is a second line marked as a guess; nothing is said when nothing named it | the spike: every item has a recorded cause, 70% of notes are named by several items (user) | one parent per item, guessed |
| D7 | A file named in a shell command that reads or searches files (`cat`, `sed -n`, `grep`, `git show rev:path`…) counts as read | 82% of the shell's characters come from such calls; the Read tool alone would call most inputs unread. A search counts because the baseline counted it (spike § 3) | the Read tool only |
| D8 | The comparison covers the sessions of the last 30 days, at most the newest 200, worked out in the page's process and kept in its memory | no file to clean up, nothing about another account's prompts written into the vault; re-reading costs seconds (113 transcripts, 442 MB, are read as JSON in about 4 s) | a cache under `.erudition/` |
| D9 | `vN` in a declared repo path stands for a version folder: the highest `v<number>` that holds the file in a hint, any of them in the comparison | the plan a session needs changes with each version (the approved example) | naming each version |
| D10 | `always:` is only for what neither Claude Code nor a hook loads already, and the README says so; no lint for it | `CLAUDE.md` is loaded in every session; the gotchas note under `always:` was read in 7% (spike § 4) | — |
| D11 | Outside check, two weeks after the release: transcripts, against the spike's 109 sessions (63% of planning sessions read the plan, 7% read the gotchas note). A line followed in under 20% of its matching sessions is narrowed or dropped | judged by what sessions did (user) | — |
| D12 | Declared first in three project notes, the rest after a week of looking (user) | the words need tuning on real prompts | all at once |
| D13 | Orchestrated: 01 and 02 at once, then 03, 04 and 05 at once, each builder in its own worktree with a fresh critic after it | the user asked for it; the files are disjoint and each ticket has checks that can fail | sequential |

## Amendments

- 2026-12-22, sign-off: given by the user with the answers of the same day, before the specs were written ("finish cleanup, write v20 ticket, and continue, you have my sign-off"), for the specs, the build, the release and both machines.
- 2026-12-22, a fresh critic read every ticket against the code: 33 findings. Taken, among them: which folders count as the repo's is one shared rule in the seam (every folder the shell went to would have counted another repo's `README.md`, and shown an account paths it may not see); the tree's viewer rule is a subclass, so "What fills it" keeps its answer; nothing at all is said of a repo the viewer may not read; "hinted by Erudition" only for a line in Erudition's own form; no verdict while sessions are still being read. Not taken: dropping the "declared" words in the tree, which the user approved on 2026-12-21. Left out on its advice: a list of trigger words that matched nothing.
- 2026-12-22, 02's critic (pass): L16 also names a `when` entry with punctuation, which could never match and was passed over in silence.
- 2026-12-22, from the backlog: a message T3 Code relayed from another thread has its own cause (01).
- 2026-12-22, 01: `shellread.py` also reads a run of plain characters of a word at once. Without it every transcript took 1.59 times as long to read as before, over the ticket's 1.5; with it 1.35 to 1.42. git-guard judges by that reader, so the old and the new one were compared on 3.2 million random commands and 11,422 real ones: no difference.
- 2026-12-22, the seam: `inputs.is_hint` became `inputs.hinted`, which gives what a hint line names. Asking only whether a hook's text holds a hint would have called the project's own note, and whatever another hook's line named, "hinted by Erudition".
- 2026-12-23, 01's critic (fail, then fixed): two texts could make the reader slow or large (`../` repeated, and a cache of whole texts, now gone), a result counted as having led to a later call of the same answer, a `Grep` with a relative path was placed in the session's first folder, a prefilter that saved nothing and lost four spellings is gone, and a command over 20,000 characters is not read for files (8 of 11,522 real ones).
- 2026-12-23, 04's critic (fail): the hook read a repo's `origin` itself, since it may not run git at a prompt, and said yes to repos that git and the rest of the code place elsewhere (a rewrite in the person's git config is enough). The session's start, which runs git anyway, now judges and keeps the zone (04, behaviour 4).
- 2026-12-23, 03's and 05's critics (both fail, then fixed): what an account may not read held in both, but two breaks that would have told it of hidden notes passed every test of 03, and 05 kept a transcript it couldn't open for a moment as a session that read nothing. A background task's turn now says its report's summary, and the questions of one viewer no longer wait for all that another's need read.
- 2026-12-23, the bug sweep of the version (fafe028..32c86ed, high): 7 findings, 2 important, 6 fixed with failing tests. An account's question about Inputs ran git once for every file its sessions read in a repo the note doesn't name; Claude Code's record of an interruption and its `/context` and `/compact` counted as prompts; a version the note spells out (`specs/v3/…`) counted for every other (05, behaviour 3); `git show` after a `cd` to another folder was placed in the first one. The seventh, that a file read by a shell command whose later part failed isn't counted (128 of 5,436 real calls), stays as 01 has it and is said in the README.
- 2026-12-23, a second critic of 03 and 05: 03 passed. 05 failed on one blocker, fixed with failing tests: when the machine's settings couldn't be read for a moment, a session was kept as one that read nothing. A third, on the sweep's fixes and the docs, failed the sweep: a prompt in one entry with the record of an interruption was dropped with it (none of the 19 records in this account's 238 transcripts holds one). Fixed too, with `git show` after a `cd` to a folder that isn't known, the README's sentence on an account's repos, a test that needed a fast machine, and five behaviours that no test held. Left as it is: a transcript that can't be read at all is tried again at every question.
- 2026-12-23, on the release PR, whose macOS jobs run nowhere else: the test of a 50 MB transcript is measured against the machine's own JSON parsing in place of 2 seconds, which one runner missed by 0.06 (PR 173); a macOS job may take 30 minutes, since one was cancelled at 20 with its tests still passing (PR 174); and a flaky test of v15 was right: a sync that ended while the page read its result was told by the one before it, so held access files went unsaid until the page asked again. Fixed with a failing test.
- 2026-12-23, before the release PR's next round, what a review of those three and the suite at six times this machine's cores found: the JSON limit is 5, since CI already measured 3.6, and a first read in a new process has one too; a sync that starts while the page reads the last result is now told as well; 05 could read one session whole before it had placed the rest, so a page that asked between the two said too few sessions until that read ended. Fixed with failing tests. Eight tests that gave another process three seconds or less to answer now wait for it, give it more, or need no other process. The tests of what a session's start says allow the page's server more than the 5 s of a real start. That limit has its own tests, and one more holds the server's start to 8 times what importing it takes (1.7 to 2.4 here).
- 2026-12-23, the release PR's fourth round: 01's test of a long text took 2.03 s of processor time on an Intel Mac, limit 2, where this machine takes 0.02. Every time limit in the tests was then compared with what CI's Macs had measured. Six tests of hostile texts and the two of the page's answer are held to passes over a megabyte of text (`tests/pace.py`), and three more got a wider limit. Each still fails on a broken reader.
- 2026-12-23 (07, smoke run, and the close): 0.20.0 runs on both machines. The counts on the project's page that day are the baseline for D11's look (`evidence/smoke.md`), not the spike's: the declared words differ from those the spike matched. Of the three notes with inputs one has no `repo:`, so its lines are never hinted. A hint names the files of the checkout the session is in, so a checkout that is behind is sent to an older version's plan. Doctor isn't green on Windows, for two required skills missing there since before v20.
