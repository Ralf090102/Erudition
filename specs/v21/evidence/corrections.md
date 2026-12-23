# v21/16: do corrections repeat?

Counted on 2026-12-23 with `scripts/corrections.py`. Causes in general words, days and counts only: what was typed stays on the machine.

**Answer: the bar is met.** Four causes that nothing covers came up on three days or more, in the work account alone and in both accounts together; the bar asks for three. A second reader agreed on 35 of 40 (87%).

## What was read

| | Work account | Personal account |
|---|---|---|
| Transcripts reach back to | 2026-12-07 (251 sessions) | 2026-12-07 (120 sessions) |
| `cleanupPeriodDays` | 365 | 365 |
| Prompts a person typed since 2026-11-06 | 429, on 16 days | 327 |
| Candidates by the word list, all read | 207 | 156 |
| Corrections | 72, on 15 days | 43, on 10 days |
| Missed by the word list | 3 of 100 random others | 4 of 100 random others |

- **One machine:** each machine keeps its own transcripts, and only one was read. Sessions of the work account on another machine are not in these numbers.
- **The deadline of early January** touches neither account: both keep transcripts for 365 days, so the oldest would expire in December 2027.
- **A correction** is a prompt that says or shows that something the agent did, said, proposed or left out was not as wanted or as settled, and that it could have done otherwise. Answers, go-aheads, new wishes and facts only the person had are none.
- **Prompts typed while the agent worked** (21 of the 429) are recorded apart, and `transcript.py` doesn't see them. The script counts them.
- **Not typed by a person,** though `transcript.py` takes them for prompts: 335 notices T3 Code wrote into a thread (a delegate's report, a pull request's state) and 59 trial prompts of scripts in temp folders. The script leaves them out. A few test briefs that an agent wrote for a thread of its own can't be told apart and are among the 429; none was judged a correction.

## The word list

The ticket's first words missed 16 corrections in 100 random prompts they hadn't picked. The list was widened, and 100 random prompts it still leaves out held 3 (3%, the limit is 5%). Those 3 are not in the table below, and about 4 more may lie among the 122 prompts nobody read; they can add days to a cause, not take any away.

## Causes, work account

A prompt with two corrections counts for both causes, so the rows add up to 73.

### Covered by nothing today

| Cause | Days | Corrections |
|---|---|---|
| handed over work it could do itself | 7 | 11 |
| gave a step that failed when tried | 6 | 7 |
| long run without an estimate or update | 4 | 7 |
| solution tied to one case of today | 3 | 3 |
| missed the point of a question | 1 | 2 |
| asked a question that did not matter | 1 | 1 |
| left an open item out | 1 | 1 |

- **Handed over work:** the rules let the agent push and merge by itself and say nothing of other commands, upgrades or another machine. Often the work belonged to another of the user's accounts, and the answer was to start a thread there; a rule would have to keep to the access rules.
- **A step that failed:** commands, links and one go-ahead that were given without having been tried.
- **The weakest of the four** is the last, with three corrections on exactly three days. Without it the bar is still met, with nothing to spare: the next weakest, the long runs, has four days.

### Covered, and still comes back: rules that don't work

| Cause | Days | Corrections | Covered by |
|---|---|---|---|
| unclear wording or an unexplained term | 8 | 8 | a prose rule in the account's instructions, there from the first day; it names labels, not terms and numbers |
| reopened something already settled | 5 | 11 | for merges, two rules, a skill and a guard, made from 12-08 to 12-10; it came back on 12-11 and 12-22, and the rule was widened on 12-22. For other decisions (12-16, 12-18) only the notes that record them |
| finished work broken or not as asked | 4 | 6 | for this repo's page, a rule since 12-16 to run the page check and look at its screenshots; it came back on each of the three days after. The check uses made-up data |
| skipped a step its instructions name | 2 | 3 | the skill that names the steps; it marks which of them only its text holds |
| sent back a draft design | 2 | 11 | the design skill and the repo's design files; ten of the eleven are one day's drafts |
| asked questions late or one by one | 2 | 2 | the skill for asking, which asks in rounds |

"Covered" was looked up in the account's instructions, this repo's, and the skills listed for the session.

## Agreement of a second reader

40 random candidates of the work account, judged by a second agent that saw only the definitions and the prompts: 35 the same (87%, the limit is 80%). Whether a prompt is a correction at all was judged alike in 37. Of the five that differ, none moves a cause of the four below three days. The personal account's were judged by one reader.

## Both accounts

Counted by the same script in a thread of the personal account, which handed back causes, days and numbers only. A day on which a cause came up in both accounts counts once.

| Cause | Covered today | Work: days, corrections | Personal: days, corrections | Both: days, corrections |
|---|---|---|---|---|
| handed over work it could do itself | no | 7, 11 | 4, 5 | 9, 16 |
| gave a step that failed when tried | no | 6, 7 | 5, 9 | 8, 16 |
| long run without an estimate or update | no | 4, 7 | 1, 1 | 5, 8 |
| solution tied to one case of today | no | 3, 3 | 2, 2 | 4, 5 |
| unclear wording or an unexplained term | a prose rule | 8, 8 | 6, 9 | 10, 17 |
| reopened something already settled | for merges | 5, 11 | 2, 2 | 6, 13 |
| finished work broken or not as asked | for this repo's page | 4, 6 | 1, 1 | 5, 7 |
| skipped a step its instructions name | a skill | 2, 3 | none | 2, 3 |
| sent back a draft design | a skill | 2, 11 | none | 2, 11 |
| asked questions late or one by one | a skill | 2, 2 | none | 2, 2 |
| missed the point of a question | no | 1, 2 | 1, 1 | 2, 3 |
| asked a question that did not matter | no | 1, 1 | none | 1, 1 |
| left an open item out | no | 1, 1 | none | 1, 1 |
| waited for a word it did not need | not looked up | none | 2, 3 | 2, 3 |
| went beyond what was asked | not looked up | none | 2, 3 | 2, 3 |
| misread what the person had said | not looked up | none | 2, 2 | 2, 2 |
| overlooked what the notes already record | not looked up | none | 1, 3 | 1, 3 |
| stated something wrong as fact | not looked up | none | 1, 3 | 1, 3 |
| ran steps in a poor order | not looked up | none | 1, 1 | 1, 1 |

- The rows of an account add up to one or two more than its corrections (72 and 43), since a prompt with two corrections counts for both causes.
- What covers a cause was looked up for every cause of three days or more, in the instructions, the skills, the repo's rules, the lints, the guard and the shared notes on writing and working style.
- No prompt is counted twice because a session was continued under a new id: the 429 typed prompts have 429 different record ids. The personal account's weren't checked for this; copies could raise its counts, never its days.
- No text of a prompt is in this file: `corrections.py leaks` finds 0 runs of eight words shared with the work account's candidates and the 100 others.

**What it says for 17.** The four causes that pass the bar come up in both accounts, so a rule for them is needed once. Three of the seven that recur have a rule already and come back all the same: a rule alone is no proof that a correction is dealt with.
