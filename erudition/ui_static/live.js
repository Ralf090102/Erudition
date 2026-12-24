/* A page that is left open shows what changes (v21/25), and is drawn again
   without taking anything out of a person's hands. Once a second, while
   the tab is seen and logged in, one question names every document that is
   shown with its tag, and each that has another tag by now is loaded. This is
   the one place that asks whether anything changed: a view says what it
   follows, and a document it loads by itself goes through `loading` too. */

import {S} from "./state.js";
import {h} from "./dom.js";
import {question, tagOf} from "./server.js";

const EVERY_MS = 1_000, LOAD_MS = 2_000, LIMIT_MS = 5_000, LONGEST_MS = 40_000;
const loads = new Map();
let shown = () => [], timer = 0, asking = false, atOnce = false;

/* `topics()` gives what the page shows now, each `{name, held(),
   load(limit), lost()}`: the document it has, how to load it and wait for it
   no longer than `limit` ms, and what to do when there is none any more. */
export const follow = topics => { shown = topics; };

const loadOf = name => {
  if (!loads.has(name)) loads.set(name, {under: 0, at: -Infinity, failed: false, tried: undefined, refused: false, limit: LIMIT_MS});
  return loads.get(name);
};
/* The answer to a load of the topic `name`, which every load of it goes
   through. `tried` is the tag that asked for a load which failed: only
   another tag asks for the next. A load that nobody answered tried nothing.
   One that isn't answered within the `limit` is given up, so what changes
   after it isn't held up; one that took longer than usual, answered or given
   up, gives the next twice that time. */
export async function loading(name, answer) {
  const load = loadOf(name), at = performance.now();
  load.under++;
  load.at = at;
  try {
    const said = await answer, took = performance.now() - at;
    load.failed = !!said.error;
    load.limit = took < LIMIT_MS ? LIMIT_MS : Math.min(2 * took, LONGEST_MS);
    if (tagOf(said) !== undefined) load.tried = load.failed ? tagOf(said) : undefined;
    else if (load.failed && !said.status) load.tried = undefined;
    return said;
  } finally {
    load.under--;
  }
}

/* The order of the answers to one question that is asked again and again. An
   answer counts although a newer question is on its way, and one that is
   older than the newest answer is dropped. A question that nobody answered
   stands in no answer's way, and says so only while none came since it was
   asked. `lost`: the server said meanwhile that the document is gone. */
export function turns() {
  let asked = 0, newest = 0, answers = 0;
  return {
    ask: () => ({turn: ++asked, before: answers}),
    takes({turn, before}, said) {
      if (said.error && !said.status) return answers === before;
      if (turn < newest) return false;
      newest = turn;
      answers++;
      return true;
    },
    lost() {
      newest = asked;
      answers++;
    },
  };
}

const seen = () => document.visibilityState === "visible" && S.key && S.entry && !S.out && !S.gone;
const tag = topic => tagOf(topic.held()) ?? "";
/* Asked now, or as soon as the question that is under way is answered. */
export function askNow() {
  if (asking) atOnce = true;
  else next(0);
}
function next(wait) {
  clearTimeout(timer);
  timer = setTimeout(ask, wait);
}
async function ask() {
  let wait = EVERY_MS;
  asking = true;
  try {
    if (seen()) wait = await compare();
  } finally {
    asking = false;
    next(atOnce ? 0 : wait);
    atOnce = false;
  }
}
/* Loads what changed, and says when to ask again. A question that the server
   refuses says nothing of any document: each is loaded once, so its view says
   what is wrong, and then not again until a question is answered. */
async function compare() {
  const had = new Map(shown().map(topic => [topic.name, tag(topic)]));
  const said = await question(Object.fromEntries(had));
  if (!said || !seen()) return EVERY_MS;
  if (!said.error) for (const load of loads.values()) load.refused = false;
  const waits = shown().filter(topic => had.has(topic.name))
    .map(topic => said.error ? refused(topic) : changed(topic, had.get(topic.name), said.tags[topic.name]));
  return Math.min(EVERY_MS, ...waits);
}
/* What the answer means for one topic, and in how long it may be loaded. An
   answer is about the document that was named: one loaded or asked for since
   is newer. */
function changed(topic, had, now) {
  const load = loadOf(topic.name);
  if (tag(topic) !== had || isUnderWay(load)) return EVERY_MS;
  if (now === "") {
    if (had) topic.lost();
    return EVERY_MS;
  }
  if (now === load.tried || now === had && !load.failed) return EVERY_MS;
  return again(topic, load, () => { load.tried = now; });
}
function refused(topic) {
  const load = loadOf(topic.name);
  return load.refused || isUnderWay(load) ? EVERY_MS : again(topic, load, () => { load.refused = true; });
}
const isUnderWay = load => load.under > 0 && performance.now() - load.at < load.limit;
function again(topic, load, note) {
  const since = performance.now() - load.at;
  if (since < LOAD_MS) return LOAD_MS - since;
  note();
  topic.load(load.limit);
  return EVERY_MS;
}
next(EVERY_MS);

/* --- drawing again ---
   A new drawing takes the old one's place, except for what a person or a
   screen reader would notice going: the control with the focus, and a
   message that says the same words. Each stays in the page with the elements
   around it, and the rest is new. A control that stays keeps what its press
   does, so one that acts stays only while it, and the item or the form it is
   part of, shows the same; what it can't show it looks up when it is
   pressed. Another view, or the same one for another thread or note, keeps
   nothing: its controls look the same and act on something else. */

/* These only show something or lead somewhere: they take a new label. The
   focus of a control that is gone goes to one of these, never to one that
   acts on something else. */
export const LEADS = "a[href], h1, summary, button[aria-expanded], button.at, button[data-k^='more ']";
const WHOLE = ".graph, form.edit, .item, .objective", SPEAKS = "[role=status], [role=alert], [aria-live]", FIELDS = "input, textarea, select";
const named = key => `[data-k="${CSS.escape(key)}"]`;

export function redraw(el, nodes, isOther = false) {
  const next = h("div", {}, nodes), at = document.activeElement, stays = {twins: new Map(), whole: new Set()};
  if (isOther) return el.replaceChildren(...next.childNodes);
  if (at !== el && el.contains(at) && at.dataset.k) {
    const place = [...el.querySelectorAll(named(at.dataset.k))].indexOf(at);
    stay(stays, [at, el], [next.querySelectorAll(named(at.dataset.k))[place], next]);
  }
  for (const old of el.querySelectorAll(SPEAKS)) {
    if ([...stays.whole].some(one => one.contains(old))) continue;
    const twin = [...next.querySelectorAll(SPEAKS)].find(one => !stays.twins.has(one) && one.isEqualNode(old));
    stay(stays, [old, el], [twin, next]);
  }
  put(el, next, stays);
}
/* Notes that `old` stays in the place of its `twin`, if the two are as alike
   as they have to be and stand in the same elements. */
function stay({twins, whole}, [old, el], [twin, next]) {
  if (!twin) return;
  const leads = old.matches(LEADS) && !old.closest(".graph"), part = leads ? null : old.closest(WHOLE);
  if (part) [old, twin] = [part, twin.closest(WHOLE)];
  if (!twin || !(leads ? isSameLead(old, twin) : isSame(old, twin))) return;
  const mine = [...around(old, el), old], theirs = [...around(twin, next), twin];
  const fits = (one, i) => theirs[i].tagName === one.tagName && theirs[i].id === one.id && foldOf(theirs[i]) === foldOf(one)
    && (twins.get(theirs[i]) ?? one) === one && (twins.has(theirs[i]) || ![...twins.values()].includes(one));
  if (mine.length !== theirs.length || !mine.every(fits)) return;
  mine.forEach((one, i) => twins.set(theirs[i], one));
  whole.add(old);
}
function around(el, top) {
  const all = [];
  for (let one = el.parentElement; one !== top; one = one.parentElement) all.unshift(one);
  return all;
}
const foldOf = el => el.matches("details") ? el.querySelector("summary")?.dataset.k : null;
const isSameLead = (old, twin) => old.tagName === twin.tagName && old.getAttribute("aria-expanded") === twin.getAttribute("aria-expanded");
/* A graph is laid out for its width once it is in the page, so what it was
   made of is compared. Whether a text is cut is known only there too. */
function isSame(old, twin) {
  if (old.matches(".graph")) return JSON.stringify([old.graphKey, old.title, old.links]) === JSON.stringify([twin.graphKey, twin.title, twin.links]);
  const mores = [...old.querySelectorAll("[data-k^='more ']")];
  [...twin.querySelectorAll("[data-k^='more ']")].forEach((more, i) => { more.hidden = mores[i]?.hidden ?? more.hidden; });
  return old.isEqualNode(twin);
}
function put(el, next, {twins, whole}) {
  const drawn = [...next.childNodes], shown = drawn.map(twin => twins.get(twin) ?? twin);
  for (const node of [...el.childNodes]) if (!shown.includes(node)) node.remove();
  let at = el.firstChild;
  shown.forEach((node, i) => {
    if (node === at) at = at.nextSibling;
    else el.insertBefore(node, at);
    if (node === drawn[i]) return;
    if (whole.has(node) && !node.matches(LEADS)) return fill(node, drawn[i]);
    dress(node, drawn[i]);
    if (!whole.has(node)) put(node, drawn[i], {twins, whole});
    else if (!node.isEqualNode(drawn[i])) node.replaceChildren(...drawn[i].childNodes);
  });
}
/* What is typed or ticked isn't in the attributes. */
function fill(node, twin) {
  const own = one => [...(one.matches(FIELDS) ? [one] : []), ...one.querySelectorAll(FIELDS)], theirs = own(twin);
  own(node).forEach((field, i) => { for (const name of ["value", "checked"]) if (field[name] !== theirs[i][name]) field[name] = theirs[i][name]; });
}
/* The page's policy allows a style that is set, not one written as an attribute. */
function dress(node, twin) {
  for (const {name} of [...node.attributes]) if (!twin.hasAttribute(name)) node.removeAttribute(name);
  for (const {name, value} of twin.attributes) if (name !== "style" && node.getAttribute(name) !== value) node.setAttribute(name, value);
  if (node.style.cssText !== twin.style.cssText) node.style.cssText = twin.style.cssText;
}
