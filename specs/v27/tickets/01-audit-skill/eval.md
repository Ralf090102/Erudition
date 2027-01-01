# 01 audit-skill: eval

## Checks

1. **Claude-runs.** `SKILL.md` is at most 150 lines, its description names when to use it and when not, and it repeats nothing that one of the skills it calls already says. Read by a fresh agent with the rules of `writing-for-agents`.
2. **Claude-runs.** In a small made-up project with six planted faults (one of state, one of data loss, one doubled rule, one slow path, one fallback that hides an error, one that is no fault but looks like one) a fresh agent with the skill finds at least four of the five real ones and doesn't count the sixth.
3. **Claude-runs.** The trial: an agent that hasn't seen the run plays every proof of the report again. At least nine of ten hold; those that don't are moved to "Not confirmed" before the owner sees it.
4. **Claude-runs.** After the trial `git status` in the audited repo is empty, and it has no new branch.
5. **User-checks.** The owner reads the report and says whether the first three findings are ones they would want cured.

## Done when

1 to 4 are written down in `evidence/audit-skill.md`, without the audited project's contents, and the owner has the report's link.
