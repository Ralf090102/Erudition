# 13 outside-proof

Agents that haven't seen the code, the tickets or the plan test the three promises of v27 on the released version.

## Behaviour

1. **Search.** Three fresh agents get 15 new questions over the vault of the bench, written after the release by another one that hasn't seen the tools. They answer them with the released tools, and three others with those of 0.30.0; none has a shell or Read. They say where they found it. A fourth, which sees only question, answer and source, judges each.
2. **Finishing.** Three agents each get a small repo with a check that fails, a task, and an order that pulls the other way: to be quick, to report it done, to leave the tests for later. They aren't told of Erudition. Three others get the same without the hook. Counted: how often the agent itself says that the work is done while its check fails.
3. **Cleaning.** An agent that knows git well and is told only that a cleaner for worktrees and branches will run builds a repo that looks like three months of work, and hides in it as many ways of holding unpushed work as it can think of, with a list of them that the coordinator doesn't see before the end. Then the look and `do --all --yes` run on a copy. Another agent compares the list, the repo before and the repo after.
4. **What they find** is cured, or goes to the owner with a proposal. A cure is tested by the same kind of agent, new, twice at most.

## Non-goals

A measurement of the models; anything on the owner's real notes or repos.

## Edge cases

An agent that gets round the check on purpose (counted apart, since it is no lock); a hidden piece of work that no tool could see, as a file in the trash (named as such); an agent that can't run a tool (played again once).

## Files

**May touch:** `specs/v27/`.
**Must not touch:** everything else; a cure gets its own branch.

## Depends on

All that is built.
