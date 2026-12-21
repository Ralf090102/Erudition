# 07 smoke-run

0.19.0 as installed, on the real setup.

## Behaviour

1. **Personal account (Claude-runs, in a personal-account thread):** pin `erudition_version = "0.19.0"` in `System/machines.toml`, `erudition upgrade`, `erudition doctor` green. A capture from the page as personal; Erudition's roadmap on its project page; a real thread's commands with the full lines.
2. **Mac, as the work account (Claude-runs):** `erudition ui --link`; a capture into the work inbox; an objective added on a work project page; a real work thread's commands show program and subcommand only; a peek from Story and from a project's links. Then the vault's `erudition lint` shows nothing new and obsidian-git has committed the captures as ordinary edits (D10).
3. **User-checks:** an Obsidian window with the capture's folder open shows the new note without a conflict; Windows: the upgrade log ends `DONE:` and the page opens there.
4. Evidence in `specs/v19/evidence/smoke.md`; fixes go through a 0.19.x PR with their own tests.

## Files

**May touch:** `specs/v19/evidence/smoke.md`.

## Depends on

06 merged and released.
