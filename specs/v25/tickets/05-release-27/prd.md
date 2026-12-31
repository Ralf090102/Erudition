# 05 release-27

A real install proves the window, 0.27.0 goes out, and the first install after it is watched.

## Behaviour

1. **The proof before the release.** Two versions are built from the release's branch (as `pytest -m wheels` does) and lie in a home of their own in the scratch folder. The first is installed with its real page server and a page open in a real browser. Install is pressed there, and the real `erudition upgrade` runs. Beside it a script that knows nothing of Erudition's code writes down when each step came, and another what the window showed when. The two are compared:

   | Step | Its mark outside Erudition's record |
   |---|---|
   | `published` | none: against the record alone |
   | `fetched` | the wheel lies whole in its folder |
   | `installed` | the new folder has the list of its installed files. The step comes after it, since the files are compared first |
   | `checked` | the folder gets its version's name. The step comes just before it |
   | `in use` | `current` names the version, and the launcher runs it |
   | `page` | the page's address answers with the new version |
   | `tidied` | the command's process has ended |
2. **The same with "Go back", with a version that fails its check, and on Windows** in CI's job `upgrade`, without the browser there.
3. **The release** with all that `plan.md` lists under "What each release needs". `CLAUDE.md`'s "Releasing" then says that a finished part of a version is a release of its own, once its own checks are green, and which those are.
4. **The install of 0.27.0 is the user's.** It still looks as in 0.26.x, and they are told so beforehand.
5. **The first install with the window** is that of 0.27.1 (06). It is watched on both machines.
6. **The backlog** loses the entry "An install shows how far it is" and the two that 04 cures.

## Non-goals

A release made only to show the window.

## Files

**May touch:** `erudition/__init__.py` (`__version__`), `scripts/` (the script of the proof, when it is worth keeping), `tests/test_versions.py`, `README.md`, `CLAUDE.md`, `specs/`.
**Must not touch:** anything else in `erudition/`. A fault that the proof finds goes back to its ticket.

## Depends on

01 to 04.
