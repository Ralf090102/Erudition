/* The page: logs the tab in, follows the address, and draws the view it
   names. What is opened, typed, focused and scrolled to survives a redraw. */

import {isSettling, S, $, address, holds, isForGone, routeOf, onDraw, onShown, wouldLose} from "./state.js";
import {dayOf} from "./format.js";
import {h, fit} from "./dom.js";
import {bye, count, isOutdated, keep, kept, linkToken, loggedOut, logIn, onReturn, parting, ping, recall, sayOnly, startOver} from "./server.js";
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
import {besideNow, besideTo, isInSight, putBeside} from "./room.js";
import * as log from "./log.js";
import * as health from "./health.js";
import * as waiting from "./waiting.js";
import * as settings from "./settings.js";
import * as project from "./project.js";
import * as installwindow from "./installwindow.js";
import "./peek.js";

/* A view of v17 is a module that exports `view(el, route)`, which fills
   `el`, and may export `load(route, refresh)`, `enter(route)`, `ready(route)`,
   `title(route)` and `band(route)` (rail.js says what a band holds),
   `follows(route)`, the documents live.js loads again when they change, and
   `ages()`, the words of what gets older without any news. One without `view`
   yet says so. */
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
    ages: module.ages,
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

/* The fields a person types text in. A radio button, a switch and a drop-down
   that is closed can have the focus for hours and hold nothing back. */
const TEXT = "textarea, input:is([type=text], [type=search], [type=number])", DAY_MS = 10_000, SAVED_MS = 1_000;
/* A drop-down's list that is down, of which no event says when it closes. A
   browser that can't tell says so of the drop-down with the focus. */
const TELLS = CSS.supports("selector(select:open)"), DOWN = TELLS ? "select:open" : "select", CLOSED_MS = 200;
const isDown = () => !!$("app").querySelector(DOWN)?.matches(":focus");
const keys = () => new Map([...document.querySelectorAll("[data-k]")].reverse().map(el => [el.dataset.k, el]));

/* What a drawing would take out of a person's hands. A press (of the pointer
   or the space bar) and a word an input method is composing are lost with
   their element, so every drawing waits for their end. A selection and a
   list that is down are lost too: only what the person does just now is drawn
   over them, and the answer to a press over a selection older than the
   press. News waits for typing as well, unless the account's rights changed:
   it may take away what the account may no longer see. */
const holding = new Set();
let waits = null, looking = 0, chosenAt = 0, pressedAt = 0, isDrawing = false, drawn = null, aged;
const isActing = () => !!window.event?.isTrusted;
const isReady = () => $("app").getAttribute("aria-busy") === "false";
function isChoosing() {
  const chosen = getSelection();
  return !chosen.isCollapsed && ["app", "bar", "rail-body"].some(id => $(id).contains(chosen.anchorNode));
}
const isTaken = () => isReady() && (isChoosing() && chosenAt > pressedAt || TELLS && isDown());
const isReading = () => isReady() && ($("app").contains(document.activeElement) && document.activeElement.matches(TEXT) || isDown() || isChoosing());

function draw() {
  if (S.out || !S.entry) return;
  if (isDrawing) return wait("now");
  if (holding.size || !isActing() && isTaken()) {
    S.focus = null;
    return wait("now");
  }
  waits = null;
  const view = VIEWS[S.route.name], at = document.activeElement, top = scrollY, wanted = S.focus, typing = typedIn;
  const had = $("app").contains(at) ? at.dataset.k : null, order = had ? [...$("app").querySelectorAll("[data-k]")].map(el => el.dataset.k) : [];
  const caret = [at?.selectionStart, at?.selectionEnd], beside = besideNow(), isSeen = !!wanted || !had || !!at.closest(".beside") && isInSight(at);
  S.focus = null;
  $("page").className = `on-${S.route.name}`;
  /* A field that goes says that it changed, and a button that it lost the
     focus: what they ask for then is drawn after this. */
  isDrawing = true;
  const shown = JSON.stringify([S.route.name, S.route.arg]), isOther = shown !== drawn;
  let given = null;
  try {
    const nodes = view.view();
    [given, S.focus] = [S.focus, null];
    live.redraw($("app"), nodes, isOther);
  } finally {
    isDrawing = false;
  }
  [drawn, aged] = [shown, view.ages?.()];
  $("app").setAttribute("aria-busy", String(!view.ready()));
  document.title = rail.tabTitle(view.title());
  rail.drawBand(view);
  rail.drawRail();
  fit();
  toasts();
  installwindow.drawWindow();
  if (scrollY !== top) scrollTo(scrollX, top);
  putBeside(isOther ? null : beside);
  if (wanted || had) refocus(wanted, had, given, order, caret, isSeen);
  typedIn = typing;
  if (view.ready()) settle();
  drawWaiting();
}
/* The focus goes to what is asked for, else stays where it was, else goes to
   what the view gave the place of the one that is gone, by `S.focus` as it was
   drawn, else to the nearest control before it that leads somewhere: a press
   meant for the one that is gone does nothing there. Where it comes to in the
   column beside is brought into sight, unless the person had scrolled away
   from it or was at a place outside that column. */
function refocus(wanted, had, given, order, caret, isSeen) {
  const at = document.activeElement;
  if (!wanted && at.dataset.k === had && $("app").contains(at)) return;
  const now = keys(), before = order.slice(0, order.indexOf(had)).reverse().filter(key => now.get(key)?.matches(live.LEADS));
  for (const key of [wanted, had, given, ...before, "title"]) {
    const el = now.get(key);
    el?.focus({preventScroll: true});
    if (!el || document.activeElement !== el) continue;
    if (key === had && !wanted && caret[0] != null && el.setSelectionRange) el.setSelectionRange(...caret);
    if (key !== had && isSeen && el.closest(".beside")) el.scrollIntoView({block: "nearest"});
    return;
  }
}
function drawSoon() {
  if (isOutdated()) live.dropNow();
  else if (holding.size || isReading()) wait("soon");
  else draw();
}
/* What waits is looked at again after each click or input that may end the
   wait, and drawn as it would be if it came then. */
function wait(how) {
  waits = waits === "now" ? waits : how;
  clearTimeout(looking);
  if (isDown()) looking = setTimeout(drawWaiting, CLOSED_MS);
}
function drawWaiting() {
  if (waits) setTimeout(() => { if (waits) waits === "now" ? draw() : drawSoon(); });
}
function hold(what, isHeld) {
  isHeld ? holding.add(what) : holding.delete(what);
  if (!isHeld) drawWaiting();
}
function press(what) {
  pressedAt = performance.now();
  if (what) hold(what, true);
}
addEventListener("pointerdown", event => { if (event.button === 0 && !event.ctrlKey) press("pointer"); }, true);
for (const end of ["pointerup", "pointercancel"]) addEventListener(end, () => hold("pointer", false), true);
addEventListener("pointermove", event => { if (holding.has("pointer") && !event.buttons) hold("pointer", false); }, true);
/* Beside another key the system may take the bar's release. */
addEventListener("keydown", event => {
  if (event.key === "Enter") press();
  if (event.key === " " && !event.repeat && !event.metaKey && !event.ctrlKey && !event.altKey) press("space");
}, true);
/* Beside Option the bar's release types another character. */
addEventListener("keyup", event => { if (event.key === " " || event.code === "Space" || event.key === "Meta") hold("space", false); }, true);
addEventListener("blur", event => { if (event.target === window) for (const what of ["pointer", "space"]) hold(what, false); });
addEventListener("compositionstart", () => hold("word", true), true);
addEventListener("compositionend", () => hold("word", false), true);
document.addEventListener("focusout", drawWaiting);
document.addEventListener("selectionchange", () => {
  chosenAt = performance.now();
  drawWaiting();
});
/* The rail's news waits as the view's does. */
addEventListener("home-changed", () => {
  if (isOutdated()) drawSoon();
  else if (holding.size || isReading()) wait("soon");
  else rail.drawRail();
});

/* What the page shows: Home's document, which the rail reads too, the look,
   the last install while that is told of, and what the view follows. */
live.follow(() => {
  const own = VIEWS[S.route.name].follows?.() ?? [], everywhere = [rail.followed, settings.followed, ...(installwindow.isFollowed() ? [installwindow.followed] : [])];
  return [...everywhere.filter(topic => !own.some(({name}) => name === topic.name)), ...own];
});
/* A view that follows nothing is read again when its tab is shown again, when
   its server is back and when a day ends. */
function readAgain() {
  if (!VIEWS[S.route.name].follows) load();
}
/* "Today" becomes "Yesterday" at midnight without any news, and "2 hours ago"
   becomes 3. */
let day = dayOf(new Date());
setInterval(() => {
  if (aged !== VIEWS[S.route.name].ages?.()) drawSoon();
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
  const isNew = !restore.top && !restore.asLeft, name = S.route.params.get("at"), heading = isNew && name && headingAt(name);
  if (heading) heading.scrollIntoView();
  else scrollTo(0, restore.top);
  besideTo(restore.beside ?? 0);
  if (restore.focus) keys().get(restore.focus)?.focus({preventScroll: true});
  const opened = S.route.params.get("open");
  if (!opened || !isNew) return;
  $(`memory-${opened}`)?.scrollIntoView();
  $("app").querySelector(".list [aria-current]")?.scrollIntoView({block: "nearest"});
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
  if (before && !stay) left.set(before.id, {top: scrollY, beside: besideNow()?.top, focus: document.activeElement?.dataset?.k});
  const known = history.state?.id ? history.state : null;
  if (!known) history.replaceState({id: crypto.randomUUID(), from: before ? S.route.name : null}, "");
  S.entry = history.state;
  S.route = routeOf(location.hash);
  live.dropUnwanted();
  if (!stay) {
    const typing = document.activeElement === $("q") && S.route.name === "search";
    S.restore = left.get(S.entry.id) ?? {top: known?.top ?? 0, beside: known?.beside, focus: before && !typing ? "title" : null};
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
  rail.drawStrip();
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
  installwindow.begin();
  pickUp();
  arrive();
}

/* --- to another machine's page and back --- */

/* What the tab leaves for another machine's page: that page is another
   document, so this one is made anew on the way back. */
function setAside() {
  keep("trip", JSON.stringify({id: S.entry.id, at: location.hash, top: scrollY, beside: besideNow()?.top, open: [...S.open], all: [...S.all], line: $("capture-text").value}));
}
/* By the browser's Back to the entry it was left at, or by the other page's
   link to this one, which names no view. What its address asked for was done
   before. */
function pickUp() {
  const trip = JSON.parse(kept("trip")), known = history.state?.id;
  keep("trip", null);
  if (!trip || (known ? known !== trip.id : location.hash)) return;
  if (!known) history.replaceState({id: trip.id, from: null, top: trip.top}, "", trip.at || "#/");
  for (const key of trip.open) S.open.add(key);
  for (const key of trip.all) S.all.add(key);
  left.set(trip.id, {top: trip.top, beside: trip.beside, asLeft: true});
  if (!trip.line || $("capture-text").value) return;
  $("capture-text").value = trip.line;
  $("capture-text").dispatchEvent(new Event("input"));
}
const load = refresh => { if (S.entry && !S.out) VIEWS[S.route.name].load(refresh); };
onDraw(draw, drawSoon, load);
/* A field keeps what is typed in it until it is left, and is saved a moment
   later, or marked when that is refused. The search field's text is in the
   address, and so is the word that the memories are narrowed by. A field is
   known by its name, as a view drawn again has a new one; Chrome says of the
   old one that it changed, so `draw` puts the name back. */
let leftAt = -Infinity, typedIn = null;
const nameOf = field => field.dataset.k ?? field.id, IN_ADDRESS = ["q", "filter"];
addEventListener("input", event => { typedIn = nameOf(event.target); }, true);
addEventListener("change", () => { [leftAt, typedIn] = [performance.now(), null]; }, true);
const isJustLeft = () => performance.now() - leftAt < SAVED_MS;
function isTyping() {
  const at = document.activeElement;
  return !!at?.matches(TEXT) && !IN_ADDRESS.includes(nameOf(at)) && nameOf(at) === typedIn && !!at.value && !isForGone(typedIn) || !!document.querySelector("[aria-invalid=true]");
}
holds({types: isTyping, settles: isJustLeft});
/* A message with a button offers to undo what isn't sent yet, or was just done. */
onReturn(() => {
  readAgain();
  live.askNow();
}, () => wouldLose() || held() > 0 || !!$("toasts").querySelector("button") || isTyping() || isSettling());
listen(go);
history.scrollRestoration = "manual";
addEventListener("counted", event => count(event.detail));
addEventListener("pageshow", event => {
  if (!event.persisted) return;
  keep("trip", null);
  rail.stay();
  shownAgain();
});
addEventListener("pagehide", () => {
  if (S.entry) history.replaceState({...S.entry, top: scrollY, beside: besideNow()?.top}, "");
  if (S.entry && rail.isGoing()) setAside();
  sendWaiting();
  sendLeaving();
  bye();
});
addEventListener("resize", fit);
/* Home gone back to is a visit, which its own load records. The ping is what
   a person asked for: without an answer the page says so at once,
   where live.js waits for its third question. */
function shownAgain() {
  if (S.route.name === "home") load();
  else readAgain();
  ping();
  live.askNow();
}
onShown(shownAgain);
start();
