# 05 small-fixes

Five faults that a person can meet. Each is brought about first, then cured.

## Behaviour

1. **"Paired machines" says the right day.** It tells days in UTC (read in the code, not seen), so before 08:00 in Manila a machine that was used this morning would read as yesterday's.
2. **"This page reloads once your text is saved" goes away** once nothing is left to save. Today it stays for good over a draft that was handled elsewhere (the walk's path `R4-30`).
3. **`doctor` names a fix that works** when the manifest lists no machine: it says to write the section and where that is described, and no longer to run `erudition bootstrap`, which skips that step. The README's Recovery section says that `uv tool upgrade --reinstall` fails after an install of Erudition's own, and what to do instead.
4. **A work account can't make the owner's page forget its logins and paired machines.** The guard refuses a write to `.erudition/ui-address.json` as it does for the page's other files. The user said yes to it on 2026-12-30.
5. **The page opens although that file can't be written,** when only the vault's name is missing in it. Today the first start on 0.26.1 ends there, on Windows for instance while another program holds the file for over five seconds.

And of the last reviewer's notes: `upgrade` no longer says that "nobody can tell" whether a file is damaged once it has read that file and taken the version, and two sentences about whom T3 Code is asked for are put right (`tests/test_threadgroups.py`, `specs/v23/evidence/moved-vault.md`).

## Non-goals

Any other fault of the backlog; a new warning in `doctor`; a change to how often the page or a hook does something.

## Files

**May touch:** `erudition/door.py`, `erudition/ui.py`, `erudition/guard.py`, `erudition/doctor.py`, `erudition/versions.py`, `erudition/ui_static/`, their tests, `scripts/walks/paths/`, `scripts/walks/known.json`, `scripts/ui_checks/`, `README.md`, `specs/`.
**Must not touch:** `erudition/access_plan.py`, `erudition/denyrules.py`, `.github/`.

## Depends on

Nothing; it goes out with 06.
