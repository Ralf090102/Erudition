# 10 hints

The look at the hints on real prompts that has been due since 2026-12-30: words that call for a file too often or never are changed, and projects that declare nothing get their inputs. Texts of the vault alone, no release.

## Behaviour

1. **What is counted,** from the part "Inputs" of each project's page, for the last 30 days, in the account that builds v25: for each declared input the sessions, those that called for it (matched), those that read it (a read by a subagent alone counts), and the files read often without being declared.
2. **Three verdicts** for a `when` input, in a project with at least 10 sessions:

   | Found | Verdict |
   |---|---|
   | matched in more than half of the sessions, read in fewer than a fifth of those | fires too often: narrower words, or it goes |
   | matched in none | never: the words that the project's prompts use, or it goes when the file is no use any more |
   | anything else | stays |

   An `always` input that fewer than a fifth of the sessions read becomes a `when` input or goes.
3. **New words are tried before they are written:** against the prompts of the same 30 days, of which only numbers are kept. A changed input must call in at least one and in at most half of the sessions.
4. **Notes without inputs:** each project note that this account may write, that has at least 10 sessions, and where some file was read in at least 30 % of them. At most five inputs for a note, each with its reason, in the form that `System/Note-Interface.md` gives.
5. **What is written:** the changed `### Inputs`, one edit for each note through the vault's own tools, one Log line for the whole, and the objective ticked. Notes of the other account are named to the user as a list, unchanged.
6. **Evidence:** `specs/v25/evidence/hints.md` has numbers only ("project A"), no name, no prompt and no path.

## Non-goals

Declared inputs in area notes (the backlog has it, after this); whether hints changed what sessions read, which is counted on 2027-01-06 against the baseline of v20; any change of Erudition's code. A fault of the counting goes to the backlog.

## Edge cases

A session whose worktree is gone (the backlog's doubt: count once by hand for one project); a project with sessions in one account and its note in the other's reach; an input that names a file which isn't there any more; a note that changes while it is edited.

**What 2027-01-06 needs:** an input that is changed here makes its numbers before and after incomparable. The evidence names which were changed and on what day, and at least half of the inputs of v20's baseline stay as they are.

## Files

**May touch:** `### Inputs` of project notes that this account may write, `specs/`.
**Must not touch:** everything else in the vault, `erudition/`, `tests/`.

## Depends on

Nothing. It may be done at any time after the sign-off, and is best done before 2027-01-06.
