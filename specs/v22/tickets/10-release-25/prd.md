# 10 release-25

0.25.0, with everything that is done and reviewed.

## Behaviour

1. **README:** groups; "Your other machine" (the switch, the pairing, what works from there and what doesn't, what to run when the switch can't be reached: the one `tailscale` command that closes it); "Who can open it" with the door and what it leaves open (D8's price: a paired machine's `.erudition/ui-paired.json`; a hidden command of a work account that leads the entry elsewhere); the guard's net, and that a broken Erudition stops a work session's shell with how to repair it, and that after going back to 0.24.1 its `bootstrap` needn't be run (it adds a second guard, which the next `bootstrap` of 0.25.0 takes out again); "What is stored where" with the two new files; the wrong sentences 04 found.
   What the tickets' builders wrote for both files is in [sentences.md](sentences.md).
2. **CLAUDE.md:** the door (the port decides, the list of routes, `tailscale.py` alone runs Tailscale), the net round the hooks and its one source, `threadgroups.py`, the map and the walks. `DESIGN.md` and `DIRECTION.md` where 06 and 07 need it.
3. **A bug sweep** over the version's diff (`bug-sweep`), and the review of 01 and 06 (01's check 16) on the merged tree; the attack script. What they find by the bar is fixed first.
4. **The user's yes** to 01 and 06 (plan, "Needed" 4) is recorded in the plan. With it 01's constant is turned. Without it by the day of the release, 0.25.0 goes out with the constant as it is and the switch left out of Settings; the release doesn't wait.
5. **The release** as the README's "Releasing" says, then `erudition pin 0.25.0`.

## Files

**May touch:** `README.md`, `CLAUDE.md`, `DESIGN.md`, `DIRECTION.md`, `WHY.md`, `erudition/__init__.py`, `specs/`, and what a finding of the sweep needs.

## Depends on

09, and 02, 04, 05.
