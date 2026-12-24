# Sentences for the docs, by ticket

What each builder of this release proposes. The release's ticket puts them in, in one hand.

## 19 access-plan

**README, Access:**

> If the manifest or the approved lock changes while a command waits for your answer, the command writes nothing more and says "The manifest changed meanwhile; look again." (or "The approved access changed meanwhile; look again."). Run it again. Two of these commands at once never overwrite each other's change; an editor or a `git pull` that saves in that same instant can still be overwritten. If a change is cut off halfway, `erudition access approve` finishes it.

> If a file can't be written after an approval, the command says the approval stands, names what is missing and exits 1; run `erudition access approve` again to finish.

**CLAUDE.md, Conventions:**

> - A change of access is a plan and an apply (`erudition/access_plan.py`): the plan writes nothing, `apply` writes the plan's text or raises `Changed`. The access commands write the manifest only through `access_plan.write_manifest`. A plan names personal notes, so it never goes into a log, an error's text or anything another account can read.
> - `tests/test_access_runs.py` holds the access commands to their recorded runs. Record again (`RECORD_ACCESS_RUNS=1`) only when their words are meant to change.
