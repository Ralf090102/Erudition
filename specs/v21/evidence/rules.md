# v21/21: which rule is checked by what

Run 2026-12-24 on macOS with Python 3.15.2. Each rule of the audit that nothing enforced ends here with a check or as "prose only". A check in this repo was broken on purpose in a copy of the tree, and the test named beside it failed. Rows marked **coordinator** have their check in the vault's skills; the last column says what is to be seen there.

## The rules

| Rule | Check | Why, and where it was seen failing |
|---|---|---|
| no client names in vault notes | lint **L17** (error) | A word list on the machine can decide it, and the list stays out of the vault. Seen failing: variants 1 to 14 |
| a rule names its check, or says that it has none | lint **L18** (warn), `erudition lint --accept-rules` for the old ones | The words can be found, so a new rule can't come in without either. Seen failing: variants 15 to 24 |
| stop at secrets in a diff | git-guard, ticket 27 | **Open until 27 is built**: nothing in this ticket checks it, and 27 shows its own test failing |
| a builder's diff stays in its may-touch list | **coordinator**: a script beside the skill compares `git diff --name-only` with the ticket's list | Two lists can be compared. To see: a diff with one file outside the list ends with an error that names the file, one inside passes, and the coordinator's step names the script |
| `--ci-fallback` only where the note allows it | **coordinator**: `merge_gate.py` reads the note | The decision is a line in the note. To see: the flag is refused for a note without the decision and for a note that can't be read, and works with it |
| no new files on a done version | the ticket gate, for the tools that edit files | The file is there or it isn't. Seen failing: variant 28 |
| the same, by a shell | prose only in the `ticket` skill (**coordinator**) | The gate can't see it, see below. To see: the skill says so and carries the mark |
| act only on what is owed | **coordinator**: the script that lists what is owed | To see: the list comes from the script, and the skill's step names it |
| a comment never widens authority | prose only | What a comment asks for is a matter of reading |
| nothing in the repo beyond the change | prose only | The review looks; no list says what a change needs |
| acting only after the user confirmed the grilling | the ticket gate, in a project with versions; elsewhere prose only | A plan's status is a word the gate reads; a chat has none. Seen failing: variant 29 |
| copied company code | prose only | Nothing on the machine knows whose code it is |
| a third party's instructions are data | prose only | A matter of reading |
| the build mode only on the user's word | prose only | The word is said in the chat |
| one level of subagents | prose only | The harness starts them, and no hook of ours sees the level |

A rule that gets a check names it in its own paragraph or list item, as `enforced: <what>`; one without says `prose only`. The marks in the vault's skills are the coordinator's.

## A file that a shell makes on a done version

What was seen, step by step, before the test was written:

| Step | The gate |
|---|---|
| Write of a new file | refused |
| the shell command that makes the file | not asked: its matcher is `Edit\|Write\|NotebookEdit`. Asked anyway, it passes, as the call names no file |
| Edit or Write of the file the shell made | passes as polish, as the file is there |
| Write of the next new file | refused |

`test_a_file_that_a_shell_makes_on_a_done_version_is_not_blocked` holds this. The gate wasn't changed.

## What a file of client terms does

| `erudition-client-terms.txt` | What happens |
|---|---|
| missing, empty, blank lines or signs only | no term. An account with a professional zone gets "client terms: none on this machine" |
| spaces at the ends, byte order mark, `\r\n` or `\r`, no line end | read as if they weren't there |
| characters of a pattern, as `.*` | taken as they are; a line without a letter or digit is no term |
| one letter | a term like any other, where it stands alone |
| a term of 5,000 characters | found, across lines too |
| 5,000 lines | all are looked for |
| not UTF-8, or larger than 1 MB | not used, "client terms: … so it isn't used", exit code 1 |
| a link, a file with a second name, a folder, a pipe | the same: through a link, an account's lint could tell what a hidden note says |
| held by another program | waited for up to a second, then the same; a Stop keeps its earlier findings and tells none twice |

## What it costs

The whole command on 2,000 made-up notes (10.2 MB of this repo's own prose), counted in instructions of the process, which don't depend on what else the machine does. The middle of two runs; they differed by less than 1%.

| Terms file | G instructions | against the same run without a file | against a run before this ticket (9.70) |
|---|---|---|---|
| none, empty, or not UTF-8 | 6.59 | 0% | −32% |
| one name | 6.94 | +5% | −28% |
| 20 names | 7.49 | +14% | −23% |
| one letter (`q`) | 7.10 | +8% | −27% |
| the letter `a`, which makes 1,947 findings | 7.70 | +17% | −21% |
| 5,000 lines, of one or two words, with accents or without | 7.83 to 7.93 | +19% to +20% | −18% to −19% |
| 5,000 lines in Greek letters | 6.99 | +6% | −28% |
| a term of 5,000 characters | 7.06 | +7% | −27% |
| characters of a pattern | 7.26 | +10% | −25% |

No file makes a run of today longer. Two patterns that ran on every line, for links and for inline code, now run only on lines that hold `[[` or a backtick, and that saves more than the longest list costs. Without that saving 5,000 lines added 12.5%, 20 names 9% and one name 3%. The rest is the floor of the method: every word of every note is looked up once.

## Broken variants

Each was made alone in a copy of the tree. All 30 were caught; row 14 holds two.

| # | Broken on purpose | Caught by |
|---|---|---|
| 1 | a term counts inside a word | `test_l17_leaves_a_term_inside_a_word_alone` |
| 2 | an account's run reads every account's terms | `test_a_term_is_learnt_by_no_other_account`, `test_twins_are_told_the_same` |
| 3 | the finding quotes the line | `test_no_finding_quotes_a_term` |
| 4 | L7 quotes a link as it is | `test_no_finding_quotes_a_term` |
| 5 | a project's own name is a term | `test_l17_leaves_the_name_of_a_project_folder_alone` |
| 6 | a link to another file is read as the terms | `test_a_file_of_terms_that_is_another_file_is_not_read` |
| 7 | a second name of another file is read as the terms | the same |
| 8 | bytes that are no text are guessed at | `test_what_an_odd_file_of_terms_does` |
| 9 | a file that can't be read counts as none | `test_a_held_file_of_terms_loses_an_account_no_finding` |
| 10 | a Stop keeps what it quoted before the word was a term | `test_a_term_that_is_new_in_the_file_is_in_no_state_after_it` |
| 11 | a Stop doesn't look whether the terms changed | `test_a_term_that_is_added_is_in_the_next_stops_state_though_no_note_changed` |
| 12 | the summary is silent without a file | `test_the_summary_says_when_no_client_term_is_known` |
| 13 | a vowel sign that is no accent counts as a letter of its own | `test_the_search_finds_what_a_reader_finds` |
| 14 | `ß`, `é` and the like aren't spelled out; accents that stand alone keep their order (two variants) | the same |
| 15 | the list of accepted rules isn't read | `test_accepted_rules_are_told_no_more_and_a_changed_one_is_new` |
| 16 | a check anywhere in the file is enough | `test_l18_reads_a_check_in_the_rules_own_paragraph_or_item` |
| 17 | the placeholder `<what>` is a check | the same |
| 18 | a work account accepts rules | `test_only_the_personal_account_accepts_rules` |
| 19 | the list names the files | `test_the_list_of_accepted_rules_names_no_file_and_no_text` |
| 20 | a broken list counts as none | `test_a_list_that_cant_be_read_loses_no_finding_and_tells_none_twice` |
| 21 | an account is told that a rule is new, whatever the list says | `test_an_account_cant_check_whether_a_rule_is_new` |
| 22 | rules are accepted while a skill can't be read | `test_nothing_is_accepted_while_a_rule_file_cant_be_read` |
| 23 | L18 tells its lines in the order of their text | `test_l18_tells_its_lines_in_their_order` |
| 24 | an account is told which file is the personal template | `test_an_account_cant_check_whether_a_rule_is_new` |
| 25 | links are looked for only where one is embedded | `test_l7_link_forms` |
| 26 | the gate takes a file that a shell made for new | `test_a_file_that_a_shell_makes_on_a_done_version_is_not_blocked` |
| 27 | the gate is asked before a shell too | the same |
| 28 | the gate lets a new file pass on a done version | `test_done_version_blocks_new_files` |
| 29 | the gate lets a plan pass that isn't agreed | `test_a_plan_still_being_planned_blocks` |

## Not seen here

- A file that another program holds open, on Windows: the tests stand in for it.
- The real vault (check 6 of the eval): the coordinator's, with the findings read one by one.
