# 19 access-plan

Approve, grant and revoke become a plan that is shown and an apply that does exactly that plan. The commands say and do what they did.

## Behaviour

1. New module `access_plan.py`, without a prompt or a print:
   - `plan_approve(vault)`, `plan_grant(vault, account, zone, allow)`, `plan_revoke(vault, account, zone, allow)` → `Plan`: the kind; `before`, the digests of the manifest and of the lock as read; the manifest's new text; `lines`, the diff as `diff_lines` gives it, from the lock to what the plan would approve; `gains` and `losses`, by account and action the notes that become or stop being reachable (a count and the first 200 paths) and the repos (rule 15); `hits`, what the content scan found in what is gained; `offers`, the linked files `suggest` finds, each with its kind. It writes nothing.
   - `with_offers(plan, chosen)` → a new plan with those files added.
   - `apply(plan, approve: bool)` → `Outcome`: under the vault's lock, both files are read again; other digests than `before` → `Changed`, nothing written. Then the manifest, the lock, the deny rules, the CLAUDE.md files, in today's order; a failure after the lock is reported and not undone, as today.
2. The three commands are built on it: the same words, prompts, order of questions, exit codes and files, `--yes` and a refusal half-way included. `zone_add` and `scope_add` keep their words and results.
3. **Two writers.** Every manifest write, those of `zone_add` and `scope_add` too, goes through one function that takes the vault's lock and compares with what was read; a second one that lost says "The manifest changed meanwhile; look again."
4. **Who may.** `apply` and the plans ask `_require_personal` as the commands do. `guard.py`'s `_ADMIN_CODE` gets `access_plan` and 20's `accesspage`, so the work account's guard refuses Python that names them.
5. Killed between the manifest and the lock: the next `approve` shows the difference and finishes it, as today.
6. (Added 2026-12-24, from the first review.) `plan_grants(vault, wanted)` sets each grant it is given, by account and zone, to exactly the actions given, in one plan: a row of 20's page may add one and take another away.
7. (Added 2026-12-24, from the first review.) A first approval killed between an account's settings and the record of which deny rules are Erudition's left rules there that nobody owned, so a later grant didn't take effect. The record is written first, with what is about to be added.
8. (Added 2026-12-24, from the Windows run and the second review.) What follows an approval:
   - Whatever wasn't done is a line of `Outcome.failed`, and `Outcome.stopped` goes. The command then says that the approval stands, names what is missing and ends with 1. Two recorded runs change by it, `approve-settings-not-json` and `approve-template-gone`.
   - One account whose folder or files can't be read or written stops no other: `denyrules.regenerate` returns the changes and, by account, why it skipped one. `denyrules.refresh`, which the hooks run, still returns the changes and says the rest on stderr.
   - A run that finds the record of one that was cut off keeps every rule in it, also when it only takes rules away.
   - A file that another program holds for a moment is waited for (5 s, on Windows only): the settings, the record, the manifest, the note interface.
9. (Added 2026-12-24.) The live hints, `[automation.projects]` and the projects folder, can only add a deny rule. When they can't be read, `denyrules.live_hints` raises `HintsUnread` (it holds what could be read), and nobody takes that for "no hints":
   - the rules: what the approved table alone denies is added, none is dropped, and the account is named as not updated;
   - `folder_zone` and `deny_rules`: a repo that no zone claims counts as personal;
   - those two only when the missing part may name a repo: a broken note interface changes no rule while the manifest maps no repo;
   - `review.policy`: review is required of a non-personal account; the personal account is judged by the zones and the notes that can be found.
   A missing or empty manifest counts as one that can't be read once another account is approved. Who holds the approved table hands it on: the lock's file, read again, may be gone in the same checkout.
   A `projects_root` that can't be asked about isn't taken for a missing one either: the rules stay and the account is named, on Python 3.14 too, where `is_dir` says no.
   A file that stayed held for the whole wait isn't waited for again right after: a command of twelve pushes took the guard a minute, the time a hook has.
10. (Added 2026-12-24.) The content scan and `access.personal_notes` go through no link and no junction below the folder they start in. A folder among the personal notes that can't be listed or entered is named "not scanned", as those of the zone are, on every Python.
11. (Added 2026-12-24.) `apply` refuses a plan that says it leaves the manifest alone when its text isn't the manifest's.
12. (Added 2026-12-24.) Files a kill left empty: `.erudition/.gitignore` counts as missing. An empty lock file older than 2 s counts as abandoned on Windows only, when nobody has it open and it is still empty after that. Elsewhere an open file can be deleted, so a writer that is merely stopped could lose its lock: there it waits for the 30 s as before. Its text is worked out before it is created, which leaves two system calls in a row.
13. (Added 2026-12-24, from the third review.) After an approval a CLAUDE.md counts as up to date only when it equals its render: what `bootstrap` answers for "nothing to do" and for "the lock can't be read" is the same. Anything else is a line of `failed`, unless the account's rules named its config folder already. The CLAUDE.md files follow the table that is approved by then; when the lock can't be read, that is the line. The content scan reads a file under two entries of its zone once.
14. (Added 2026-12-24, from the fourth review.)
   - What an approval takes away is denied right before the lock is written, under the vault's lock; what it gives opens after it. A run takes rules away only while the lock on the disk holds the table it was made from, and one that finds another table there starts again. A kill or a second approval between two steps leaves no account more than the lock allows, and the next hook brings the rules in line. An account whose rules can't be written then is tried again after the lock, and named once, when that failed too; an approval that ends in between names it on stderr. The record of an account's rules knows them for each config folder it had, so that they can be taken back there after a change that failed, or was undone.
   - A repo, a checkout or a config folder that a link leads to is denied at both places. A link closes only a repo, and never what holds the projects folder, the home folder, the account's own config folder or a repo the account is granted, nor anything in T3 Code's home; what the place itself says goes before what the link's name says, and a link drops no rule. So a granted repo counts there only by what is at its own place, and a home that `T3CODE_HOME` names only by the granted checkouts in it.
   - An entry of the projects folder that can't be asked about counts as a personal repo and holds no other rule back. T3 Code's `worktrees` that can't be looked through are denied whole. Links in a circle lead nowhere.
   - A repo that no zone claims and that `[automation.projects]` maps to a project whose note can't be found is closed to every other account, and `access approve` names it. For `folder_zone`, `review.policy` and the pages it stays a repo nobody claims. While that project has no folder either, an unchanged session start works nothing out again.
   - A CLAUDE.md is compared after its write as well, and told of as re-rendered when its text isn't what it was. A held template is waited for and never called missing. Each account's CLAUDE.md has a wait of its own, and only a wait that was in vain counts as one.
   - A write removes the `.write-*.erudition.tmp` files that are older than an hour. A manifest that is held right after its write is an error that says the change is in it and waits for the approval.
15. (Added 2026-12-24, from the security review.)
   - What is printed can't be forged by a note, a file name or a manifest: `access.shown` writes every sign that isn't printable as its escape, and the commands and the hooks' lines go through it at the one place where they print. `Reach.paths`, `Reach.repos` and the offers in a `Plan` hold the names as they are, so 20's page asks it too.
   - The change shown holds all that a new zone or account opens (notes, repos, remotes, the config folder), and the plan the repos an account gains or loses. A lock that can't be read is compared as an empty one, with the line that says why.
   - An account's earlier config folder, and that of an account that is gone, follows the table for as long as it exists, and stays denied to the others; one that is another account's now follows that account. Where that can't be done, `failed` names the folder.
   - Nothing is written for an account through a link into another account's config folder; the file is named. A link to anywhere else stays allowed.
   - A repo's rule is dropped only after that repo was asked again under the vault's lock. No run drops a rule because it sees less than the record: one with another home folder leaves the account's rules and names them, and while the projects folder is away all stay. The record says which of the two its rules are of, so those of a projects folder that an approval moved away from do go, also when it was cut off.
   - A link to any account's config folder closes nothing of it. A repo that a link leads to stays open as a whole when it holds a clone of a granted repo, whoever made that.
   - A deny rule means the folder it names, whatever signs the name holds: `[`, `?`, `*`, `\` and a blank at either end of a name are written as ranges (`[[]`). Claude Code 2.1.356 was asked about 48 names; it doesn't take gitignore's backslash everywhere, and its documentation names no escape. A range also closes a neighbour that differs in that one sign (`a?b` and `a@b`). Rules in the old spelling are replaced.
   - `dailynote`'s temp file has a random name, is made anew and never through a link, and the file keeps its mode. Settings that another program saved since they were read are read again, five times at most, and then named.
   - The content scan takes no longer for one long word than for many short ones.
   - The commands take the vault from an `erudition.toml` in the working folder only while the machine names no other; else they ask for `--vault`.
16. (Added 2026-12-24, from the second Windows run.)
   - A checkout whose origin no zone claims is closed as its repo is, by the repo's name or by that of a link to it, also when git names the repo by another path.
   - A mapped project whose note's file is missing is part of the fingerprint, as one without a folder is, so an unchanged session start works nothing out; a note that comes back is noticed at the next one. Each project's note is looked for once a run.
   - A config folder that is only spelled in another way keeps its rules' record.
   - A manifest or a note interface that isn't UTF-8 is named in a sentence. Settings with a byte order mark are read, and keep it. A lock that can't be replaced says that nothing was approved.
17. (Added 2026-12-24, from the second security look and its re-check.)
   - A zone or an account that goes is shown with all it held, as a new one is with all it opens.
   - Right before the question, `access approve` has a line for each repo that opens to accounts no grant names: since no zone claims it any more, or since it isn't in the projects folder any more (`Plan.opens`). Those left in a former projects folder are among `gains`, by their path.
   - A repo counts as the folder right in the projects folder that holds it, before with the old folder and after with the new one, as the deny rules judge it. So a folder that widens closes what it held (`losses`), and one that narrows opens what lies in it. For a machine with a new name the old folder is the one its accounts' records know.
   - No rule is dropped while the projects folder that the manifest names isn't there, or while this machine's name has none and its rules were made under another name, which the record knows: the account is named instead. A machine that gives up its projects folder under the same name is done with the approval.
18. (Added 2026-12-24, from the third Windows run and the merge with the other tickets.)
   - What T3 Code and Claude Code keep is denied where links lead as well: T3 Code's home, a folder in it, a repo's checkouts, one checkout, and the folders of conversations in another account's config folder. Rule 14's exceptions hold for these links too, and conversations that two accounts share by a link stay open to the one in whose folder they lie. A checkout of a repo that the account may only read is closed to edits there and stays open to be read.
   - The guard waits a second for a held manifest or note interface: it has three for a whole command. After that it judges by rule 9.
   - A file that nobody could read can be read by its owner once it is written anew.
   - The hooks' line names the file that isn't UTF-8, as the commands do.

## Non-goals

The page (20); new access rules; zones.

## Files

**May touch:** `erudition/access_plan.py` (new), `erudition/access_cli.py`, `erudition/access.py` (only what moves, and rule 10), `erudition/guard.py` (`_ADMIN_CODE`), `erudition/denyrules.py` (rules 7–9), `erudition/dailynote.py` (`.erudition/.gitignore`), `erudition/suggest.py`, `erudition/logline.py` (rule 12: `file_lock`, `_abandoned`, `_take_over`), `erudition/review.py` (rule 9: `policy`), `erudition/bootstrap.py` and `erudition/hook_account.py` (rule 15: the links, the rules' spelling, what is printed), `tests/test_denyrules.py`, `tests/test_review_policy.py`, `tests/test_claude_md_refresh.py` (its two tests of a CLAUDE.md that can't be rendered: rule 8 changes the exit), `tests/test_access_plan.py` (new), `test_access*.py`, `test_suggest.py`, `test_prescan.py`, `test_scope_cli.py`, `test_guard*.py`.
**Must not touch:** `ui.py`, `ui_static/`, `home.py`, `lint.py`.

## Depends on

18, or the last release before it.
