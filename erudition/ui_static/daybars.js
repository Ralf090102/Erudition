/* The last days as bars (DESIGN.md, "Day bars"): one for each day, as high as
   its number's share of the fullest one's, today at the right.

   dayBars(days, today, key) -> one picture with a text, in one stop of Tab.
     `days` are numbers, the last of them that of `today` ("2026-03-10").
     A tip says a day and its number: under the pointer, and at the focus,
     where Left and Right go from day to day, Home and End to the first and
     the last, and Escape takes the tip away.
   inDays(days) -> "62 entries in 28 days". */

import {say} from "./state.js";
import {h} from "./dom.js";
import {asDay, dayName, dayOf} from "./format.js";

const DATE = new Intl.DateTimeFormat("en-GB", {day: "numeric", month: "long"});
const MOVES = {ArrowLeft: at => at - 1, ArrowRight: at => at + 1, Home: () => 0, End: (at, last) => last};
/* The bar that the focus is on, which a new drawing of the bars shows again. */
let chosen = {key: null, at: 0, isTold: false};

const entries = n => n === 1 ? "1 entry" : `${n || "No"} entries`;
const sum = days => days.reduce((all, n) => all + n, 0);
export const inDays = days => `${entries(sum(days))} in ${days.length} days`;

export function dayBars(days, today, key) {
  const last = days.length - 1, most = Math.max(...days), dayAt = at => {
    const day = asDay(today);
    day.setDate(day.getDate() - (last - at));
    return dayOf(day);
  };
  const slots = days.map(n => {
    const bar = h("b");
    if (n) bar.style.height = `${100 * n / most}%`;
    return h("i", {class: n ? null : "none"}, bar);
  });
  const tip = h("div", {class: "tip", hidden: true});
  const show = at => {
    slots.forEach((slot, i) => slot.classList.toggle("on", i === at));
    tip.hidden = at === null;
    if (at === null) return;
    tip.replaceChildren(h("p", {class: "head"}, dayName(dayAt(at), today)), h("p", {}, entries(days[at])));
    tip.style.left = `${100 * (at + 0.5) / days.length}%`;
    tip.classList.toggle("left", at > last / 2);
  };
  const choose = at => {
    chosen = {key, at, isTold: true};
    show(at);
  };
  const atFocus = () => chosen.key === key && chosen.isTold && document.activeElement?.dataset.k === key ? chosen.at : null;
  const onkeydown = event => {
    if (event.key === "Escape" && !tip.hidden) {
      chosen.isTold = false;
      show(null);
      return event.preventDefault();
    }
    const move = event.altKey || event.ctrlKey || event.metaKey ? null : MOVES[event.key];
    if (!move) return;
    event.preventDefault();
    choose(Math.min(last, Math.max(0, move(chosen.key === key ? chosen.at : last, last))));
    say(`${dayName(dayAt(chosen.at), today)}: ${entries(days[chosen.at])}`);
  };
  const under = ({clientX}) => {
    const {left, width} = el.getBoundingClientRect();
    return Math.min(last, Math.max(0, Math.floor((clientX - left) / width * days.length)));
  };
  const el = h("div", {class: "day-bars", role: "img", tabindex: 0, "data-k": key, onkeydown,
    "aria-label": `${inDays(days)}, ${sum(days) > 1 ? "most " : ""}on ${DATE.format(asDay(dayAt(days.lastIndexOf(most))))}${sum(days) > 1 ? `: ${most}` : ""}`,
    onfocus: () => choose(chosen.key === key ? chosen.at : last), onblur: () => show(null),
    onpointermove: event => show(under(event)), onpointerdown: event => choose(under(event)), onpointerleave: () => show(atFocus())}, slots, tip);
  show(atFocus());
  return el;
}
