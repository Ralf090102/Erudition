# Rules for `ui_static/`

They add to `erudition/CLAUDE.md`. The page draws what the server's modules made and holds no logic of the vault. Read a script's first comment before you change the script.

**After a change here** run `env -u CLAUDE_CONFIG_DIR uv run --with playwright --with axe-playwright-python python scripts/ui_check.py --shots <folder>` and look at the screenshots; CI doesn't. A new control joins `scripts/walks/maps/`.

## Files and look

- One script and one stylesheet per view, over the shared `tokens.css` and `style.css`. What two views share goes in `style.css`, `ridge.js` or `compact.js`.
- `DESIGN.md` holds the binding tokens, `DIRECTION.md` where a change may wander. Stylesheets use colour roles only; a new colour is first a new role in `erudition/themes.py`, which derives it for every theme. Ask the user before a new kind of divider (anything but the ruler, or Settings' tabs), a new face or weight.
- The page fetches nothing from another host: the fonts are in `fonts/`, with their OFL texts.
- In `.project-panel` the page's colour roles have the panel's values: a control there takes `--text` or `--accent` as anywhere else, never a `--panel-*` role.
- A text that is one line until it is opened stands in a part of the class `opens` (`fitLine` in `dom.js`).
- A view with a wide form asks `isWide()` of `room.js` at each drawing and says `spread` in its element's class. Its second column has the class `beside` and comes first in the page; where Tab has to reach the other one before, it says `data-stays="always"`. Only `room.js` lets it scroll and sets its `scrollTop`: else it jumps when news come.
- What stands at the page's foot keeps clear of the install's window by `--foot`, its height.
- A sentence that names a machine goes through `here()`, and joins `IN_SCRIPTS` or `IN_MODULES` in `tests/test_ui_static.py` with its reason. What is done at the host only is text on a page seen from elsewhere (`S.elsewhere`), never a button.
- `installwindow.js` alone says how an install ended, and `away()` in `server.js` what there is to say while no server answers. The form of what is kept under `installing` stays: another version's page reads it after the reload.

## Asking the server

- Once logged in, a tab asks only `/api/hello` and a quiet page's `/api/ping` without its key. All that carries the key goes through `ask()`, which proves the server first. A closing tab sends its farewell instead, which the server takes for `_LEAVING` in `ui.py` only.
- In the browser's storage only the entry `key` may hold the key. `.erudition/ui-logins.json` holds hashes, each good at its own `port`.
- A new route that changes something joins `CHANGING` in `server.js`, else it isn't asked again when its answer is lost; one that only looks joins `LOOKED_AT` in `tests/test_ui_static.py`.
- `read` is for a document that is only looked at, and gives up after `READ_MS`. `call` is for what a person did: it waits, and holds back the reload for another version.
- Word a refusal or a lost answer with `failure` in `dom.js`, which knows "not saved" from "may be saved". Take answers that can overtake each other with `inOrder` in `state.js`.

## Staying current

- `live.js` is the one place where the page asks whether anything changed; no view gets a refresh timer. (`home.js`, `sync.js` and `machines.js` have one while a doctor, a sync or a code is awaited.)
- A view that stays current names its documents in `follows(route)` (`name`, `held`, `load`, `lost`), loads them through `loading(name, read(…))` and passes on the `limit` it is given.
- What a view shows without following it (a roadmap, a tree, a search) is loaded with `read`, and its answer told to `live.beside(name, said, load, isWanted, every)`, which asks again for what the server couldn't give.
- After five minutes untouched a page is quiet: it asks for news every quarter of a minute, and each second (`/api/ping`, which reads no file of the vault) only whether its login stands and by which `rights`. Another account in the page's thread, an ended login or pairing and narrowed rights show within that second, quiet or not (`scripts/ui_checks/quiet.py`): a route or a pace that changes this is wrong.
- What was begun on a page keeps it awake: tell it to `holds` in `state.js` as `runs` (a sync, an install) or `types` (a half-filled field).
- T3 Code lends hidden tabs the focus and calls them visible, so neither means that a person came (`specs/v23/evidence/real-use.md`). What should happen when a tab is shown again goes through `onShown` in `state.js`.
- What the viewer may no longer see goes at once (`dropNow`), also while a person types (`isOutdated`). Every view follows the look (`settings.followed`).

## What a person typed, opened or focused

- Typed text is an open edit (`edits` in `state.js`), so the page doesn't reload over it. Compare it with `unsaved` or `editsWithout` before you drop it. A new field joins `TEXT_OF` in `tests/test_ui_static.py`.
- What a reload or leaving would lose is told to `holds` too; an address written a moment after it was chosen, as `settles`.
- A control's `data-k` names what it acts on, so a redraw finds it again. A focused one keeps the handler it was drawn with: look up what it needs when it is pressed. A panel keeps the subject it was opened for.
- Focus that lost its control goes only to a place in `LEADS`, or where the view says with `S.focus` while it is drawn (`chosenOf` in `memories.js`).
