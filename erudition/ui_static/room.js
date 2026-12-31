/* Which form a view is drawn in, for the views that have a wide one: the
   thread's and Memories'. Not a stylesheet's to decide, since the order of a
   view's parts changes with it.

   isWide() -> whether the view has `WIDE` px of room or more: the width of
     `#main` less the page's two sides. A view asks each time it is drawn, and
     is drawn anew at once when the room crosses that, over a half-typed text
     too, which is an open edit. A view that didn't ask since it was entered
     isn't drawn by this.

   The view's own element says "spread" in its class then: style.css lets a view
   whose element does grow with the window up to 1640 px. */

import {S, $, draw} from "./state.js";

const WIDE = 1100, SIDES = 2 * 36;
let told = null;

/* A scrollbar that takes room counts as room: a form higher than the window
   would else take away what it was chosen for, and be chosen again without it. */
const hasRoom = () => $("main").offsetWidth + innerWidth - document.documentElement.clientWidth - SIDES >= WIDE;

export function isWide() {
  told = {entry: S.entry?.id, wide: hasRoom()};
  return told.wide;
}
new ResizeObserver(() => {
  if (!told || told.wide === hasRoom()) return;
  const isShown = told.entry === S.entry?.id;
  told = null;
  if (isShown) draw();
}).observe($("main"));
