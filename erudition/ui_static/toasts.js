/* Short messages at the foot, some with one thing to do about them. Each is
   drawn once and stays the same element until it goes, so neither a click
   nor the focus on it is lost. */

import {S, $, UNDO_MS} from "./state.js";
import {h, btn} from "./dom.js";

const shown = [], drawn = new Map();
let waiting = () => [], count = 0;
export const alsoShow = list => { waiting = list; };

/* The key its button gets the focus by. */
export function notify(text, label, run) {
  const toast = {text, label, key: `toast ${++count}`};
  const remove = () => { if (shown.includes(toast)) shown.splice(shown.indexOf(toast), 1); };
  toast.run = run && (() => { remove(); toasts(); run(); });
  shown.push(toast);
  setTimeout(() => { remove(); toasts(); }, UNDO_MS);
  toasts();
  return toast.key;
}
export function toasts() {
  if (S.out) return;
  const now = waiting().concat(shown), hadFocus = $("toasts").contains(document.activeElement);
  for (const [key, el] of drawn) {
    if (now.some(toast => toast.key === key)) continue;
    el.remove();
    drawn.delete(key);
  }
  for (const {text, label, run, key} of now) {
    if (drawn.has(key)) continue;
    drawn.set(key, h("div", {class: "toast"}, text, label ? btn(label, run, key, "text") : null));
    $("toasts").append(drawn.get(key));
  }
  if (hadFocus && document.activeElement === document.body) document.querySelector("[data-k=title]")?.focus({preventScroll: true});
}
