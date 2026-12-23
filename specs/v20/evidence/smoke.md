# Smoke run: 0.20.0 as installed

Left out: vault paths, note names, and the prompts and commands of real threads. "The project's note" is the note of this repo.

## Step 1: the personal account, on the Mac

Run 2026-12-23 in a personal-account thread, which reported "ok", counts and versions only.

| Step | Result |
|---|---|
| The declared-inputs text in the vault's note interface, with a row for L16; the proposal deleted | ok. Two other notes still link to the proposal, and lint's L7 now names both. The interface's rule table never had rows for L14 and L15; left as it is |
| The pin set to 0.20.0, committed and pushed | ok |
| `erudition upgrade` | 0.19.0 → 0.20.0. Exit 1, "installed, but a doctor failed": the work account lacked the new prompt hook, which the next step adds. The README said doctor only warns until then; it says now that a work account's fails |
| `erudition bootstrap --yes`, and `--scope` for the one work account | ok; both accounts' settings hold `erudition hook prompt` under `UserPromptSubmit` |
| `erudition doctor` for each | exit 0 for both. The work account keeps the two warnings it had under 0.19.0, `vault_hooks` and `identity` |
| `erudition lint`, L16 on the three notes with inputs | none. Lint as a whole exits 1 for one L3 finding (a note's size) that has nothing to do with this version |
| A new session in this repo, asked about planning | both lines found in its transcript: "Declared in … for every session" at the start, `declares for "planning"` at the prompt |

## Step 2: the work account, on the Mac

Inputs are declared in the three project notes the account may write (D12): 7 lines, 2 and 3. The third note has no `repo:`, so its lines reach the project's page and no session.

### A hint, and the read after it

A new session in this repo was asked which version was built last and what its goal is, in a prompt that holds "planning". Its transcript, in order:

```
hook  UserPromptSubmit  [[…]] declares for "planning": `specs/board.md`, `specs/v20/plan.md`, `specs/backlog.md` (what is decided and open). Read what you need.
use   Bash              the three files
use   Read              specs/board.md
use   Read              specs/v20/plan.md
```

The installed 0.20.0 reads the same transcript as the prompt having led there: both `Read` items carry `named_by: {'event': 'UserPromptSubmit', 'hint': True}`, which the page writes as "hinted by Erudition".

In the checkout that sessions usually start in, which was 101 commits behind, the same line named `specs/v19/plan.md`: a hint knows the files that are there.

### How it got here

The page of the thread that built this version, seven compactions old, in a headless browser on the installed page: the second view opens from "What fills it", lists the 34 turns since the last compaction with their items and tokens, newest first and open, tells the person's turns from background tasks, and ends with the line on what is a guess. No page error, no request that left the page's own server.

### Inputs

The project's page: every line of the note's block with its words, its targets and their size, then what was read often and isn't declared (the first two: evidence files of older versions, in 11 sessions each). The second question of the same page was answered in 0.8 s. No page error, no answer of 400 or more, no request elsewhere.

**The baseline for the look in two weeks (D11).** The sessions of the last 30 days, 111 of them, nearly all from before any hint was given:

| Declared | Read in | Matching sessions | |
|---|---|---|---|
| always: the gotchas note | 9 | 111 | 8% |
| planning: the plan | 52 | 60 | 87% |
| planning: the board | 23 | 60 | 38% |
| planning: the backlog | 22 | 60 | 37% |
| release: `README.md` (both headings) | 11 | 21 | 52% |
| decision: the decisions note | 6 | 34 | 18% |
| accounts: `README.md#Access` | 4 | 9 | 44% |
| design: `DESIGN.md` | 11 | 20 | 55% |
| design: `DIRECTION.md` | 9 | 20 | 45% |
| architecture: the review note | 2 | 9 | 22% |
| architecture: `WHY.md` | 5 | 9 | 56% |

The share of planning sessions that read the plan isn't the spike's 63%: the words are others, and a version was planned and built in between. The look compares with this table.

## Step 3: Windows

Run 2026-12-23 by agents on the personal account there, which reported as in step 1.

`erudition upgrade` refuses on Windows while any other `erudition` runs, and an agent's own session runs one, its MCP server. So the upgrade ran from a one-off scheduled script that waited until the agent's session was over and nothing had run `erudition` for 30 seconds.

| Step | Result |
|---|---|
| The vault | fast-forwarded to the 0.20.0 pin |
| `erudition upgrade` | 0.19.0 → 0.20.0, the script's log ends `DONE`; `upgrade --check` then says "installed (pypi), matches the pin" |
| `erudition bootstrap --yes`, and `--scope` for the work account | exit 0 for both; both accounts' settings hold `erudition hook prompt` under `UserPromptSubmit` |
| `erudition doctor`, personal | **exit 1**, for one check: `required skills`, two skills the manifest asks for that the account there doesn't have. Not from this version: the manifest has asked for them since 2026-12-19, and the vault's Log has the same two missing there on 2026-12-21, under 0.16.0. Installing them is the user's to decide |
| `erudition doctor`, work account | exit 0, with the two warnings it has on the Mac |
| A new session in this repo, asked as in step 2 | the start line and the hint for "planning" are in its transcript, and it then read `specs/board.md` and the plan the hint named. That was v19's: the checkout there is 103 commits behind |
| `erudition ui --link` | the page answers 200 |

The script and its scheduled task are deleted.

## What the smoke run found

No fault in 0.20.0's code. One sentence of its README was wrong (step 1, the upgrade). And one fault in the page's own checks, seen when they ran in five parts at once: Playwright's `all_inner_texts` finds the rows and then reads them, and a row the page replaced in between gives its text without spaces ("08:16BakeryLogged:"). On a page that redraws without a pause 53 of 300 readings were wrong. The checks now read rows only while all of them are on the page (0 of 300), and the whole set passes on the released code: 317 checks, 0 failed.

## The look in two weeks

An objective in the project's note, dated 2027-01-06, names what to measure (the table in step 2, and the 20% of D11); one dated 2026-12-30 is the week's look before more notes declare inputs (D12).
