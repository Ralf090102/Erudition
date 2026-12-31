/* Which form a view is drawn in, for the views that have a wide one, and the
   column of that form that stays in sight.

   isWide() -> whether the view has `WIDE` px of room or more: the width of
     `#main` less the page's two sides. A view asks each time it is drawn, and
     is drawn anew at once when the room crosses that, over a half-typed text
     too, which is an open edit. A view that didn't ask since it was entered
     isn't drawn by this. Not a stylesheet's to decide, since the order of a
     view's parts changes with it.

   The view's own element says "spread" in its class then: style.css lets a view
   whose element does grow with the window up to 1640 px.

   An element of the class "beside" is the wide form's second column, and what
   comes after it in the page is the first one, which it stands next to. While
   that is the longer one, "stays" is in its class: it is then no higher than
   the window, stays in sight and scrolls by itself. One that says
   data-stays="always" does so beside a short column too, wherever it stands in
   the page: Memories' reader comes after its list, as Tab does, and the list is
   what the next one is chosen from. app.js keeps where the column was
   scrolled to: besideNow() says it, putBeside(was) and besideTo(top) bring it
   back. */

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
  if (isShown) moved();
}).observe($("main"));
/* The field that somebody types in may be elsewhere in the other form. */
function moved() {
  const typed = document.activeElement?.matches("input, textarea") && isInSight(document.activeElement);
  draw();
  if (typed && $("app").contains(document.activeElement)) document.activeElement.scrollIntoView({block: "nearest"});
}
/* Whether anything of it shows, in the window and in the column that scrolls
   by itself. app.js asks before it brings the focus back into sight. */
export function isInSight(el) {
  const {top, bottom} = el.getBoundingClientRect(), column = el.closest(".beside.stays")?.getBoundingClientRect();
  return bottom > Math.max(0, column?.top ?? 0) && top < Math.min(innerHeight, column?.bottom ?? innerHeight);
}

/* --- the column beside --- */

const beside = () => $("app").querySelector(".spread .beside");
export function besideNow() {
  const el = beside();
  return el && {top: el.scrollTop, stays: el.classList.contains("stays")};
}
export function besideTo(top) {
  const el = beside();
  if (el) el.scrollTop = top;
}
/* `was` is how the column stood before this drawing, null in a new view. */
export function putBeside(was) {
  const el = beside();
  sizes.disconnect();
  if (!el) return;
  el.classList.toggle("stays", was ? was.stays : isShorter(el));
  if (was) el.scrollTop = was.top;
  for (const part of [...el.children, el.nextElementSibling]) if (part) sizes.observe(part);
  weigh();
}
const sizes = new ResizeObserver(() => weigh());
addEventListener("scroll", () => weigh(), {passive: true});

const isShorter = el => el.dataset.stays === "always" || (el.nextElementSibling?.offsetHeight ?? 0) >= el.scrollHeight;
/* Whether the column stays follows its height and the other one's, without
   moving what a person looks at. One that begins to stay shows what the window
   showed of it. One that can't stay any more scrolls by itself until both
   stand at their beginning, where that changes nothing in sight. */
function weigh() {
  const el = beside(), stays = el?.classList.contains("stays");
  if (!el || stays === isShorter(el)) return;
  const {top, marginTop} = getComputedStyle(el);
  const gone = el.nextElementSibling ? parseFloat(top) - parseFloat(marginTop) - el.nextElementSibling.getBoundingClientRect().top : 0;
  if (stays && (gone > 0 || el.scrollTop > 0)) return;
  el.classList.toggle("stays");
  if (!stays && gone > 0) el.scrollTop = gone;
}

/* What stands over the page's upper edge while its server is lost. */
new ResizeObserver(() => document.documentElement.style.setProperty("--gone", `${$("gone").offsetHeight}px`)).observe($("gone"));
