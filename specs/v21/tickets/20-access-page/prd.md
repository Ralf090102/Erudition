# 20 access-page

Settings' Access tab lets the owner approve, grant and revoke (D16). **Not merged before the user has seen it.**

## Behaviour

1. **Who.** A login of the personal account, on a server that a personal session or terminal started. The server notes the account it was started as (`access.current_account`; `ui.json`'s `account`, 01) and never changes it. For a work login the tab stays as it is today and the routes answer 403, whatever the body says.
   - What this holds against is what `erudition access` holds against: a work agent's plain commands are refused (05's rule 12 for the page's login, 19's for the code). One that hides a command in a script gets through there and here; the README says so, and that a separate OS user is what keeps it out.
2. **Taking over.** When the personal account asks for the page (`erudition ui`, its session start's link) and the running server was started by another account, that server is told to stop and a new one starts at the same address; tabs come back by themselves (01). A work account never replaces a personal account's server of the same version. One of another version is stopped by whoever comes first, as today, and an upgrade starts it again for the account it had (01). Until then the personal tab says: "Access can't be changed here: this page was started by a work session. Run `erudition ui` in your own terminal, and this page takes over."
3. **What it shows:** a table of accounts and zones with what each may do (read, write, log); under it, when the manifest and the lock differ, "Waiting for your approval" with the change in words.
4. **Changing.** A row's boxes are ticked or cleared; "See what changes" asks `POST /api/access/plan` → the plan of 19 as words: "acme can read 14 more notes" with the list, what the content scan found, in the accent colour and first, linked files with a box each (none ticked), and what stops being readable. "Apply" sends `POST /api/access/apply {"plan": <id>, "offers": [...]}`.
   - The server keeps the plan, 10 minutes, for the login that asked; the page never sends a manifest's text. One apply uses it up.
   - Grant or revoke and its approval are one Apply. Waiting changes made elsewhere are in the same plan and listed first, under their own heading, so that none is approved unseen; with some waiting, "See what changes" says so before anything is ticked.
   - Changed meanwhile: "Access changed since you looked. Look again." and nothing is written.
5. After Apply: the outcome's lines, and above them each line of `Outcome.failed` in the bad colour (what the approval stands without, such as an account's deny rules); the sync pushes the access files as "Approve" in "Waiting on you" does today, which now leads to this tab.
6. Revoking has the same steps as granting. A revoked account's tabs are out at their next request, as today.
7. Nothing is ticked, planned or applied by a link or an address; no key does it but Enter on the button.
8. (Added 2026-12-24, from 19 as built.)
   - A row's boxes are one plan: `plan_grants` sets each pair of account and zone to exactly what is ticked. A plan names several rows when several were changed.
   - `Plan.opens`, the repos that open to accounts no grant names, stands with what is gained: in the accent colour, above "Apply", never folded away.
   - `Reach.paths`, `Reach.repos` and the offers hold names as they are on the disk; each goes through `access.shown` before it leaves the server. `lines`, `opens` and the outcome's lines are ready.
   - A list of more than 20 paths or repos shows its count and the first 20, and opens to the rest that the plan holds (200).
   - Working out a plan reads the notes of a zone and asks git for each repo, and applying one writes each account's settings: both can take seconds. The button says so meanwhile, a second press does nothing, and a tab that was closed or reloaded in between shows what is true then. An apply whose answer never came says that it isn't known whether it was done, and shows the table as it is now.
   - What is ticked and not yet applied is an open edit (`edits` in `state.js`).

## States

No second account; no lock yet; a broken manifest (the reason, and no boxes); 30 zones; a plan that gains nothing; a plan that ran out.

## Non-goals

Making, renaming or deleting zones and accounts; deny entries; editing the manifest as text; access on another machine.

## Files

**May touch:** `erudition/ui.py`, `erudition/accesspage.py` (new), `erudition/home.py`, `erudition/ui_static/settings.js`, `access.js` (new), `settings.css`, `waiting.js`, `tests/test_accesspage.py` (new), `test_ui_accounts.py`, `test_ui_routes.py`, `test_home.py`, `scripts/ui_checks/settings.py`.
**Must not touch:** `access_plan.py`, `access.py`, `access_cli.py`, `guard.py`, `lint.py`.

## Depends on

19.
