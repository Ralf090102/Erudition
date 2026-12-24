# v21/21: which rule is checked by what

Run 2026-12-24 on macOS with Python 3.15.2. Each rule of the audit that nothing enforced ends here with a check or as "prose only". A check in this repo was broken on purpose in a copy of the tree, and the test named beside it failed. Rows marked **coordinator** have their check in the vault's skills; the last column says what is to be seen there.

## The rules

| Rule | Check | Why, and where it was seen failing |
|---|---|---|
| no client names in vault notes | lint **L17** (error) | A word list on the machine can decide it, and the list stays out of the vault. Seen failing: variants 1 to 14, 30 to 36, 38 to 50, 64 to 77, 81, 83 and 85 to 86 |
| a rule names its check, or says that it has none | lint **L18** (warn), `erudition lint --accept-rules` for the old ones | The words can be found, so a new rule can't come in without either. Seen failing: variants 15 to 24, 51 to 63, 78 to 80, 82, 84 and 87 |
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

A rule that gets a check names it in its own paragraph or list item, as `enforced: <what>`; one without says `prose only`. A list item goes on after an empty line as long as the text stands further in than the item's mark. A quote after an empty line belongs to the item only if its `>` stands further in too: `- must a`, an empty line and `> prose only` is a rule without a mark. The marks in the vault's skills are the coordinator's.

## A file that a shell makes on a done version

What was seen, step by step, before the test was written:

| Step | The gate |
|---|---|
| Write of a new file | refused |
| the shell command that makes the file | not asked: its matcher is `Edit\|Write\|NotebookEdit`. Asked anyway, it passes, as the call names no file |
| Edit or Write of the file the shell made | passes as polish, as the file is there |
| Write of the next new file | refused |

`test_a_file_that_a_shell_makes_on_a_done_version_is_not_blocked` holds this. The gate wasn't changed.

## Which notes are read for client terms

Every note but the archive and what is rendered, its name and its text. A vault exempts folders from the rules for note types, and an inbox is one of them, so exempt notes are read too. A path in a finding of L17 has `***` for a term; the same path beside another rule's finding, and in the state's list of files, is as it is. The name of a folder is no finding of its own.

Paths that read alike without the term are numbered in the order of the real paths, from the first: `00-Inbox/*** call.md (1)`, `(2)`. Every note that the run may see counts, one without a finding or held by another program too, so a number changes only when such a note is added, renamed or removed. An account's numbers leave no gap for a note it can't see.

Between two words of a term, blanks, dashes and low lines on one line all count as the blank, and a line break does as before: `a b` is found in `a_b`, `a-b` and `a - b`, and not in `ab` or in `a` with a list item `- b` below it. A dash or low line that the term has itself is looked for as it is written, so the term `a-b` isn't found in `a b`. What is a word hasn't changed. A project's own name is left alone as the search would find it: with a project folder `A-B`, the term `a b` is no term.

## What a file of client terms does

| `erudition-client-terms.txt` | What happens |
|---|---|
| missing, empty, blank lines or signs only | no term. An account with a professional zone gets "client terms: none on this machine" |
| spaces at the ends, byte order mark, `\r\n` or `\r`, no line end | read as if they weren't there |
| characters of a pattern, as `.*` | taken as they are; a line without a letter or digit is no term |
| one letter | a term like any other, where it stands alone |
| a term of 5,000 characters | found, across lines too |
| 5,000 lines | all are looked for |
| not UTF-8 (UTF-16 or the ANSI code page, as Windows PowerShell 5 writes it), larger than 1 MB, or without the right to read it | not used, and an error of its own: "error erudition-client-terms.txt: L17 isn't UTF-8 text, so it isn't used: save it as …" |
| a link, a file with a second name, a folder, a pipe | the same: through a link, an account's lint could tell what a hidden note says |
| held by another program | waited for up to a second, then not used, "client terms: … can't be read just now", exit code 1 |

## A Stop while a rule's own file can't be read

The files are the terms, the approved accounts that say whose terms there are, and `System/rules-baseline.json`. In each case the rule's earlier findings stay, and what changed meanwhile is told once after it, never twice.

- A broken file of terms that is then deleted or emptied: the notes that wait for it go on waiting, and are told once a good file is there. What changes while there is no file isn't added to them.
- A file that was told as broken, and whose accounts or bytes another program then holds: what was said stands, so it isn't told again. The same file broken in another way is told as new.
- The stamp that lets a Stop end early has the mode of `System/rules-baseline.json` in it. A list that gets its read right back, or a folder that is removed from its place, is noticed by the next Stop though no note changed.

| | No waiting mends it | Another program holds it |
|---|---|---|
| told | once, by the first Stop that sees it, a machine's first Stop too | not at all |
| counted in the state, so in `CURRENT.md` and Health | one error for each file | no |
| the next Stop on an unchanged vault | ends early: 95 M instructions, 18 ms (before: 3,732 M, 640 ms) | reads the vault again |

A work account hears of its own file, and of the list only where it may write it. The personal account's message says whose file it is, its state doesn't.

## What it costs

At a Stop, on 2,020 made-up notes, 300 of them exempt; the middle of nine and of seven runs, twice, less than 3% apart:

| | before round 2 (`bdadb67`) | now |
|---|---|---|
| unchanged vault, 50 terms | 98 M | 96 M |
| one changed note, 50 terms | 4.42 G | 4.29 G |
| one changed note, no file | 3.81 G | 3.57 G |

Exempt notes and names cost 2.5% more. A line is now asked for a fence, a heading and an image only when it holds the characters of one, which saves 5 to 6%; 150,000 random notes were read as before.

Round 3 against round 2 (`df314e5`), side by side on one such vault: 94 M and 94 M unchanged, 4.00 G and 4.01 G with one changed note. A term in a note's name adds 0.3 G to a Stop that reads (3.60 G and 3.91 G), as each path is then masked to find those that read alike. A term of which every word is an everyday one costs 11 M, 0.3% of a Stop, since most notes with that word are searched for the whole term; 5,000 such terms made a Stop of 57 G in round 2 and of 59 G now.

The whole command, measured at `bdadb67`, on 2,000 other made-up notes (10.2 MB of this repo's own prose), counted in instructions of the process, which don't depend on what else the machine does. The middle of two runs; they differed by less than 1%.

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

Each was made alone in a copy of the tree. All 88 were caught; row 14 holds two. Rows 64 to 87 are round 3's, and 81 to 87 are the forms that had slipped past the tests before it.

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
| 30 | "and more" from the seventh line on | `test_l17_is_an_error_of_the_note_that_names_its_lines` |
| 31 | a file of terms that changes while it is read is taken as read | `test_a_file_of_terms_that_is_written_while_it_is_read_is_read_again` |
| 32 | accounts that can't be read are none | `test_the_personal_run_says_when_it_does_not_know_the_accounts`, `test_accounts_that_cant_be_read_just_now_are_asked_for_again` |
| 33 | the stamp of the terms without the file's time | `test_a_stop_sees_a_file_of_terms_that_changed_in_its_time_alone` |
| 34 | the stamp is kept for a file that is held | `test_a_file_of_terms_that_was_held_is_read_at_the_next_stop_though_nothing_changed` |
| 35 | a quote is cut before it is masked | `test_no_finding_quotes_a_term` |
| 36 | an account that isn't on this machine is counted | `test_an_account_that_isnt_on_this_machine_isnt_missed` |
| 37 | another home is asked about as it is spelled (ticket 22) | `test_another_homes_vault_is_asked` |
| 38, 39 | L17 reads linted notes alone; it reads the archive and rendered files too | `test_l17_reads_the_notes_that_are_exempt_from_the_rules_for_notes_too` |
| 40, 41 | names aren't read; the path is shown as it is | `test_l17_reads_a_notes_name_and_shows_it_without_the_term` |
| 42 | the masked path stands for the path | the same |
| 43 to 46 | a broken file of terms is told at each Stop; isn't counted; isn't told by the first Stop; is read again at each Stop | `test_a_file_of_terms_that_no_waiting_mends_is_told_by_the_first_stop_and_counted` |
| 47, 48 | what changed meanwhile is forgotten; only what changed last waits | `test_a_file_of_terms_that_cant_be_read_loses_no_finding_and_tells_none_twice` |
| 49 | a held file of terms is taken for a broken one | `test_a_file_of_terms_that_was_held_is_read_at_the_next_stop_though_nothing_changed` |
| 50 | the state says whose file is broken | `test_an_account_hears_of_its_own_broken_file_alone` |
| 51 | an account's Stop tells of a list it can't write | `test_a_broken_list_an_account_may_only_read_is_told_by_the_command_alone` |
| 52, 53 | nobody is told how old rules are accepted; it is said where there is a list | `test_without_a_list_it_is_said_how_the_old_rules_are_accepted` |
| 54 | the list of rules is written in place | `test_a_list_that_cant_be_written_leaves_the_old_one_whole` |
| 55 | a held list is taken for a broken one | `test_a_list_that_cant_be_read_loses_no_finding_and_tells_none_twice` |
| 56 to 58 | rules are accepted while a folder of them can't be listed; while one above can't; any closed folder refuses | `test_nothing_is_accepted_while_a_folder_of_rules_cant_be_listed` |
| 59 | a folder in the list's place ends in a traceback | `test_a_folder_in_the_place_of_the_list_is_told_as_a_sentence` |
| 60 | an empty line ends a list item | `test_l18_leaves_a_rule_with_its_check_alone` |
| 61, 62 | all that is indented belongs to the item; a fence before an empty line doesn't end it | `test_l18_reads_a_check_in_the_rules_own_paragraph_or_item` |
| 63 | a Stop tells of rules whose age it can't check | `test_a_stop_is_silent_of_rules_whose_age_it_cant_check` |
| 64 to 66 | paths that read alike have no number; a path that is alone has one; a held note isn't counted | `test_notes_that_read_alike_without_the_term_are_numbered` |
| 67 to 69 | a dash between a term's words is no blank; a low line is none; the blank goes on into a list item | `test_l17_takes_a_dash_and_a_low_line_for_the_blank_between_two_words` |
| 70 | a dash that the term has itself is taken for a blank | `test_l17_looks_for_a_dash_that_the_term_has_itself` |
| 71, 72 | a project's name is left alone only as it is written; it is left alone however the term is written | `test_l17_leaves_a_projects_name_alone_as_it_would_find_it` |
| 73, 74 | nothing waits once the broken file is gone; every file that isn't there is waited for | `test_a_note_waits_while_the_broken_file_of_terms_is_gone` |
| 75, 76 | what was said of a file is forgotten while it is held; a file is known by its place in the row | `test_a_file_of_terms_that_was_broken_and_is_held_once_is_told_once` |
| 77 | what was said of a file is kept for good | `test_a_file_of_terms_that_no_waiting_mends_is_told_by_the_first_stop_and_counted` |
| 78 | the stamp without the list's mode | `test_a_list_that_gets_its_right_to_be_read_back_is_read` |
| 79 | a quote after an item is the item's | `test_l18_leaves_a_rule_with_its_check_alone` |
| 80 | the margin is measured with the quote's marks | `test_l18_reads_a_check_in_the_rules_own_paragraph_or_item` |
| 81 | a file that is broken in another way is the same as before | `test_a_file_of_terms_that_is_broken_in_another_way_is_told_again` |
| 82 | a list that stays broken is counted twice | `test_a_list_that_stays_broken_is_counted_once` |
| 83 | after a first Stop with a broken file every old note is told | `test_a_file_of_terms_that_was_broken_at_the_first_stop_tells_of_no_old_note_once_mended` |
| 84 | no list is written when no rule is open | `test_skills_without_an_open_rule_are_accepted_as_an_empty_list` |
| 85 | a file that waits for one rule is told of by another | `test_a_file_that_waits_for_one_rule_is_not_told_of_by_another` |
| 86 | the stamp without the accounts that can't be read | `test_a_lock_that_is_mended_in_its_old_time_is_read` |
| 87 | the margin is taken before the quote | `test_l18_leaves_a_rule_with_its_check_alone` |

## Not seen here

- A file that another program holds open, on Windows: the tests stand in for it.
- A quote that a Stop cut in the middle of a word, before that word became a term: if its note changes too, the same finding is told once more.
- The real vault (check 6 of the eval): the coordinator's, with the findings read one by one.
