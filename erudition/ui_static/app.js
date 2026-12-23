/* The page: logs the tab in, follows the address, and draws the view it
   names. What is opened, typed, focused and scrolled to survives a redraw. */

import {S, $, address, edits, isChanged, routeOf, onDraw} from "./state.js";
import {dayOf} from "./format.js";
import {h, fit} from "./dom.js";
import {bye, count, linkToken, loggedOut, logIn, onReturn, parting, ping, recall, sayOnly, startOver} from "./server.js";
import {toasts} from "./toasts.js";
import {held, sendWaiting} from "./drafts.js";
import {sendLeaving} from "./capture.js";
import * as objectives from "./objectives.js";
import home from "./home.js";
import thread from "./thread.js";
import note, {headingAt} from "./note.js";
import search, {listen, leave as leaveSearch} from "./search.js";
import memories from "./memories.js";
import * as look from "./look.js";
import * as live from "./live.js";
import * as rail from "./rail.js";
import * as log from "./log.js";
import * as health from "./health.js";
import * as waiting from "./waiting.js";
import * as settings from "./settings.js";
import * as project from "./project.js";
import "./peek.js";

/* A view of v17 is a module that exports `view(el, route)`, which fills
   `el`, and may export `load(route, refresh)`, `enter(route)`, `ready(route)`,
   `title(route)` and `band(route)` (rail.js says what a band holds), and
   `follows(route)`, the documents live.js loads again when they change. One
   without `view` yet says so. */
const NAMES = {log: "Log", health: "Health", waiting: "Waiting on you", objectives: "Objectives", settings: "Settings", project: "Project"};
function mounted(name, module) {
  return {
    load: refresh => module.load?.(S.route, refresh),
    enter: () => (module.enter ?? module.load)?.(S.route),
    view: () => {
      const el = document.createElement("div");
      if (module.view) module.view(el, S.route);
      else el.append(h("p", {class: "muted"}, "Not built yet."));
      return [...el.childNodes];
    },
    follows: module.follows && (() => module.follows(S.route)),
    ready: () => module.ready?.(S.route) ?? true,
    title: () => module.title?.(S.route) ?? NAMES[name],
    band: () => module.band?.(S.route) ?? {back: [["Home", address("home")]], name: NAMES[name]},
  };
}
const unknown = {
  load() {}, enter() {}, ready: () => true, title: () => "No such page",
  band: () => ({back: [["Home", address("home")]], name: "No such page"}),
  view: () => [h("p", {}, "Nothing is at this address: it may be mistyped, or from another version of Erudition."),
    h("p", {}, h("a", {href: address("home"), "data-k": "unknown home"}, "Home"))],
};
const VIEWS = {home, thread, note, search, memories, unknown, ...Object.fromEntries(
  Object.entries({log, health, waiting, objectives, settings, project}).map(([name, module]) => [name, mounted(name, module)]))};
const left = new Map();

/* --- drawing --- */

const TEXT = "textarea, input:not([type=checkbox])", FIELD = `${TEXT}:not([type=radio])`, DAY_MS = 10_000, SAVED_MS = 1_000;
/* A drop-down's list that is down, of which no event says when it closes. A
   browser that can't tell says so of the drop-down with the focus. */
const DOWN = CSS.supports("selector(select:open)") ? "select:open" : "select", CLOSED_MS = 200;
const isDown = () => !!$("app").querySelector(DOWN)?.matches(":focus");
const keys = () => new Map([...document.querySelectorAll("[data-k]")].reverse().map(el => [el.dataset.k, el]));
let pressed = false, composing = false, waits = null, looking = 0;

/* A button that is held down or a word an input method is composing would be
   lost with its element, so a drawing waits for the end of both. */
function draw() {
  if (S.out || !S.entry) return;
  if (pressed || composing) {
    [waits, S.focus] = ["now", null];
    return;
  }
  waits = null;
  const view = VIEWS[S.route.name], at = document.activeElement, top = scrollY, wanted = S.focus, typing = typedIn;
  const had = $("app").contains(at) ? at.dataset.k : null, order = had ? [...$("app").querySelectorAll("[data-k]")].map(el => el.dataset.k) : [];
  const caret = [at?.selectionStart, at?.selectionEnd];
  S.focus = null;
  $("page").className = `on-${S.route.name}`;
  $("app").replaceChildren(...[view.view()].flat(Infinity).filter(Boolean));
  $("app").setAttribute("aria-busy", String(!view.ready()));
  document.title = rail.tabTitle(view.title());
  rail.drawBand(view);
  rail.drawRail();
  fit();
  toasts();
  if (wanted || had) refocus(wanted, had, order, caret);
  typedIn = typing;
  if (scrollY !== top) scrollTo(scrollX, top);
  if (view.ready()) settle();
}
/* The focus goes to what is asked for, else stays where it was, else goes to
   the nearest control before it that is still there. */
function refocus(wanted, had, order, caret) {
  const now = keys(), before = order.slice(0, order.indexOf(had)).reverse().filter(key => !now.get(key)?.matches(TEXT));
  for (const key of [wanted, had, ...before, "title"]) {
    const el = now.get(key);
    el?.focus({preventScroll: true});
    if (!el || document.activeElement !== el) continue;
    if (key === had && !wanted && caret[0] != null && el.setSelectionRange) el.setSelectionRange(...caret);
    return;
  }
}
function isReading() {
  const at = document.activeElement, chosen = getSelection();
  return $("app").contains(at) && at.matches(TEXT) || isDown()
    || !chosen.isCollapsed && ["app", "bar", "rail-body"].some(id => $(id).contains(chosen.anchorNode));
}
function drawSoon() {
  if (isReading() && $("app").getAttribute("aria-busy") === "false") wait();
  else draw();
}
/* What waits is drawn after the click or the input that ends the wait. */
function wait() {
  waits ??= "soon";
  clearTimeout(looking);
  if (isDown()) looking = setTimeout(drawWaiting, CLOSED_MS);
}
function drawWaiting() {
  if (waits) setTimeout(() => { if (waits && !pressed && !composing && (waits === "now" || !isReading())) draw(); else if (waits) wait(); });
}
const press = down => { pressed = down; drawWaiting(); };
addEventListener("pointerdown", event => { if (event.button === 0 && !event.ctrlKey) press(true); }, true);
for (const end of ["pointerup", "pointercancel"]) addEventListener(end, () => press(false), true);
addEventListener("blur", () => press(false));
addEventListener("pointermove", event => { if (pressed && !event.buttons) press(false); }, true);
addEventListener("compositionstart", () => { composing = true; }, true);
addEventListener("compositionend", () => { composing = false; drawWaiting(); }, true);
for (const end of ["focusout", "selectionchange"]) document.addEventListener(end, drawWaiting);
/* The rail's news waits as the view's does. */
addEventListener("home-changed", () => {
  if (pressed || composing || isReading()) wait();
  else rail.drawRail();
});

/* What the page shows: Home's document, which the rail reads too, and what
   the view follows. */
live.follow(() => {
  const own = VIEWS[S.route.name].follows?.() ?? [];
  return own.some(topic => topic.name === rail.followed.name) ? own : [rail.followed, ...own];
});
/* A view that follows nothing is read again when its tab is shown again, when
   its server is back and when a day ends. */
function readAgain() {
  if (!VIEWS[S.route.name].follows) load();
}
/* "Today" becomes "Yesterday" at midnight without any news. */
let day = dayOf(new Date());
setInterval(() => {
  if (day === dayOf(new Date())) return;
  day = dayOf(new Date());
  drawSoon();
  if (document.visibilityState === "visible") readAgain();
}, DAY_MS);

/* The first time a view has its content: back to where one was, or at the
   start, or at the heading a link names. */
function settle() {
  const restore = S.restore;
  if (!restore) return;
  S.restore = null;
  S.hold = restore.top;
  const name = S.route.params.get("at"), heading = !restore.top && name && headingAt(name);
  if (heading) heading.scrollIntoView();
  else scrollTo(0, restore.top);
  if (restore.focus) keys().get(restore.focus)?.focus({preventScroll: true});
  const opened = S.route.params.get("open");
  if (opened && !restore.top) $(`memory-${opened}`)?.scrollIntoView();
}
/* An image that arrives moves what is below it; stay until the reader moves. */
addEventListener("grown", () => { if (S.hold) scrollTo(0, S.hold); });
for (const moved of ["wheel", "pointerdown", "keydown", "touchstart"]) addEventListener(moved, () => { S.hold = 0; }, {passive: true, capture: true});

/* --- moving between views --- */

function go(to, stay = false) {
  if (!stay) {
    location.hash = to;
  } else if (location.hash !== to) {
    history.replaceState(history.state, "", to);
    arrive(true);
  }
}
function arrive(stay = false) {
  const before = S.entry, from = S.route.name === "note" ? S.route.arg : null;
  if (before && !stay) left.set(before.id, {top: scrollY, focus: document.activeElement?.dataset?.k});
  const known = history.state?.id ? history.state : null;
  if (!known) history.replaceState({id: crypto.randomUUID(), from: before ? S.route.name : null}, "");
  S.entry = history.state;
  S.route = routeOf(location.hash);
  if (!stay) {
    const typing = document.activeElement === $("q") && S.route.name === "search";
    S.restore = left.get(S.entry.id) ?? {top: known?.top ?? 0, focus: before && !typing ? "title" : null};
    S.hold = 0;
    objectives.leave();
    if (S.route.name !== "search") leaveSearch();
  }
  header();
  if (!stay) enter();
  VIEWS[S.route.name].enter(from, !known);
  draw();
  if (!stay && !S.restore?.top && S.restore) scrollTo(0, 0);
}
/* A new view fades in once; the redraws its answers bring don't. */
function enter() {
  const app = $("app");
  app.classList.remove("entering");
  void app.offsetWidth;
  app.classList.add("entering");
}
function header() {
  rail.arrived();
  if (S.route.name !== "search") $("q").value = "";
}
addEventListener("goback", () => {
  if (S.entry.from) history.back();
  else go(address(S.thread ? "thread" : "home"));
});
addEventListener("hashchange", () => {
  if (linkToken()) {
    sendWaiting();
    sendLeaving();
    bye();
    startOver();
  } else if (S.key && !S.out) {
    arrive();
  }
});

/* --- starting --- */

async function start() {
  try {
    await begin();
  } finally {
    look.shown();
  }
}
async function begin() {
  const token = linkToken(), said = parting();
  recall();
  if (token) {
    history.replaceState(null, "", "/");
    if (!await logIn(token)) return;
    if (S.thread) history.replaceState(null, "", address("thread"));
  } else if (said) {
    return sayOnly(said);
  }
  if (!S.key) return sayOnly(loggedOut());
  ping();
  await look.load();
  arrive();
}
const load = refresh => { if (S.entry && !S.out) VIEWS[S.route.name].load(refresh); };
onDraw(draw, drawSoon, load);
/* A field keeps what is typed in it until it is left, and is saved a moment
   later, or marked when that is refused. The search field's text is in the
   address. A field is known by its name, as a view drawn again has a new one;
   Chrome says of the old one that it changed, so `draw` puts the name back. */
let leftAt = -Infinity, typedIn = null;
const nameOf = field => field.dataset.k ?? field.id;
addEventListener("input", event => { typedIn = nameOf(event.target); }, true);
addEventListener("change", () => { [leftAt, typedIn] = [performance.now(), null]; }, true);
function isTyping() {
  const at = document.activeElement;
  return at !== $("q") && !!at?.matches(FIELD) && nameOf(at) === typedIn && !!at.value || performance.now() - leftAt < SAVED_MS || !!document.querySelector("[aria-invalid=true]");
}
/* A message with a button offers to undo what isn't sent yet, or was just done. */
onReturn(() => {
  readAgain();
  live.askNow();
}, () => [...edits.values()].some(isChanged) || held() > 0 || !!$("capture-text").value.trim() || !!$("toasts").querySelector("button") || isTyping());
listen(go);
history.scrollRestoration = "manual";
addEventListener("counted", event => count(event.detail));
addEventListener("pageshow", event => { if (event.persisted) shownAgain(); });
addEventListener("pagehide", () => {
  if (S.entry) history.replaceState({...S.entry, top: scrollY}, "");
  sendWaiting();
  sendLeaving();
  bye();
});
addEventListener("resize", fit);
/* Home gone back to is a visit, which its own load records. */
function shownAgain() {
  if (S.route.name === "home") load();
  else readAgain();
  live.askNow();
}
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") shownAgain(); });
start();
