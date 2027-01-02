# 04 passages: evidence

2027-01-02, on the Mac (macOS, Python 3.15), with other builds running beside (load 6 to 18), so the times are not the
machine's best. Every run was capped in memory and time; none of those shown here held more than 0.8 GB.

## Gates

```
uv run ruff check erudition tests        All checks passed!
uv run mypy erudition                    Success: no issues found in 94 source files
pytest -n 2 tests/test_passages.py tests/test_code_rules.py     129 passed in 20.30s
pytest -n 0 -m speed tests/test_passages.py                     16 passed, 78 deselected in 71.57s
pytest -n 2 -m texts                                            19 passed in 8.28s
```

## 1 to 3: this repo's texts and 2,000 made-up ones

```
PASSAGES_SEEDS=2000 pytest -n 0 -s tests/test_passages.py -k "made_up or texts_of_this_repo"
made up: 2000 notes, 1024 over 6,000 characters, median share 0.030
repo: 722 texts, 158 over 6,000 characters, median share 0.206
2 passed, 92 deselected in 95.99s
```

With `PASSAGES_SEEDS` set, every section of every text is asked for; a normal run has 150 notes and asks for three
sections of each repo text.

- **1.** Every line that isn't empty is held once and in order, `L<first>-<last>` gives the passage's text (a piece of
  a long line stands in that line), none of several words is over 1,200 characters, and the headings are those of
  `lint.parse_note`. The repo's 722 texts give 5,749 passages, the longest of several words 1,200 characters.
- **2.** Each of the sections (3,478 in the repo) came by its name, or by its lines when the name fits several, and
  held what the outline said.
- **3.** No outline of a text over 6,000 characters was over 4,000 characters or a third of its text:

  | | long texts | median share | largest share | longest outline |
  |---|---|---|---|---|
  | this repo | 158 | 20.6% | 33.2% | 3,983 |
  | made up | 1,024 | 3.0% | 33.2% | 3,984 |

  The made-up notes are far longer than real ones, so their share says little. In a short note the line that says what
  isn't shown may stand over the third (prd 5); the made-up notes are held to that too.

The made-up notes found two faults on the way, both cured: one in the module (a `<!--` in the middle of a line paired
with a later comment and hid a real heading; found by the 150), and one in the generator, which only the 2,000 found (a
note that began with `---` by chance and closed it with `...` 80 lines later).

## The critic's first round

Each fault got its test first. Against the module as it was: 8 failed, 68 passed.

| fault | now | test |
|---|---|---|
| `A > B` found nothing when a title holds ` > ` | a name is matched against whole titles, from its end | `a_path_may_pass_through_titles_that_hold_its_sign` |
| a short note's outline could lose every heading without a word | the head gets at most half the room, the count line always stands, no bare cut | `in_a_short_note_the_head_gives_way_before_the_headings_do` |
| a code block in a callout was cut though it fits | fences count behind the quote's marks | `a_code_block_inside_a_callout_stays_whole` |
| a callout's item ended at an empty `>` (found on the way) | it goes on, as at an empty line | `an_item_in_a_callout_stays_whole_with_what_belongs_to_it` |
| with `\r\n` the head's size was too small | counted in the note's own characters | `the_head_of_a_windows_note_is_counted_as_it_stands` |
| `C#` found nothing for `## C#` | a name loses closing `#` as a title does | `a_name_loses_its_closing_hashes_as_a_title_does` |
| rules without a test | see 7 | |

## The critic's third round

2027-01-02, evening. Two layouts cut a thing that fits: text right below a callout or an item that ends in a code block
or a table, and a quote in an item that ran on into the callout below it. Nothing was lost in either. Cured as a rule,
so for every end that leaves no paragraph open (code, a table, a heading, a rule, an item without words) and for
everything that begins inside an item or a callout.

```
pytest -n 2 tests/test_passages.py tests/test_code_rules.py     155 passed in 17.34s
pytest -n 2 -m speed tests/test_passages.py                     19 passed in 32.76s
pytest -n 2 -m texts                                            19 passed in 9.06s
```

- **The critic's own generator and checker,** which read the ticket without the module, on the same 6,000 notes (141
  million characters): 27 things that fit were cut before, none now. What it still lists are names of signs alone and
  names that end in a bare ` > `, as before and as settled.
- **This repo's 751 texts** are cut exactly as before, and their outlines are the same.
- **Switched off, one at a time,** in copies, beside an unbroken one that stays green: 19 of 19 red, the critic's five
  that no test had held among them (only the nearest heading above counts; only a space after `#`; a code fence goes on
  with a quote; no line goes on with an item; a table goes on past its rows), and the closing `#` in a path's parts.
- Small ones cured with it: an accent counts the same however it is written, and a heading titled `L41-58` is found
  where the note has no such lines.
- Left: `a_b` doesn't find `a\_b`, nor `x` a title `[x][1]`.

## The last look, and markdown itself as the judge

2027-01-02, night. A fourth critic, who looked at the last cure alone, found two more endings after which text right
below still counted as part of a callout or an item: a rule with blanks (`* * *`), and code by its indent. No text was
lost. The owner settled it: cured with tests, and merged when a markdown reader agrees, without another critic.

The cure is the rule of markdown, in place of a list of endings: what stands right below belongs to the thing above only
while a paragraph is open. `markdown-it` (CommonMark and tables) says of made-up notes which callouts and items there
are, and each that fits must stand whole in one passage.

| | before | now |
|---|---|---|
| callouts and items that fit and are cut, in 48,000 made-up notes (rules, tables, code, comments, underlines, tasks, tabs, nested), of 41,296 that fit | 216 | **0** |
| the third critic's generator and checker, 4,000 notes | | 0 |
| this repo's 751 texts | | each cut as before, and the outline is the same |
| each new line broken alone, in copies, beside an unbroken one that stays green | | 37 of 37 red |
| a megabyte of each kind that the new lines read (comments that never close, rules, underlines, code in items …) | | 0.40 s at most |

The comparison found three more faults on the way, all cured: a comment that never closes swallowed the lists below it;
in a callout, a line that isn't indented goes on with the item above it; and an item in one callout ran on into the next
callout behind an empty line.

**Where it leaves markdown on purpose,** as the ticket says: `2.` right below text begins an item (by markdown only `1.`
does, and then a list below a table in one of this repo's tickets lost its items). And a table whose rows don't begin
with a bar is text. Of 21,348 tables that fit, 443 are cut, nearly all of them such ones; 30 were whole before, by luck, and 2 the other way round.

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

The limit is told in passes of `pace` (`within.passes`: the best of three in processor time): **15 passes**. One pass
took 0.060 s at the least seen here (load 6; 0.083 at load 8 to 16), so a second is about 16 passes on this Mac, and
the limit is held to 15. The Mac was never quiet while this was measured; a quieter one makes more passes of a second,
and 15 stays the limit.

```
pytest -n 0 -m speed tests/test_passages.py     16 passed, 78 deselected in 71.57s
```

One run of a script over the same texts at load 6, seconds of processor time (passes):

| 1,000,000 characters of | cut | outline and its text | section by name | by lines |
|---|---|---|---|---|
| one line of words | 0.004 (0.1) | 0.001 (0.0) | 0.000 (0.0) | 0.000 (0.0) |
| one line of one word | 0.001 (0.0) | 0.000 (0.0) | 0.000 (0.0) | 0.000 (0.0) |
| headings only | 0.367 (5.4) | 0.399 (5.6) | 0.462 (6.5) | 0.145 (2.0) |
| one long heading | 0.020 (0.3) | 0.019 (0.3) | 0.121 (1.7) | 0.019 (0.2) |
| a table | 0.063 (0.9) | 0.070 (1.0) | 0.009 (0.1) | 0.010 (0.1) |
| nested lists | 0.004 (0.1) | 0.003 (0.0) | 0.001 (0.0) | 0.001 (0.0) |
| a flat list | 0.391 (5.6) | 0.283 (3.1) | 0.033 (0.5) | 0.036 (0.5) |
| short lines | 0.321 (4.0) | 0.227 (3.4) | 0.040 (0.6) | 0.042 (0.6) |
| unclosed code | 0.373 (4.9) | 0.348 (3.8) | 0.067 (0.7) | 0.066 (0.7) |
| brackets on one line | 0.005 (0.1) | 0.001 (0.0) | 0.001 (0.0) | 0.001 (0.0) |
| brackets on many lines | 0.422 (4.6) | 0.294 (3.5) | 0.049 (0.6) | 0.048 (0.5) |
| unclosed comments | 0.182 (2.0) | 0.157 (1.6) | 0.026 (0.3) | 0.026 (0.3) |
| unclosed front matter | 0.179 (1.9) | 0.125 (1.3) | 0.022 (0.3) | 0.021 (0.3) |
| blank lines | 0.159 (2.1) | 0.151 (1.8) | 0.095 (1.2) | 0.088 (1.1) |
| empty quotes | 0.518 (6.7) | 0.414 (5.1) | 0.047 (0.6) | 0.046 (0.6) |
| headings of a sign | 0.418 (5.4) | 0.459 (5.9) | 0.319 (3.7) | 0.206 (1.9) |

The slowest takes 6.7 of the 15 passes. None came within a quarter of the limit.

### Steps and memory

Beside the times, `test_the_steps_and_what_is_held_grow_with_the_text_only` holds `cut`, the outline and `section` to
50 lines of the module run and 400 bytes held for each character of the text. Measured over 17 kinds of 20,000
characters, the most were 21 lines and 164 bytes. So a loop that stops advancing fails by its count after a bounded
number of steps.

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

The outlines of the final module were compared with the ones that agent read: three are the same, and two (`v21`,
`v23`) show one line more, since the count line now reserves only what it needs. So every answer is still there.

## 7: each rule of prd 1 to 7, switched off alone

Each row is one run of `tests/test_passages.py` without the speed tests, capped at 2 GB and 120 s, with the module put
back before the next. All 65 turned a test red; none had to be ended by the cap. Four turned none red at first (a line
end before a space, an empty `>` inside code, a quoted code block that ends with its quote, and one that ends at an empty
line); each has its test now.

| prd | switched off | red |
|---|---|---|
| 1 | only the nearest heading is given | `a_note_is_cut_at_its_headings` and 3 more |
| 1 | the first line is one too early | `a_note_is_cut_at_its_headings` and 6 more |
| 1 | the text not letter for letter | `empty_front_matter_only_and_windows_line_ends` and 1 more |
| 1 | a line falls between two passages | `a_block_is_closed_by_its_own_kind_of_fence` and 22 more |
| 2 | headings are no place to cut first | `a_note_is_cut_at_its_headings` and 12 more |
| 2 | an empty line no sooner than an item | `an_empty_line_is_the_place_to_cut_before_an_item_is` |
| 2 | an item no sooner than a line end | `a_list_item_stays_whole_with_what_belongs_to_it` and 7 more |
| 2 | a row no sooner than a line end | `paragraphs_items_and_rows_give_a_beginning_each_and_what_belongs_to_them_none` |
| 2 | a line end no sooner than a space | `a_line_end_is_a_place_to_cut_before_a_space_in_the_line_before` |
| 2 | a long line is cut inside a word | `a_longer_line_is_cut_at_spaces_and_a_single_word_is_not` and 1 more |
| 2 | neighbours are not joined | `a_block_is_closed_by_its_own_kind_of_fence` and 20 more |
| 2 | a code block doesn't stay whole | `a_block_is_closed_by_its_own_kind_of_fence` and 5 more |
| 2 | a list item doesn't stay whole | `a_list_item_stays_whole_with_what_belongs_to_it` and 3 more |
| 2 | a nested item doesn't stay whole | `a_nested_item_stays_whole_with_what_belongs_to_it` |
| 2 | an item in a callout doesn't stay whole | `an_item_in_a_callout_stays_whole_with_what_belongs_to_it` |
| 2 | a callout item ends at an empty `>` | `an_item_in_a_callout_stays_whole_with_what_belongs_to_it` |
| 2 | a callout doesn't stay whole | `a_callout_stays_whole_when_it_fits` |
| 2 | no code block in a callout | `a_code_block_inside_a_callout_stays_whole` |
| 2 | an empty `>` in code is an empty line | `an_empty_line_of_a_quote_inside_code_is_no_empty_line` |
| 2 | a quoted fence goes on past its quote | `a_fence_in_a_quote_ends_with_the_quote_and_closes_no_block_outside` |
| 2 | a quoted fence goes on past a blank line | `a_fence_in_a_quote_ends_with_the_quote_and_closes_no_block_outside` |
| 2 | `~~~` closes a block of ``` (what stays whole) | `a_block_is_closed_by_its_own_kind_of_fence` |
| 2 | an unclosed code block doesn't stay whole | `a_code_block_that_is_never_closed_stays_whole` |
| 2 | `+` makes no item | `each_mark_of_a_list_makes_an_item[marks2]` |
| 2 | `1)` makes no item | `each_mark_of_a_list_makes_an_item[marks4]` |
| 3 | the head is no passage of its own | `a_note_is_cut_at_its_headings` and 6 more |
| 4 | a section ends after its empty lines | `the_outline_has_each_heading_with_its_lines_and_size` and 3 more |
| 4 | a section's characters are one off | `the_outline_has_each_heading_with_its_lines_and_size` and 8 more |
| 4 | beginnings from 1,401 characters | `only_a_section_over_1500_characters_gets_beginnings[1500-0]` |
| 4 | beginnings from 1,801 characters | `only_a_section_over_1500_characters_gets_beginnings[1501-2]` |
| 4 | beginnings also above headings | `the_outline_has_each_heading_with_its_lines_and_size` and 3 more |
| 4 | no beginnings | `the_outline_has_each_heading_with_its_lines_and_size` and 8 more |
| 4 | beginnings of 100 characters | `the_outline_has_each_heading_with_its_lines_and_size` and 2 more |
| 4 | the head whole up to 700 | `what_follows_a_long_first_line_of_the_head_has_its_beginnings` and 2 more |
| 4 | the head whole up to 500 | `a_head_of_over_600_characters_is_shown_as_far_as_its_lines_fit` and 3 more |
| 5 | half of the note instead of a third | `no_beginning_is_shown_while_a_heading_is_left_out_even_where_one_would_fit` and 2 more |
| 5 | 5,000 characters instead of 4,000 | `over_the_limit_the_beginnings_go_first` and 2 more |
| 5 | beginnings although headings are out | `the_beginnings_go_before_the_deepest_headings_do` and 1 more |
| 5 | headings go in order, not the deepest first | `then_the_deepest_headings_go` |
| 5 | no line says what isn't shown | `the_beginnings_go_before_the_deepest_headings_do` and 5 more |
| 5 | the head takes all the room | `in_a_short_note_the_head_gives_way_before_the_headings_do` |
| 5 | the last line is cut off at the third | `the_line_that_says_what_is_left_out_stands_even_when_it_alone_is_over_the_third` |
| 6 | a section without what is below it | `a_section_comes_with_all_below_it` and 4 more |
| 6 | case counts | `a_section_comes_with_all_below_it` and 4 more |
| 6 | emphasis counts | `a_name_loses_its_closing_hashes_as_a_title_does` and 1 more |
| 6 | underscores count | `headings_are_compared_without_case_emphasis_links_and_spaces` |
| 6 | links count | `headings_are_compared_without_case_emphasis_links_and_spaces` |
| 6 | numbers of spaces count | `headings_are_compared_without_case_emphasis_links_and_spaces` |
| 6 | no `A > B` | `a_path_names_a_section_below_another` and 3 more |
| 6 | no path through a title with ` > ` | `a_path_may_pass_through_titles_that_hold_its_sign` |
| 6 | the headings above in any order | `a_path_names_the_headings_above_in_their_order` |
| 6 | no `L41-58` | `lines_are_named_as_the_outline_gives_them` and 3 more |
| 6 | a text although several fit | `a_name_that_fits_several_gives_their_places` and 1 more |
| 6 | only the first of several places | `a_name_that_fits_several_gives_their_places` and 2 more |
| 6 | no fit gives an empty answer | `a_path_names_a_section_below_another` and 7 more |
| 6 | a name keeps its closing `#` | `a_name_loses_its_closing_hashes_as_a_title_does` |
| 6 | no marks before a name | `a_name_copied_from_the_outline_with_its_marks_is_found` |
| 7 | headings in code blocks count | `headings_in_code_front_matter_and_comments_are_none` and 4 more |
| 7 | headings in front matter count | `headings_in_code_front_matter_and_comments_are_none` and 2 more |
| 7 | front matter can't end in `...` | `front_matter_may_end_in_dots` and 1 more |
| 7 | `<!-- -->` hides nothing | `headings_in_code_front_matter_and_comments_are_none` and 3 more |
| 7 | `%% %%` hides nothing | `headings_in_code_front_matter_and_comments_are_none` and 1 more |
| 7 | `~~~` closes a block of ``` (headings) | `a_block_is_closed_by_its_own_kind_of_fence` and 1 more |
| 7 | inline code is read as marks | `made_up_notes_are_cut_outlined_and_asked_for` |
| 7 | a title keeps its closing `#` | `underlined_headings_are_none_and_hashes_at_the_end_are_dropped` |

### Time and memory, broken on purpose

| broken | red |
|---|---|
| a cut wherever the window ends (no guarantee of a step forward) | the step count, for a word longer than a passage, long words and long lines |
| work that grows with the square of a line | the speed test of one line of words |
| a copy of the text kept for each line | the step and memory bound, 6 kinds |
