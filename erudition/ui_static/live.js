/* A page that is left open shows what changes (v21/25), and is drawn again
   without taking anything out of a person's hands. Once a second, while
   the tab is seen, used and logged in, one question names every document that
   is shown with its tag, and each that has another tag by now is loaded. This is
   the one place that asks whether anything changed: a view says what it
   follows, and a document it loads by itself goes through `loading` too. What
   else a view shows is told to `beside`, which asks for it again. */

import {S, $, draw, isUnfinished, onShown} from "./state.js";
import {h} from "./dom.js";
import {READ_MS, isOutdated, question, rightsChanged, stands, tagOf} from "./server.js";

const EVERY_MS = 1_000, LOAD_MS = 1_500, LIMIT_MS = 5_000, LONGEST_MS = 40_000, SELDOM_MS = 60_000, UNTOLD_MS = 10_000;
const loads = new Map();
const QUIET_AFTER_MS = 5 * 60_000, QUIET_EVERY_MS = 15_000;
let shown = () => [], timer = 0, asking = false, atOnce = false, wake = null, rights;

/* `topics()` gives what the page shows now, each `{name, held(),
   load(limit), lost()}`: the document it has, how to load it and wait for it
   no longer than `limit` ms, and what to do when there is none any more. One
   that `isPrompt` is small and changes every second: no pause between two of
   its loads. */
export const follow = topics => { shown = topics; };
/* What `held` gives for a document that something was done to here since it
   was loaded: it is loaded again whatever the server's tag is, which can be the
   old one's when another tab took it back. */
export const STALE = {};

const loadOf = name => {
  if (!loads.has(name)) loads.set(name, {under: 0, at: -Infinity, asked: 0, newest: 0, answers: 0, failed: false, lacks: 0, tried: undefined, refused: null, limit: LIMIT_MS});
  return loads.get(name);
};
/* The answer to a load of the topic `name`, which every load of it goes
   through, or null when it doesn't count. One counts although a newer load is
   on its way, and one older than the newest answer doesn't. A load that nobody
   answered stands in no answer's way, and counts only while none came since it
   was asked. `tried` is the tag that asked for a load which failed. After a
   refusal only another tag asks for the next, and after a failure that names
   its own tag, which changes once it is over. A failure without one is tried
   again, ever more seldom (`lacks` counts them). A load that nobody answered
   tried nothing, and neither did one whose answer didn't count.
   One that isn't answered within the `limit` is given up, so what changes
   after it isn't held up; one that took longer than usual, answered or given
   up, gives the next twice that time. */
export async function loading(name, answer) {
  const load = loadOf(name), at = performance.now(), turn = ++load.asked, before = load.answers;
  load.under++;
  load.at = at;
  try {
    const said = await answer, took = performance.now() - at, isAnswer = !said.error || !!said.status;
    load.limit = took < LIMIT_MS ? LIMIT_MS : Math.min(2 * took, LONGEST_MS);
    if (isAnswer ? turn < load.newest : load.answers !== before) {
      load.tried = undefined;
      return null;
    }
    if (isAnswer) counted(load, turn);
    load.failed = !!said.error;
    load.lacks = isLacking(said) && tagOf(said) === undefined ? load.lacks + 1 : 0;
    if (tagOf(said) !== undefined) load.tried = load.failed ? tagOf(said) : undefined;
    else if (!isAnswer) load.tried = undefined;
    return said;
  } finally {
    load.under--;
  }
}
/* There is no answer, or the server couldn't make one: another time it may. */
export const isLacking = said => !!said.error && !(said.status < 500);
const waitAfter = lacks => Math.min(LOAD_MS * 2 ** (lacks - 1), SELDOM_MS);
function counted(load, turn) {
  load.newest = turn;
  load.answers++;
}

const seen = () => document.visibilityState === "visible" && S.key && S.entry && !S.out && !S.gone;
const tag = topic => tagOf(topic.held()) ?? "";
/* Asked now, or as soon as the question that is under way is answered. The
   answer to a ping isn't waited for: it says less than that question. */
export function askNow() {
  askedIn = null;
  if (wake) wake();
  else if (asking) atOnce = true;
  else next(0);
}

/* A page that nobody has touched for five minutes is quiet. It can't tell in
   another way that nobody sees it: T3 Code says of a tab that isn't on the
   screen that it is visible. A quiet page asks at the quarters of the clock's
   minute, so that all of a machine do it at one moment and share what the
   server finds. In between it asks once a second whether its login still
   stands, since another account's session can start in its thread. What a
   person began here and what isn't finished counts as use, and so does what is
   shown while the account may see something else by now; what a script did
   doesn't. A browser says that a resting pointer moved when the page did so
   below it, and that an element has the focus. That the window has it makes a
   quiet page ask once and leaves it quiet: T3 Code lends it to tabs that nobody
   sees (state.js), and whoever comes back to one moves the pointer, presses or
   scrolls next. */
let touchedAt = performance.now(), askedIn = null, pointerAt = "";
const isQuiet = () => performance.now() - touchedAt >= QUIET_AFTER_MS;
const quarter = () => Math.floor(Date.now() / QUIET_EVERY_MS);
function touched(event) {
  if (!event.isTrusted) return;
  const wasQuiet = isQuiet();
  touchedAt = performance.now();
  if (wasQuiet) askNow();
}
for (const what of ["pointerdown", "wheel", "keydown"]) addEventListener(what, touched, {capture: true, passive: true});
addEventListener("pointermove", event => {
  const at = `${event.screenX} ${event.screenY}`;
  if (!event.isTrusted || at === pointerAt) return;
  pointerAt = at;
  touched(event);
}, {capture: true, passive: true});
addEventListener("focus", event => { if (event.isTrusted && event.target === window && isQuiet()) askNow(); });
addEventListener("pageshow", event => { if (event.persisted) touched(event); });
onShown(touched);

function next(wait) {
  clearTimeout(timer);
  timer = setTimeout(ask, wait);
}
async function ask() {
  let wait = EVERY_MS;
  asking = true;
  try {
    if (isUnfinished() || isOutdated()) touchedAt = performance.now();
    const isAsked = () => askedIn === quarter();
    if (seen()) wait = isQuiet() && isAsked() && await isAsBefore() && isAsked() ? EVERY_MS : await compare();
  } finally {
    asking = false;
    next(atOnce ? 0 : isQuiet() ? Math.min(wait, QUIET_EVERY_MS - Date.now() % QUIET_EVERY_MS) : wait);
    atOnce = false;
  }
}
/* False once the account may see something else than when it was last told,
   and as soon as `askNow` wants the question itself. */
async function isAsBefore() {
  const said = await Promise.race([stands(), new Promise(done => { wake = done; })]);
  wake = null;
  return !!said && (!rights || !said.rights || said.rights === rights);
}
/* Loads what changed, and says when to ask again. A question that the server
   refuses says nothing of any document: each is loaded once, so its view says
   what is wrong, and then not again until a question is answered, or refused for
   another reason. */
async function compare() {
  askedIn = quarter();
  const had = new Map(shown().map(topic => [topic.name, tag(topic)]));
  const said = await question(Object.fromEntries(had));
  if (!said) askedIn = null;
  if (!said || !seen()) return EVERY_MS;
  if (!said.error) {
    for (const load of loads.values()) load.refused = null;
    const isOther = !!rights && !!said.rights && said.rights !== rights;
    rights = said.rights ?? rights;
    if (isOther) {
      rightsChanged();
      dropNow();
    }
    askOthers(isOther);
  }
  const waits = shown().filter(topic => had.has(topic.name))
    .map(topic => said.error ? refused(topic, said) : changed(topic, had.get(topic.name), said.tags[topic.name]));
  const wait = Math.min(EVERY_MS, ...waits);
  if (wait < EVERY_MS) askedIn = null;
  return wait;
}
/* What the answer means for one topic, and in how long it may be loaded. An
   answer is about the document that was named: one loaded or asked for since
   is newer. One that came without a tag (of a thread in which no session has
   begun) isn't gone when the server knows none either: it is loaded again now
   and then, since nobody tells what changes in it. */
function changed(topic, had, now) {
  const load = loadOf(topic.name);
  if (tag(topic) !== had || isUnderWay(load)) return EVERY_MS;
  if (now === "") {
    load.tried = undefined;
    if (!topic.held()) return EVERY_MS;
    if (!had && topic.held() !== STALE) return performance.now() - load.at < UNTOLD_MS ? EVERY_MS : again(topic, load, () => {});
    counted(load, load.asked + 1);
    topic.lost();
    return EVERY_MS;
  }
  const isTooSoon = !load.lacks || performance.now() - load.at < waitAfter(load.lacks);
  if (now === load.tried && isTooSoon || now === had && !load.failed) return EVERY_MS;
  return again(topic, load, () => { load.tried = now; });
}
function refused(topic, {status, error}) {
  const load = loadOf(topic.name), why = `${status} ${error}`;
  return load.refused === why || isUnderWay(load) ? EVERY_MS : again(topic, load, () => { load.refused = why; });
}
const isUnderWay = load => load.under > 0 && performance.now() - load.at < load.limit;
function again(topic, load, note) {
  const since = performance.now() - load.at;
  if (since < LOAD_MS && !topic.isPrompt) return LOAD_MS - since;
  note();
  topic.load(load.limit);
  return EVERY_MS;
}
next(EVERY_MS);

/* What a view shows beside its documents (a project's roadmap, a thread's tree,
   a search) has no tag to ask about. Each answer to such a question is told
   here with its `name`. One that the server couldn't give is asked for again
   by `load(limit)`, once a question for news is answered, ever more seldom and
   each time waited for longer; a refusal stands. One that was given is asked
   for again after `every` ms, if it gets old; its view asks for it whenever it
   is entered, so an answer that comes once it was left sets no time. Each is
   asked for again at once when the account's rights are others. All only while
   it `isWanted`. */
const others = new Map();
export function beside(name, said, load, isWanted, every = null) {
  if (every && !isWanted()) return void others.delete(name);
  const lacks = isLacking(said) ? (others.get(name)?.lacks ?? 0) + 1 : 0, isOld = !said.error && every;
  others.set(name, {lacks, load, isWanted, at: lacks ? performance.now() + waitAfter(lacks) : isOld ? performance.now() + every : Infinity});
}
/* A view that is entered again asks by itself. */
export function dropUnwanted() {
  for (const [name, one] of others) if (!one.isWanted()) others.delete(name);
}
function askOthers(isAll) {
  dropUnwanted();
  for (const one of [...others.values()].filter(one => isAll || performance.now() >= one.at)) {
    one.at = Infinity;
    one.load(Math.min(READ_MS * 2 ** one.lacks, 6 * READ_MS));
  }
}

/* Drawn without what is gone, or no longer this account's to see. That waits
   for no typing, whose text is an open edit, and for no selection: in the page
   it would keep the words standing. */
export function dropNow() {
  const chosen = getSelection();
  if (!chosen.isCollapsed && $("app").contains(chosen.anchorNode)) chosen.removeAllRanges();
  draw();
}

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
