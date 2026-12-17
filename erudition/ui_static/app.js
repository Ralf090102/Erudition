/* The page: logs the tab in, follows the address, and draws the view it
   names. What is opened, typed, focused and scrolled to survives a redraw. */

import {S, $, address, routeOf, onDraw} from "./state.js";
import {fit} from "./dom.js";
import {bye, count, linkToken, loggedOut, logIn, parting, ping, recall, sayOnly, startOver} from "./server.js";
import {toasts} from "./toasts.js";
import {sendWaiting} from "./drafts.js";
import * as objectives from "./objectives.js";
import home from "./home.js";
import thread from "./thread.js";
import note, {headingAt} from "./note.js";
import search, {listen} from "./search.js";
import memories from "./memories.js";

const VIEWS = {home, thread, note, search, memories};
const left = new Map();

/* --- drawing --- */

const keyed = key => [...document.querySelectorAll("[data-k]")].find(el => el.dataset.k === key);

function draw() {
  if (S.out || !S.entry) return;
  const view = VIEWS[S.route.name], at = document.activeElement, key = S.focus ?? at?.dataset?.k, top = scrollY;
  const caret = S.focus ? null : [at?.selectionStart, at?.selectionEnd];
  S.focus = null;
  $("page").className = `on-${S.route.name}`;
  $("app").replaceChildren(...[view.view()].flat(Infinity).filter(Boolean));
  $("app").setAttribute("aria-busy", String(!view.ready()));
  document.title = view.title();
  fit();
  toasts();
  const back = key && keyed(key);
  if (back && back !== document.activeElement) {
    back.focus({preventScroll: true});
    if (caret?.[0] != null && back.setSelectionRange) back.setSelectionRange(...caret);
  }
  if (scrollY !== top) scrollTo(scrollX, top);
  if (view.ready()) settle();
}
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
  if (restore.focus) keyed(restore.focus)?.focus({preventScroll: true});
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
  }
  header();
  VIEWS[S.route.name].enter(from, !known);
  draw();
  if (!stay && !S.restore?.top && S.restore) scrollTo(0, 0);
}
function header() {
  const back = S.route.name === "home" && S.thread;
  $("bar").hidden = false;
  $("away").hidden = S.route.name === "home" && !S.thread;
  $("away").textContent = back ? "Back to the thread" : "Home";
  $("away").href = address(back ? "thread" : "home");
  if (S.route.name !== "search") $("q").value = "";
}
addEventListener("goback", () => {
  if (S.entry.from) history.back();
  else go(address(S.thread ? "thread" : "home"));
});
addEventListener("hashchange", () => {
  if (linkToken()) {
    sendWaiting();
    bye();
    startOver();
  } else if (S.key && !S.out) {
    arrive();
  }
});

/* --- starting --- */

async function start() {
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
  arrive();
}
const load = refresh => { if (S.entry && !S.out) VIEWS[S.route.name].load(refresh); };
onDraw(draw, load);
listen(go);
history.scrollRestoration = "manual";
addEventListener("counted", event => count(event.detail));
addEventListener("pageshow", event => { if (event.persisted) { ping(); load(); } });
addEventListener("pagehide", () => {
  if (S.entry) history.replaceState({...S.entry, top: scrollY}, "");
  sendWaiting();
  bye();
});
addEventListener("resize", fit);
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") { ping(); load(); } });
start();
