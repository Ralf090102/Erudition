/* The threads that T3 Code has in one group, on Home and on a project's page
   (v22/07). `grouped` of `/api/active` and `/api/project` says which threads
   a group has among the rows, how many count, and who else is open; here a
   group is one card among the threads' cards, which names its fullest thread
   or, when it waits on the person, the fullest that does, and once it is open
   a wide one with its threads' cards in it. A group of which nothing is known but one
   thread is that thread's card, with the group's name in its first line.

   Whether a group is open is remembered for the account by the server. What
   a person pressed here counts until a document that was asked for after it
   was saved says the same, so a document that was on its way turns nothing
   back. Once `SETTLES` ms went by, such a document counts whatever it says: it
   was pressed in another tab. A save that no answer came to can have been
   done; one that was refused counts in this tab alone. */

import {S, address, draw, drawSoon} from "./state.js";
import {h} from "./dom.js";
import {plural, when} from "./format.js";
import {call} from "./server.js";
import {notify} from "./toasts.js";
import {fullness, letterOf, threadCard} from "./ridge.js";

const nameOf = group => group.name || "Unnamed group";

/* --- folded or open --- */

/* What was pressed, by the group's id: `{open, saved, settles}`, `saved` the
   count of saves that were answered by then, `settles` when it was saved for
   long enough. A view notes with `asOf` which count its document was asked for
   at. A document that is asked for just after a save can be one that the server
   made before it, for the question that said that something changed. */
const presses = new Map(), SETTLES = 2500;
let answered = 0, saving = Promise.resolve();
export const asOf = () => answered;
function isOpen(group, at) {
  const own = presses.get(group.id);
  if (own && own.saved <= at && (own.open === group.is_open || Date.now() >= own.settles)) {
    presses.delete(group.id);
    return group.is_open;
  }
  return (own ?? {open: group.is_open}).open;
}
function turn(id, open) {
  const own = {open, saved: Infinity, settles: Infinity};
  presses.set(id, own);
  saving = saving.then(async () => {
    if (presses.get(id) !== own) return;
    const said = await call("/api/fold-group", {group: id, open});
    own.saved = said.status ? answered : ++answered;
    if (!said.status) {
      own.settles = Date.now() + SETTLES;
      setTimeout(drawSoon, SETTLES);
    }
    if (said.error) notify(said.status ? `The group is ${open ? "open" : "folded"} in this tab only: ${said.error}.`
      : `No answer came, so it isn't known whether the group stays ${open ? "open" : "folded"}.`);
  });
  draw();
}
/* Who else is open is shown while the view stays, and once more when Back
   leads to where it was shown: `unfolded` holds that by history entry. */
const othersKey = id => `others ${id}`, unfolded = new Map();
const shownOthers = () => [...S.open].filter(key => key.startsWith(othersKey("")));
export function foldOthers() {
  shownOthers().forEach(key => S.open.delete(key));
  unfolded.get(S.entry?.id)?.forEach(key => S.open.add(key));
}
function turnOthers(key) {
  S.open.has(key) ? S.open.delete(key) : S.open.add(key);
  unfolded.set(S.entry.id, shownOthers());
  draw();
}

/* The controls that hold their group open because the focus is on one of them:
   a thread keeps the focus when a group forms round it or is folded elsewhere.
   The group folds once the focus has left. */
const holding = new Set();
const focused = () => document.activeElement?.dataset?.k ?? null;
document.addEventListener("focusout", () => setTimeout(() => { if (holding.size && !holding.has(focused())) drawSoon(); }));

/* --- the cards --- */

const STATES = {waiting: ["accent", "Waiting on you"], working: ["ok", "Working"]};
const idle = since => since ? `Idle since ${when(since)}` : "Idle";
const cardKey = row => `card ${row.thread}`;

/* The name of the group that `thread` stands for alone, or null. */
export const loneIn = (grouped, thread) => {
  const group = grouped.find(one => one.is_lone && one.threads.includes(thread));
  return group ? nameOf(group) : null;
};
/* The cards of `rows`, fullest first, each group where its first thread
   stands. `at` is when the document was asked for (`asOf`), and `above` the
   thread that Home's panel shows. */
export function threadCards(rows, grouped, at, above = null) {
  const groups = new Map(grouped.filter(group => !group.is_lone).flatMap(group => group.threads.map(thread => [thread, group])));
  holding.clear();
  return rows.flatMap((row, place) => {
    const group = groups.get(row.thread);
    if (!group) return row.thread === above ? [] : [threadCard(row, {group: loneIn(grouped, row.thread)})];
    const theirs = rows.filter(one => groups.get(one.thread) === group);
    return theirs[0] === rows[place] ? [groupCard(group, theirs, at, above)] : [];
  });
}
function groupCard(group, rows, at, above) {
  const own = isOpen(group, at), others = othersKey(group.id), focus = focused();
  const inOthers = (group.more ?? []).some(one => cardKey(one) === focus), isHeld = inOthers || focus === others || rows.some(row => row.thread !== above && cardKey(row) === focus);
  const open = own || isHeld, name = nameOf(group), [dot, words] = STATES[group.state] ?? ["quiet", idle(group.since)];
  if (isHeld && !own) holding.add(focus);
  const counts = [plural(group.total, "thread"), group.working ? `${group.working} working` : null, group.waiting ? `${group.waiting} waiting on you` : null];
  const state = h("p", {class: "state mono muted"}, h("span", {class: `dot ${dot}`, "aria-hidden": "true"}), words);
  const head = [h("p", {class: "where mono muted"}, group.projects.length > 1 ? group.projects.map(tile) : null, h("span", {}, counts.filter(Boolean).join(" \u00b7 "))),
    h("h3", {class: "card-title"}, h("button", {type: "button", class: "group-name", "data-k": `group ${group.id}`, "aria-expanded": String(open), title: name,
      onclick: event => turn(group.id, event.currentTarget.getAttribute("aria-expanded") !== "true")}, h("span", {class: "chevron", "aria-hidden": "true"}), h("bdi", {}, name)))];
  if (!open) {
    const named = rows.find(row => row.state === "waiting") ?? rows[0];
    return h("article", {class: "thread-card on-canvas group"}, head, h("p", {class: "fullest"}, h("bdi", {}, named.title || "Untitled")), fullness(named, "canvas"), state);
  }
  const cards = rows.filter(row => row.thread !== above).map(row => threadCard(row, {level: 4}));
  return h("article", {class: "thread-card on-canvas group open"}, h("div", {class: "group-head"}, head, state),
    rows.filter(row => row.thread === above).map(shownAbove), cards.length ? h("div", {class: "cards"}, cards) : null,
    group.more?.length ? othersPart(group.more, others, S.open.has(others) || inOthers) : null,
    group.elsewhere ? h("p", {class: "small muted"}, `${group.elsewhere} more in other projects`) : null);
}
const tile = project => h("i", {class: "tile", role: "img", "aria-label": project.name, title: project.name}, letterOf(project));
const shownAbove = row => h("p", {class: "shown-above"}, h("bdi", {class: "title"}, row.title || "Untitled"), h("span", {class: "mono muted"}, "Shown above"),
  row.state === "waiting" ? h("span", {class: "mono accent"}, "Waiting on you") : null);
function othersPart(more, key, isShown) {
  return h("div", {class: "others"}, h("button", {type: "button", class: "text small", "data-k": key, "aria-expanded": String(isShown), onclick: () => turnOthers(key)}, `${more.length} more open`),
    isShown ? h("ul", {class: "bare"}, more.map(one => h("li", {}, h("a", {href: address("thread", one.thread), "data-k": cardKey(one)}, one.title || "Untitled"),
      h("span", {class: "mono muted"}, [one.project?.name, idle(one.since)].filter(Boolean).join(" \u00b7 "))))) : null);
}
