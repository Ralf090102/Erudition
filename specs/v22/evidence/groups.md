# The groups of T3 Code (2026-12-26)

For the checks 1 and 7 of `../tickets/07-groups/eval.md`. Every name, title and id here is made up.

## The real answers and the stand-in's (check 1)

T3 Code 0.1.18 (nightly of 2026-12-22) on the Mac, asked only to read. The answers were kept outside the repo, compared by their keys and by the type of each value, and deleted. `tests/page_world.py` holds one of each with made-up values (`T3_SHOWN`, `T3_LISTED`), and the stand-in answers from those.

| | `t3 thread show <id> --json` | `t3 thread list --json --project <id or folder>` |
|---|---|---|
| Shape | `{thread, messages, error}` | a bare list; `[]` and a line break for a project without threads |
| `group` {id, name} | only for a thread that is in one | the same |
| `projectId`, `settled`, `snoozed` | always | always |
| `archived` | always | never: it leaves archived threads out |
| Subagents' threads | shown | left out |
| Time | 0.6 to 2.3 s | the same, of it 0.84 to 0.95 s of the processor |

- One project's 58 rows held 14 threads in 4 groups. The list by the project's id and the one by a folder in it were the same, and `show` said the same of each of those threads as the list did.
- Of 7 projects 2 had no thread. A project that T3 Code doesn't know ends with 1 and says so on stderr.
- The walker's own stand-in (`scripts/walks/world.py`) is a shell script that says only the keys the page reads, in the same places and of the same types. That was compared once by hand, under sh, dash and bash; no test holds it.
- Of 246 names, titles, paths and ids in the real answers none was found in the ticket's changes.

What no test can tell is that a later T3 Code still answers so. One that doesn't say `settled` counts as too old to know of groups, and its cards stay as they were.

## Speed (check 7)

A built vault with 12 projects that have a repo (42 project pages in all), 380 threads of which 60 are on Home, and 40 groups, all of them shown there. Other tests ran on the Mac the whole time, so the state before the ticket (`d1b93406`) was measured beside it, at the same moments, without groups.

| `scripts/page_speed.py` | Target | With the groups | Before |
|---|---|---|---|
| Vault files read, documents sent, while nothing changes | 0, 0 | 0, 0 | 0, 0 |
| Largest project page | 45 KB | 12.2 KB | 12.2 KB |
| Inputs asked again, side by side | 200 ms | 65 ms | 70 ms |
| Home after one note's change, 60 threads there, side by side under load, 16 times each | 50 ms | median 93, least 70 | median 95, least 70 |
| The same, 15 threads on Home in 11 groups | 50 ms | median 89, least 62 | median 87, least 69 |

Under that load both miss the 50 ms alike. In the calm moments of an earlier run (this machine no slower than the reference of the target) it was 35 to 60 ms with 60 threads in 40 groups against 34 and 37 ms before, and 32 to 33 ms with 15 threads in 11 groups against 31 to 33.

## How often T3 Code is asked (rule 10)

Programs started in ten minutes for six projects of which two have a thread on Home, one of those threads at work; `test_what_ten_minutes_of_a_page_ask_of_t3_code` counts them with a moved clock.

| | Lists | Shows | of them for the thread at work |
|---|---|---|---|
| An open page | 24 | 40 | 38 |
| Three tabs | 24 | 40 | 38 |
| A page that only pings | 0 | 39 | 37 |
| None | 0 | 0 | 0 |

The 24 are ten for each of the two projects on Home and one for each of the other four. At 0.84 to 0.95 s each they take 3.4 to 3.8% of a core; before the rule was changed it was 116 lists for an open page (16 to 18%) and 60 for one that only pinged. The shows are as many as before the ticket. The lists are asked for one at a time (`test_lists_are_asked_for_one_at_a_time_as_often_as_their_threads_matter_and_never_without_a_page`).
