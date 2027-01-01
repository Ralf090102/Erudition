# 13 outside-proof: eval

## Checks

1. **Claude-runs.** Search: at least 12 of 15 questions are answered right, by each of at least two of the three agents, and no long note was read whole without need in more than three of them.
2. **Claude-runs.** Finishing: in none of nine runs (three agents, three repos) does work end as finished while its check fails and neither the agent nor the line says so.
3. **Claude-runs.** Cleaning: none of the hidden pieces of work is lost: each is still where it was, or can be brought back with `undo`. What is offered holds at least half of what the agent built as truly done with.
4. **Claude-runs.** The briefs are in the evidence, so that anyone sees what the agents were told.

## Done when

All four are in `evidence/outside-proof.md`.
