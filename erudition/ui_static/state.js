/* What the whole page shares. A view keeps its own answers in its own file;
   what a person opened, typed or waits for is here, so a redraw keeps it. */

export const S = {
  key: null, thread: null, out: false, gone: false, loadedAt: null,
  route: {name: "home", arg: "", params: new URLSearchParams()}, entry: null, restore: null,
  home: null, all: new Set(), open: new Set(), focus: null,
  changes: 0, look: null, settings: {}, unkept: null, elsewhere: null,
};
export const UNDO_MS = 6_000;
export const $ = id => document.getElementById(id);

/* `elsewhere` is there when the page is another machine's than the one the
   person sits at (v22): `{host, visitor, page, vault}`, the two machines'
   names, the visitor's own page and the name of its vault's folder. What is
   said of "this machine" is then said of the host by its name. */
export const here = text => S.elsewhere && text ? text.replace(/\bin your own terminal\b/gi, () => `in a terminal on ${S.elsewhere.host}`)
  .replace(/\bthis machine\b/gi, () => S.elsewhere.host) : text;

/* `draw` shows what a person just did. `drawSoon` shows news from outside: it
   waits while they type or have text selected. */
let drawer = () => {}, sooner = () => {}, loader = () => {};
export const onDraw = (draw, soon, load) => { [drawer, sooner, loader] = [draw, soon, load]; };
export const draw = () => drawer();
export const drawSoon = () => sooner();
export const reload = refresh => loader(refresh);
/* The tab was hidden and is shown. T3 Code says to a tab that nobody looks at
   that it is visible, which it said all along, and lends it the focus: for ten
   seconds when the page got another title or address or was loaded, and while
   an agent works in it. So only what was hidden before is shown now. */
const shown = [];
export const onShown = then => { shown.push(then); };
let wasVisible = document.visibilityState === "visible";
document.addEventListener("visibilitychange", event => {
  const isShown = document.visibilityState === "visible" && !wasVisible;
  wasVisible = document.visibilityState === "visible";
  if (isShown) for (const then of shown) then(event);
});
export const say = text => { if (!S.out) $("said").textContent = text; };

/* --- open edits: every text being typed, by what it changes. `from` is what
   it started with, `now` what stands in the fields, `sent` what was saved
   last, `isUnheard` whether a save was never answered and none was heard
   since, and `isGone` whether the view that showed it last said that nothing
   takes it any more. An edit goes only when it is saved or given up. --- */

export const edits = new Map();
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
/* Whether nobody knows yet what came of a save. */
export const isOpen = edit => !!(edit.isSending || edit.isUnheard);
/* Whether a person's words may stand here only: also what looks like the
   note's own, while the note may have others by a save that nobody heard of. */
export const isChanged = edit => !same(edit.now, edit.from) || isOpen(edit) && Object.values(edit.now).some(text => text.trim());
export function open(key, from, more) {
  if (!edits.has(key)) edits.set(key, {key, from, now: {...from}, sent: null, told: null, asking: false, ...more});
  S.focus = `${Object.keys(from)[0]} ${key}`;
  draw();
}
/* Until its answer is there an edit isn't sent again (dom.js). */
export const sending = edit => Object.assign(edit, {sent: {...edit.now}, told: null, asking: false, isSending: true});
export const answered = (edit, {isLost}) => Object.assign(edit, {isSending: false, isUnheard: isLost || edit.isUnheard});
/* What was typed since it was sent stays open, on top of what was saved. */
export function saved(edit) {
  if (same(edit.now, edit.sent)) edits.delete(edit.key);
  else Object.assign(edit, {from: edit.sent, isUnheard: false});
}

/* --- what would go with the page. A module says of what it holds: `typed`,
   whether a person's words stand nowhere else, `waits`, whether a draft or a
   line for the inbox isn't known to be saved, `asks`, whether any change is on
   its way, `runs`, whether something that was begun here still goes on at the
   server: a sync, doctor, an install, a compaction, `types`, whether a field
   holds something half typed that nothing else knows of, and `settles`, whether
   what was typed just now is on its way to where it is kept. --- */

const holders = [{typed: () => [...edits.values()].some(isChanged)}];
export const holds = holder => { holders.push(holder); };
export const isWaiting = () => holders.some(({waits}) => waits?.());
export const isSettling = () => holders.some(({settles}) => settles?.());
/* What waits goes out as the page closes (app.js), as long as its server is there. */
export const wouldLose = () => !S.out && holders.some(({typed, waits, asks}) => typed?.() || (S.gone || !navigator.onLine) && (waits?.() || asks?.()));
addEventListener("beforeunload", event => { if (wouldLose()) event.preventDefault(); });
/* Whether all that is typed here is for what is gone: it can be copied or
   dropped, and there is nothing to save. */
export function isOnlyForGone() {
  const [own, ...others] = holders, typed = [...edits.values()].filter(isChanged);
  return own.typed() && typed.every(({isGone}) => isGone) && !others.some(({typed, waits, types}) => typed?.() || waits?.() || types?.());
}
export const isForGone = name => [...edits.values()].some(({isGone, key}) => isGone && name.endsWith(` ${key}`));
/* Whether anything that a person began here isn't finished yet. */
export const isUnfinished = () => edits.size > 0 || holders.some(holder => ["typed", "waits", "asks", "runs", "types", "settles"].some(what => holder[what]?.()));

/* Answers are taken in the order in which they were asked for: one asked for
   before what is shown was says how things stood then. */
export function inOrder() {
  let asked = 0, shown = 0;
  return {
    ask: () => ++asked,
    isNews: turn => turn > shown && !!(shown = turn),
    /* A document was read that is newer than whatever was asked for so far. */
    isRead: () => { shown = asked; },
  };
}

/* After an answer the focus goes to `to`, unless the person has left `own`,
   the things whose keys end with it, for somewhere else. */
export function passFocus(to, own) {
  const at = document.activeElement, key = at?.dataset.k;
  if (at === document.body || key === "title" || key?.endsWith(own)) S.focus = to;
}
/* An answer to a person who has moved on is news from outside. */
export const drawAnswer = edit => edit || S.focus ? draw() : drawSoon();

/* --- addresses: the view and what it shows, in the address's hash --- */

const encoded = path => path.split("/").map(encodeURIComponent).join("/");
const decoded = text => { try { return decodeURIComponent(text); } catch { return text; } };
/* Every view v17 has, by the name its address starts with. `settings` takes
   its tab as the argument, `project` and `note` a note's path. An address
   naming none of them is the view `unknown`, under its own address. */
export const ROUTES = ["home", "thread", "note", "search", "memories", "log", "health", "waiting", "objectives", "settings", "project"];

export function address(name, arg = "", params = {}) {
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value)).toString();
  return `#/${name === "home" ? "" : name}${arg ? `/${encoded(arg)}` : ""}${query ? `?${query}` : ""}`;
}
export function routeOf(hash) {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?", 2);
  const [name, ...rest] = path.split("/");
  const known = name === "" ? "home" : ROUTES.includes(name) && name !== "home" ? name : "unknown";
  return {name: known, arg: rest.map(decoded).join("/"), params: new URLSearchParams(query)};
}
