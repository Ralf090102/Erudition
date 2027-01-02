# 04 passages: evidence

2027-01-02, on the Mac (macOS, Python 3.15), with other builds running beside (load 9 to 15), so the times are not
the machine's best. The runs shown here were capped in memory and time; none held more than 0.8 GB.

## Gates

```
uv run ruff check erudition tests        All checks passed!
uv run mypy erudition                    Success: no issues found in 94 source files
pytest -n 2 tests/test_passages.py tests/test_code_rules.py     104 passed in 20.08s
pytest -n 0 -m speed tests/test_passages.py                     14 passed, 53 deselected in 7.93s
```

## 1 to 3: this repo's texts and 2,000 made-up ones

```
PASSAGES_SEEDS=2000 pytest -n 0 -s tests/test_passages.py -k "made_up or texts_of_this_repo"
made up: 2000 notes, 1015 over 6,000 characters, median share 0.029
repo: 721 texts, 157 over 6,000 characters, median share 0.206
2 passed, 65 deselected in 68.90s
```

With `PASSAGES_SEEDS` set, every section of every text is asked for; a normal run has 150 notes and asks for three
sections of each repo text.

- **1.** Every line that isn't empty is held once and in order, `L<first>-<last>` gives the passage's text (a piece of
  a long line stands in that line), none of several words is over 1,200 characters, and the headings are those of
  `lint.parse_note`. The repo's 721 texts give 5,737 passages, the longest of several words 1,200 characters.
- **2.** Each of the sections (3,470 in the repo) came by its name, or by its lines when the name fits several, and
  held what the outline said.
- **3.** No outline was over 4,000 characters or a third of its text:

  | | long texts | median share | largest share | longest outline |
  |---|---|---|---|---|
  | this repo | 157 | 20.6% | 32.8% | 3,964 |
  | made up | 1,015 | 2.9% | 32.8% | 3,983 |

  The made-up notes are far longer than real ones, so their share says little.

The made-up notes found two faults on the way, both cured: one in the module (a `<!--` in the middle of a line paired
with a later comment and hid a real heading; found by the 150), and one in the generator, which only the 2,000 found (a
note that began with `---` by chance and closed it with `...` 80 lines later).

## 4: the edge cases of the PRD

Each has its expected answer written into `tests/test_passages.py` by hand:

| edge | test |
|---|---|
| empty text, front matter alone | `test_an_empty_text_and_front_matter_alone`, `test_empty_front_matter_only_and_windows_line_ends` |
| no heading | `test_a_note_without_headings_gives_the_beginnings_of_its_head` |
| a heading twice | `test_a_name_that_fits_several_gives_their_places` |
| levels that jump | `test_levels_that_jump_keep_what_is_above` |
| 5,000 headings | `test_five_thousand_headings` |
| a code block never closed | `test_a_code_block_that_is_never_closed` |
| `\r\n`, no line break at the end | `test_empty_front_matter_only_and_windows_line_ends`, `test_windows_line_ends_in_the_outline` |
| a line of 1 MB | `test_a_line_of_a_megabyte` |
| a table of 3,000 rows | `test_a_table_of_three_thousand_rows` |
| headings that are links or an emoji | `test_headings_are_compared_without_case_emphasis_links_and_spaces` |
| underlined headings | `test_underlined_headings_are_none_and_hashes_at_the_end_are_dropped` (they are none, as in `lint`) |
| letters of two code units | `test_letters_that_take_two_code_units_count_as_one` |

## 5: a megabyte of each hard kind

The speed test passes with a limit of 1.0 s each. One run of a script over the same texts, in seconds:

| 1,000,000 characters of | cut | outline and its text | section by name | by lines |
|---|---|---|---|---|
| one line of words | 0.008 | 0.005 | 0.004 | 0.005 |
| one line of one word | 0.002 | 0.002 | 0.002 | 0.002 |
| headings only | 0.438 | 0.449 | 0.478 | 0.166 |
| one long heading | 0.022 | 0.017 | 0.118 | 0.018 |
| a table | 0.078 | 0.094 | 0.022 | 0.022 |
| nested lists | 0.010 | 0.008 | 0.006 | 0.006 |
| a flat list | 0.363 | 0.312 | 0.073 | 0.080 |
| short lines | 0.392 | 0.289 | 0.085 | 0.088 |
| unclosed code | 0.336 | 0.336 | 0.075 | 0.078 |
| brackets on one line | 0.008 | 0.005 | 0.005 | 0.004 |
| brackets on many lines | 0.373 | 0.283 | 0.082 | 0.084 |
| unclosed comments | 0.180 | 0.146 | 0.082 | 0.064 |
| unclosed front matter | 0.163 | 0.132 | 0.049 | 0.051 |
| blank lines | 0.254 | 0.280 | 0.210 | 0.214 |

### Steps and memory

Beside the times, `test_the_steps_and_what_is_held_grow_with_the_text_only` holds `cut`, the outline and `section` to
50 lines of the module run and 400 bytes held for each character of the text. Measured over 18 kinds of 20,000
characters, the most were 23.5 lines and 164 bytes (headings of three characters each). So a loop that stops advancing
fails by its count after a bounded number of steps.

## 6: a fresh agent with the outlines alone

A fresh agent was given one file with the outlines of five long specs and was told to read nothing else (it made that
one read). The expected sections were fixed before it was asked. **10 of 10 right** (8 needed).

| question | expected and named |
|---|---|
| Is there a date after which no new ticket of that version may be started? | `v21/plan.md`, Order and cut line |
| Does the open page get news over a stream, or does it keep asking, and how often? | `v21/plan.md`, Decisions |
| Which fixes go out as a small release before the redesign? | `v17/plan.md`, Before v17: 0.17.2 |
| Which ticket took over the finding about Ctrl-C on Windows? | `v17/plan.md`, Where the review's findings went |
| How many CI runs were red in late December, and how many were false alarms? | `v23/plan.md`, Where it comes from |
| May somebody raise a time limit so that a red run turns green? | `v23/plan.md`, Rules for every ticket |
| Which spelling of a path let a work session commit in a personal repo on Windows? | `v6/plan.md`, Post-release |
| Can a grant expire, or was that left out? | `v6/plan.md`, Non-goals |
| Is a phone app or a desktop app being considered? | `backlog.md`, Not now, by the user |
| Where is it noted that a Markdown link in a note's line shows as raw text? | `backlog.md`, The page, by the walker |

It called three of its own answers guesses (1, 4 and 9): short sections show no beginnings, so only the heading tells
what is in them.

## Variants broken on purpose

Each was one run, capped at 2 GB and 120 s, with the module put back before the next. None had to be ended by the cap.

| broken | red |
|---|---|
| nothing stays whole | 4 tests |
| comments hide nothing | 3 tests |
| code fences not seen | 4 tests |
| a cut wherever the window ends (no guarantee of a step forward) | the step count, for a word longer than a passage |
| no `A > B` names | 1 test |
| beginnings shown although headings are left out | 1 test |
| headings dropped in order, not by depth | 1 test |
| no beginnings | 7 tests |
| work that grows with the square of a line | the speed test of one line of words |
| a copy of the text kept for each line | the memory bound |
