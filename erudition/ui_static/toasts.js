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
  const key = `toast ${++count}`;
  shown.push({text, label, key, run: run && (event => { withdraw(key); run(event); })});
  setTimeout(() => withdraw(key), UNDO_MS);
  toasts();
  return key;
}
/* Takes a toast away before its time: what it offers can't be done any more. */
export function withdraw(key) {
  const at = shown.findIndex(toast => toast.key === key);
  if (at >= 0) shown.splice(at, 1);
  toasts();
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
