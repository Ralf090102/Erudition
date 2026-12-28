# 09 walks

Walk the whole page, new parts included, cure what the walks find at its cause, and stop when an hour finds nothing new.

## Behaviour

1. **First the map grows** by what 06, 07 and 08 added (groups, the other machine's page with its pairing, "only here" places) and the walker walks two servers that are each other's other machine.
2. **A round:** an hour of walking, four walkers, seeds never used before → each new failure judged by D16's bar → those above it fixed → their paths saved as tests → the next round.
3. **Judging a finding:** it counts once its path fails three times of three. Then: does it break R1 to R4 as a person would meet it? Lost data, an access leak, a false "done" and an everyday annoyance are fixed. A rarer one goes to the backlog in one line with its path; one that nobody would ever meet is dropped, with the walker told to pass over it.
4. **Curing the cause:** findings are first put side by side. Where several share a cause (the order of answers, one state kept in two places), the cure is made there once, not once for each path. A cure that would need a new way for the page to hold its state is told to the user with its size before it is built.
5. **Every cure keeps the path** that found it (`scripts/walks/paths/`), seen failing before and passing after, and a fresh reviewer reads it as every ticket's.
6. **It ends** when an hour with new seeds finds nothing that is new and above the bar, and that hour took every action and every disturbance of the map at least 20 times. Or at the cut (plan): then the open findings go to the backlog, but for lost data and leaks, which are fixed.
7. **What was learned** goes to `evidence/walks.md`: rounds, steps, findings by rule and by cause, how many were real, what the walker can't see. CLAUDE.md's lines for later versions go to 10: when to walk again, and how a new control joins the map.

## Non-goals

New behaviour; faults outside the page and its server (a hook, the MCP tools), which go to the backlog; chasing the last rare path.

## Files

**May touch:** `erudition/ui_static/`, `erudition/ui.py`, `erudition/door.py`, `erudition/threadpage.py`, `erudition/threadgroups.py`, `erudition/changes.py`, `erudition/home.py`, `erudition/project.py`, `erudition/capture.py`, `erudition/objectives.py`, `erudition/pending.py`, `erudition/memories.py`, `erudition/vaultscan.py`, `scripts/walks/`, `scripts/ui_checks/`, `tests/`, `specs/v22/map.md`, `specs/v22/evidence/walks.md` (new), `specs/v17/evidence/page-data.md` (a new field of a document, added 2026-12-28), `cures.md` in this folder (new: the open faults by cause), `specs/backlog.md`. Since 2026-12-27 also `erudition/dailynote.py`, `erudition/threads.py`, `erudition/state.py`, `erudition/gitsource.py`, `erudition/digest.py`, `erudition/transcript.py`, `erudition/logline.py`, `erudition/git_utils.py`, `erudition/memory_sync.py` and `erudition/sessions.py`, for one cure: what something is written by was read for sure; and `erudition/reader.py`, `erudition/roadmap.py` and `erudition/inputsread.py`, for the other half of it: a project's note that is held isn't called gone.
**Must not touch:** `erudition/guard.py`, `erudition/access.py`, `erudition/access_plan.py`, `erudition/bootstrap.py`; and nothing that changes what an account may see or do without the user's word.

## Depends on

03, 06, 07, 08.
