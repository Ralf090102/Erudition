# 09 settings

A Settings view (D12, T1, T11). Reference: `specs/v17/design/ridge-night-settings.*`, `ridge-day-settings.*`: tabs across the full width, no rulers (D3). Only the Appearance tab was drawn; the others follow its row pattern (a name, one line of explanation, the control on the right).

## Behaviour

1. **Header band:** "Settings", then Vault, Account, Version, and "Kept in: this account". A tab bar under it; the tab is in the address, so a tab can be linked and Back works.
2. **Appearance:** Day, Night or System; the accent as six swatches and a hex field (invalid hex is refused in place, the old value kept); Theme as a list of `ridge` and the vault's theme files the account may use, an invalid file listed as unusable with its reason; Motion as On, Reduced or System; a preview of one card on the night ground and one on the day ground that follows every change before it is saved.
3. **Home:** which idle threads show (`idle_hours`), threads from linked machines, how many lines Today shows, and "Open the page beside every new thread" (`open_in_threads`, today's setting).
4. **Context window:** the share at which a thread counts as near its limit; how the breakdown opens.
5. **Account and access** (read only): the account, the folders it may read and those it may write, as the account's own view gives them; for a work account one line on where access is changed. No names of folders it may not see.
6. **Machines** (read only): each machine, its state, when it was last seen, its thread count.
7. **About:** the running version and a newer one if known, Health's count with a link, the licence line for the bundled fonts, and "Sign out of this page".
8. **Saving:** each control saves on change through `/api/settings` and shows "Saved" by the row; a failed save puts the control back and says why. The look changes at once on every open view of that account.
9. The appearance switch in the rail and Settings change the same setting.

## Files

**May touch:** `erudition/ui_static/settings.js` (new), `settings.css`, `app.js` (the route only), `scripts/ui_checks/settings.py`, `tests/page_world.py` (settings fixtures).
**Must not touch:** every `.py` under `erudition/` (05 added the keys), `style.css`, other views' files.
