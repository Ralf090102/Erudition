# 07 smoke-run

0.19.0 as installed, on the real setup.

## Behaviour

1. **Personal account (Claude-runs, in a personal-account thread), in this order:**
   - declare `capture` as a note type in the vault's note interface, in both its files, so D10's lint judges a capture by its own type;
   - pin `erudition_version = "0.19.0"` in `System/machines.toml`, commit and push it at once (an uncommitted pin blocks the vault's next pull), then pull the vault on every other machine before running `doctor` there;
   - `erudition upgrade`; if uv still finds the old version, `uv cache clean erudition-mcp` and again; `erudition doctor` green;
   - a capture from the page as personal; Erudition's roadmap on its project page (unless 03 moved); a real thread's commands with the full lines.
2. **Mac, as the work account (Claude-runs):** `erudition ui --link`; a capture into the work inbox; an objective added on a work project page; a real work thread's commands show program and subcommand only; a peek from Story and from a project's links. Then the vault's `erudition lint` shows nothing new and the captures are committed as ordinary edits, by Erudition's sync or obsidian-git, whichever ran first (D10).
3. **User-checks:** an Obsidian window with the capture's folder open shows the new note without a conflict; Windows: the upgrade log ends `DONE:` and the page opens there.
4. Evidence in `specs/v19/evidence/smoke.md`; fixes go through a 0.19.x PR with their own tests.

## Files

**May touch:** `specs/v19/evidence/smoke.md`.

## Depends on

06 merged and released.
