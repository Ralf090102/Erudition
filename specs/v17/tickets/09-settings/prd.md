# 09 settings

A Settings view (D12, T1, T11). Reference: `specs/v17/design/ridge-night-settings.*`, `ridge-day-settings.*`: tabs across the full width, no rulers (D3). Only the Appearance tab was drawn; the others follow its row pattern (a name, one line of explanation, the control on the right).

## Behaviour

1. **Header band:** "Settings", then Vault, Account, Version, and "Kept for: this account, on this machine". A tab bar under it; the tab is in the address, so a tab can be linked and Back works.
2. **Appearance:** Day, Night or System; the accent as six swatches and a hex field (invalid hex is refused in place, the old value kept); Theme as a list of `ridge` and the vault's theme files the account may use, an invalid file listed as unusable with its reason; Motion as System, On or Reduced (three options; the frame shows two); a preview of one card on the night ground and one on the day ground that follows every change before it is saved.
3. **Home:** which idle threads show (`idle_hours`), threads from linked machines, how many lines Today shows, and "Open the page beside every new thread" (`open_in_threads`, today's setting).
4. **Context window:** the share at which a thread counts as near its limit; how the breakdown opens.
5. **Account and access** (read only): the account, the folders it may read and those it may write, as the account's own view gives them; for a work account one line on where access is changed. No names of folders it may not see.
6. **Machines** (read only): each machine, its state, when it was last seen, its thread count.
7. **About:** the running version, and a newer one only if 01 §9 found a module that already knows it, Health's count with a link, the licence line for the bundled fonts, and "Sign out of this page", which ends this page's login through the existing `/api/bye` and shows the signed-out view.
8. **Saving:** each control saves on change through `/api/settings` and shows "Saved" by the row; a failed save puts the control back and says why. The look changes at once in this tab, and in another open tab of the account at its next poll (within 10 s).
9. The appearance switch in the rail and Settings change the same setting.
10. **States:** settings couldn't be loaded (the tab says why and offers Retry; no control shows a guessed value); the stored theme's file was deleted (the list shows `ridge` in use and one line saying which file is gone); a narrow window (tabs scroll sideways inside their bar; the page does not).

## Files

**May touch:** `erudition/ui_static/settings.js`, `settings.css`, `scripts/ui_checks/settings.py` (its worlds are built there).
**Must not touch:** every `.py` under `erudition/` (05 added the keys), `tests/`, `style.css`, `app.js`, `state.js`, `look.js`, other views' files.
