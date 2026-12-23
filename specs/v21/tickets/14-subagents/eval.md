# 14 subagents: eval

## Checks

1. **Claude-runs.** Built sessions: one finished subagent, one running, one started by another, one without a meta file, one whose meta names an unknown call, one that compacted; the whole answer by hand.
2. **Claude-runs.** Inputs over six sessions: read by the session, by a subagent alone, by both, by neither; the first number is what v20 gives for the same sessions.
3. **Claude-runs.** `acme`: paths it can't see are "a file" or left out as the tree does; another account's folder, reached by a link, is never opened; the canary sweep covers both answers.
4. **Claude-runs.** Time: Inputs over this repo's sessions of 30 days, first answer under 90 s, asked again under 200 ms (03's target holds); a thread with 40 subagents answers in under 2 s first.
5. **Claude-runs, on this repo's real sessions (numbers only):** the baseline table of `v20/evidence/smoke.md` with the new column beside it, in the evidence for 2027-01-06.
6. **Claude-runs.** The digest drafts from a folder with subagents what it drafted before.
7. **Claude-runs.** Page checks: the row, its opening, "still running", the project's words.

## Done when

1 to 7 pass, 1 to 3 shown failing first.
