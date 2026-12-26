# 06 machines-page

What the person sees of 01: the machines in the sidebar lead to each other's page, and Settings holds the switch and the pairing.

**Not released before the user has seen it** (plan, "Needed" 4).

## Behaviour

1. **The sidebar's "Machines":** a machine this one is paired with and that has an address is a link, its name, with "Open <name>'s page" for a screen reader; the one whose page is shown is marked as the current one. Any other machine is text, as today, and so are all of them in a tab that belongs to a thread (D20), where a line under the list says: "Open Erudition with `erudition ui` to go to another machine's page." Under 900 px the same in the menu.
2. **A click** says "Opening <name>…" in the machine's row at once and asks `/api/machines/open`. With an answer the tab goes there, to Home, in the same tab; Back returns to the view one came from, as it was. Open edits are treated as for any other way out of the page: typed text that isn't saved holds the click back, with today's words.
3. **When it can't,** the page stays and the row's place says why, with what to do, until the next try:
   - `here`: "Tailscale isn't running on this machine."
   - `off`: "<name>'s page isn't open to other machines. Turn it on in Settings there."
   - `stopped`: "Erudition isn't running on <name>. Start a thread there, or run `erudition ui`."
   - `away`: "<name> can't be reached. It may be asleep or off."
   - `unpaired`: "This machine isn't paired with <name> any more." and a link to Settings.
   - `account`: "This account has no access on <name>."
   - `other`: "<name>'s page couldn't be opened." and, for the personal account, the reason.
4. **On another machine's page** a strip stands above every view, also in the note's print and while the server is gone: the machine's name, large enough to be read first, and "Back to <visitor>", a link to the visitor's own page (its address came with the opening). The browser's Back does the same from the first view. It uses the page's own roles; the accent isn't used for it unless `DIRECTION.md` allows it there. The tab's title begins with the machine's name.
5. **What differs there,** by `elsewhere` in the page's documents:
   - what is "only here" (01 rule 4) isn't offered as a button: Settings' Access tab shows the table without boxes, drawn from what `/api/home` says of the access in force (`/api/access` isn't asked there); "Sync now" stays but for a sync that would push access files; an access change waiting for approval, a held sync of access files and a version ready to install stand in their places with "Do this at <host>.";
   - "this machine", "on this machine" and "in your own terminal" name the host, also in what the server's modules say (`updates.py`, `health.py`, `home.py`);
   - "Open in Obsidian" opens the visitor's own vault, by the folder name the opening brought along and the note's path in the vault, and says "Open in Obsidian on this machine";
   - links to T3 Code stay as they are (they name the machine themselves; tried in both directions);
   - the other machines in the sidebar aren't links there: "Other machines open from <visitor>";
   - the server gone, the login ended, the pairing removed or the switch turned off: "Go back to <visitor> and open <host> again", in place of "Run `erudition ui` again". A tab without a login doesn't know the two names yet: it tells by its own address (not `127.0.0.1`) that it is seen from elsewhere, and says "Open this page from Erudition on your other machine."
6. **Settings' tab "Machines"** keeps today's list of the machines and their states, for every account. Under it, for a login that may change access at the machine one sits at:
   - **"Open this machine's page from your other machines"**, a switch, off at first. Under it in one sentence each: that it goes through Tailscale and to nobody else, that every machine is paired once, and that changing access and installing stay here. Turning it on shows "Turning on…", then the address, or 01 rule 2's sentence. Turning it off asks nothing and ends the open tabs of other machines at their next question.
   - **"Pair another machine"** (while it is on): the code, large, in two groups of four, with the time it has left, and where to type it: "On your other machine: Settings, Machines, Enter a code". Used, run out or five times wrong: it says so and offers a new one.
   - **"Paired machines"**: name, since when, last used, when it ends without use; "Remove" with the page's usual question.
   - **"Enter a code"** for each other machine that has an address and isn't paired from here: its name and a field. Opening the tab asks for a sync, since the address comes with one; a machine without one is named with "Its page isn't open to other machines, or that hasn't reached this machine yet." and "Look again". Right: "Paired. <name> is in the sidebar now." Wrong, late or used up: the sentence for it, and the text stays in the field.
   - For a work login the tab says whether the switch is on and which machines are paired, and who can change it. A machine's address, a code and the day of last use aren't told to it.
7. **Without a second machine** in the vault's list the sidebar and the tab are as they are today, and no switch is drawn.
8. A code is an open edit (`edits`, `TEXT_OF`); nothing is turned on, paired or removed by an address or a link.

## States

Loading; no Tailscale; the switch half on after a crash (says what is so, and offers to turn it on or off); 1 and 5 machines; a long machine name at 400 px; night and day; a click while another is still being answered; the visitor's Back after the host's page was reloaded, and after the host's login has ended.

## Non-goals

Both machines' threads in one view; opening one certain thread or note of the other machine; a notice when a machine comes back.

## Files

**May touch:** `erudition/ui_static/rail.js`, `erudition/ui_static/settings.js`, `erudition/ui_static/machines.js` (new), `erudition/ui_static/machines.css` (new), `erudition/ui_static/settings.css`, `erudition/ui_static/index.html`, `erudition/ui_static/server.js`, `erudition/ui_static/app.js`, `erudition/ui_static/state.js`, `erudition/ui_static/dom.js`, `erudition/ui_static/note.js`, `erudition/ui_static/peek.js`, `erudition/ui_static/access.js`, `erudition/ui_static/health.js`, `erudition/ui_static/waiting.js`, `erudition/ui_static/drafts.js`, `erudition/ui_static/memories.js`, `erudition/ui_static/sync.js`, `erudition/ui_static/look.js`, `erudition/home.py`, `erudition/updates.py` (its sentences only), `scripts/ui_check.py`, `scripts/ui_checks/machines.py` (new), `tests/test_home.py`, `tests/test_ui_static.py`, `tests/test_updates.py`, `scripts/walks/maps/machines.json` (new), and for its own controls, routes, events and claims `scripts/walks/maps/`, `scripts/walks/oracle.py`, `scripts/walks/server.py`, `scripts/walks/around.py`, `scripts/walks/world.py`, `scripts/walks/paths/`, `specs/v22/map.md` (rendered).
**Must not touch:** `erudition/ui.py`, `erudition/door.py`, `erudition/ui_static/home.js`, `erudition/ui_static/project.js`, `erudition/ui_static/ridge.js`, `erudition/ui_static/home.css`, `erudition/ui_static/style.css`, `erudition/threadpage.py`, `erudition/project.py` (all 07's or 01's).

`project.js` says "this machine" in two places; the coordinator changes them at the merge with 07, in 08's first commit.

## Depends on

01 (with its two servers for the checks), 03 (the map).
