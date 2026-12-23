# v21/16: do corrections repeat?

Counted on 2026-12-23 with `scripts/corrections.py`. Causes in general words, days and counts only: what was typed stays on the machine.

**Answer, from the work account alone: the bar is met.** Four causes that nothing covers came up on three days or more; the bar asks for three. It is provisional until the second reader has agreed on 80% (below).

## What was read

| | Work account | Personal account |
|---|---|---|
| Transcripts reach back to | 2026-12-07 (251 sessions) | _to fill in_ |
| `cleanupPeriodDays` | 365 | _to fill in_ |
| Prompts a person typed since 2026-11-06 | 429, on 16 days | _to fill in_ |
| Candidates by the word list, all read | 207 | _to fill in_ |
| Corrections | 72, on 15 days | _to fill in_ |
| Missed by the word list | 3 of 100 random others | _to fill in_ |

- **One machine:** each machine keeps its own transcripts, and only one was read. Sessions of the work account on another machine are not in these numbers.
- **The deadline of early January** doesn't touch the work account: its oldest transcript would expire in December 2027.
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

**Open.** 40 random candidates with the definitions of the causes are ready for a second agent. Under 80% the same, the definitions are made better and the reading starts again, and the answer above with it.

## Causes, personal account

_To fill in from the thread of that account: the table `count` prints, and for each cause whether a rule, skill, lint or guard covers it. Without it before 2027-01-04 the bar stays judged on the work account alone._
