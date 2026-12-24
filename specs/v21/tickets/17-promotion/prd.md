# 17 promotion: four working rules in place of a feature

16's count met the bar: four causes that nothing covers came up on three days or more. The user decided on 2026-12-24 that this needs no feature yet: each cause gets a rule in the instructions every session loads, and a second count shows whether rules are enough.

## Behaviour

1. **The four rules,** one for each cause, in the user's instruction templates that `bootstrap` renders for each account:
   - *Handed over work it could do itself:* before giving the user a step, try to do it yourself, including on the linked machine or in a thread of the other account where access allows. Hand over only what needs their login, a secret, a physical action or a decision, and say which.
   - *Gave a step that failed when tried:* run a command or open a link before giving it to the user. If you can't, say that it's untested.
   - *Long run without an estimate:* before a long run, say roughly how long it should take, and give an update if it goes past that.
   - *Solution tied to one case of today:* when proposing a fix, say which cases it covers. If it covers only today's, say so and name the general one.
2. **Who writes them:** the templates lie where only the personal account may write, so one personal-account thread adds the rules and renders the instructions, on the user's word for this one thread (plan, D21 and 2026-12-24). It hands back which files it changed and the rules as they stand, and nothing else of what it read.
3. **A second count around 2027-02-01:** `scripts/corrections.py` and 16's way of judging, over as many days as the first count had. A rule has worked when its cause came up on at most half as many days. For each cause where it hasn't, the user is offered an automatic check, or the feature this ticket was first meant to be.

## Non-goals

A page or command that proposes rules; rules for causes that came up on fewer than three days; changing what existing rules say.

## Files

In the vault: the instruction templates. In this repo: this ticket, the backlog's line for the second count.

## Depends on

16.
