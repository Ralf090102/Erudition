# 09 smoke-run

The real vault, the installed command, the release, both machines. The work account can't see the whole vault, so the user, or a session on the personal account, runs steps 2–4 and 6–7.

## Behaviour

1. Build the wheel from `v13/build` and install it into a separate folder. The tool the sessions use stays on 0.12.0, so **no live session's Stop tests this version** before step 6. Run the new command against `ui_world`, and run it in this work account's shell to see it refuse.
2. Back up every `~/.claude/projects/*/memory` folder of the personal account to a dated folder outside the vault. Check whether the Stop hook is in that account's user-level settings and whether `ERUDITION_VAULT_PATH` is set there: that says whether memories in other repos may already be lost. Report it.
3. Test the memory fix on a copy: copy the memory folders to a temp folder, then pipe hook input naming those copies into the new binary by its full path, once as a session in the vault and once as one in another repo.
4. Run the new `erudition ui` on the real vault from a personal terminal. Compare it with `erudition pending`, `erudition access show` and `erudition doctor`. Handle one real draft, open one note in Obsidian, close the tab.
5. Merge the build PR, then the release PR `release/0.13.0` (only `__version__`).
6. Pin 0.13.0, upgrade both machines, run doctor on each, sync. After the first real Stop in the vault and the first in another repo, compare with the backup. See each machine's health on the other.
7. Use it the next morning. The user says keep, change or drop.

## Non-goals

Fixing what is found inside this ticket: a bug goes back to its ticket, an idea to the backlog.

## Data, state, persistence

The backup in step 2 is kept until the user deletes it.

## UI states; edge cases

As they occur on the real vault.

## Files

**May touch:** `specs/board.md`, `specs/v13/plan.md` (Amendments), `erudition/__init__.py` (release PR only).

**Must not touch:** anything else.

## Depends on

02, 08.
