# The thread's page uses a full window (v25/07)

## `room.js`, which 08 uses too

`erudition/ui_static/room.js` says which form a view is drawn in. It has one function:

```js
import {isWide} from "./room.js";
```

- `isWide()` is true from 1100 px of room on. The room is the width of `#main` less the page's two sides of 36 px. A scrollbar that takes room counts as room: a form higher than the window would else take away what it was chosen for.
- A view calls it each time it is drawn, in `view()`. That is all: when the room crosses 1100 px, the page is drawn anew by itself, also while a text is half typed (it has to be an open edit then). A view that didn't call it since it was entered isn't drawn by that.
- The view's own element, the one that stands in `#app`, says `spread` in its class then. `style.css` lets the view grow up to 1640 px, from its left edge. (The first commit said `wide`, which is the class of a note's tables: their ground came with it.)
- No line in `ui.py`: its `static_files` reads the whole folder when the server starts.
- In page checks, `with_room(page, 1100)` of `scripts/ui_checks/shell.py` makes a window that leaves a view that much.

Check: `ui_check.py --only room_says`. Red without the file (`Failed to fetch dynamically imported module`), and red while the answer was kept over a drawing (drawn again at 1000 px after 1099 px); green now.
