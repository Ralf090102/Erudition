/* Short messages at the foot, some with one thing to do about them. */

import {S, $, UNDO_MS, draw} from "./state.js";
import {h, btn} from "./dom.js";

const shown = [];
let waiting = () => [];
export const alsoShow = list => { waiting = list; };

export function notify(text, label, run) {
  const toast = {text, label, run};
  const remove = () => { if (shown.includes(toast)) shown.splice(shown.indexOf(toast), 1); };
  toast.run = run && (() => { remove(); toasts(); run(); });
  shown.push(toast);
  setTimeout(() => { remove(); toasts(); }, UNDO_MS);
  toasts();
}
export function toasts() {
  if (S.out) return;
  const at = document.activeElement?.closest("#toasts") && document.activeElement.dataset.k;
  $("toasts").replaceChildren(...waiting().concat(shown).map(({text, label, run, key}) => h("div", {class: "toast"}, text,
    label ? btn(label, run, key ?? `toast ${text}`, "text") : null)));
  if (at) [...document.querySelectorAll("#toasts [data-k]")].find(el => el.dataset.k === at)?.focus();
}
/* An "Undo" of the toast `text` gets the focus at the next draw. */
export const focusUndo = text => { S.focus = `toast ${text}`; draw(); };
