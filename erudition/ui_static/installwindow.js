/* The install's window: a small one in the lower right corner that shows the
   steps of the last install, from `/api/install` (v25/03). It opens by itself
   in the tab where a yes was answered with "installing"; every other tab has
   "Show steps" beside the line about it. How an install ended is told here
   too: by the window while it is open, else by a message at the foot.

   Its parts stay the same elements while they show the same, so neither a
   press nor the focus is lost, and a step is shown while a person types
   elsewhere. */

import {S, $, draw, drawSoon, here, holds, onShown, say} from "./state.js";
import {h, btn, copyButton, doItThere} from "./dom.js";
import {VERSION, awayLine, isOutdated, keep, kept, onAway, read, tellAway} from "./server.js";
import {loading} from "./live.js";
import {homeDoc, homeFailed} from "./rail.js";
import {notify} from "./toasts.js";

/* `mode` is null, "open" or "hidden", the last two for the run to the version
   `to`. They are kept for this tab (the storage's `window`) with `told`, the
   state that a screen reader heard last, since the new version's page is
   another document. `isKept` until the first answer tells whether that is
   still the last run. `doc` is the last answer. `lacks` says that the server
   gave none, and `isUnknown` that it is of a version without this document.
   `turn` counts the runs that began here: an answer that was asked for before
   is about the one before. */
const W = {mode: null, to: null, told: null, isKept: false, doc: null, lacks: false, isUnknown: false, turn: 0, closing: 0, isLetGo: false};
const CLOSES_MS = 6_000, SECOND_MS = 1_000, GAP = 8;
const LINES = ["installing", "failed", "not back"];
const hasEnded = doc => doc.state !== "installing";
const hasFailed = doc => doc.state === "failed" || doc.state === "not back";
/* What is done without steps is told by the message alone. */
const isShowable = doc => doc.state !== "none" && (doc.state !== "done" || !!doc.steps);
const isOpen = () => W.mode === "open" && !!W.doc && isShowable(W.doc);

function become(mode, more = {}) {
  Object.assign(W, {mode, isKept: false, ...more});
  store();
}
const store = () => keep("window", W.mode && JSON.stringify({mode: W.mode, to: W.to, told: W.told}));
addEventListener("serverback", store);
export function begin() {
  const was = JSON.parse(kept("window"));
  if (!was) return;
  Object.assign(W, was, {isKept: true});
  load();
}

/* --- what it reads --- */

/* Followed only while Home's line is about an install, or the window is open. */
export const isFollowed = () => !W.isUnknown && (W.mode === "open" || LINES.includes(homeDoc()?.update?.state));
export const followed = {name: "install", held: () => W.doc, load, lost() {}, isPrompt: true};
async function load(limit) {
  const {turn} = W, said = await loading("install", read("/api/install", undefined, limit));
  if (!said || S.out || turn !== W.turn) return;
  const isOffered = !!showSteps();
  W.lacks = !!said.error && !!said.status;
  W.isUnknown = said.status === 404;
  if (!said.error) heard(said);
  outcome();
  drawWindow();
  if (isOffered !== !!showSteps()) drawSoon();
}
/* A window that is open shows the last install, whoever began it. Once there
   is none to show, the next one opens nothing here. */
function heard(doc) {
  if (doc.state === "none" || W.isKept && doc.to !== W.to) become(null);
  W.doc = doc;
  if (!hasEnded(doc)) keep("installing", doc.to);
  if (!isOpen()) return;
  if (doc.state !== W.told) say(`${titleOf(doc)}.${hasFailed(doc) ? ` ${reasonOf(doc)}` : ""}`);
  become("open", {to: doc.to, told: doc.state});
}

/* --- how it opens and closes --- */

/* A yes was answered with "installing". Until the first answer the window
   knows the run's name. */
export function began(to, back) {
  W.turn++;
  keep("installing", to);
  become("open", {to, told: null, doc: {state: "installing", to, back, from: null, at: null, steps: null, left: []}});
  comes();
  load();
}
/* The button that opens it, beside a line about an install (health.js). */
export function showSteps() {
  const {doc} = W, state = homeDoc()?.update?.state;
  const isAbout = !!doc && doc.state === state && (hasFailed(doc) || state === "installing" && !!doc.steps);
  return isAbout && !isOpen() ? btn("Show steps", show, "steps show", "text") : null;
}
/* By a key the focus goes along: the button that has it goes. */
function show(event) {
  if (event.detail === 0) S.focus = "steps title";
  become("open", {to: W.doc?.to ?? W.to, told: W.doc?.state ?? null});
  comes();
  draw();
  load();
}
/* It moves in where a person opened it, and stands there after a reload. */
const comes = () => $("steps").classList.toggle("comes", $("steps").hidden);
/* "Hide" while it runs, "Close" once it has ended. */
function leave() {
  shut(hasEnded(W.doc) ? null : "hidden");
  S.focus = "steps show";
  draw();
}
function shut(mode = null) {
  become(mode);
  drawWindow();
}
/* The one that says that all went well closes by itself, once nobody is at it. */
const isOver = () => isOpen() && W.doc.state === "done" && !W.doc.left.length && W.doc.to === VERSION;
const isAtIt = () => document.visibilityState !== "visible" || $("steps").matches(":hover") || $("steps").contains(document.activeElement);
function closeSoon() {
  if (isOver() && !isAtIt()) return void (W.closing ||= setTimeout(ifNobodyIsAtIt, CLOSES_MS));
  stay();
}
function stay() {
  clearTimeout(W.closing);
  W.closing = 0;
}
/* Nothing tells that the tab was hidden meanwhile. It begins again when it is shown. */
function ifNobodyIsAtIt() {
  W.closing = 0;
  if (!isAtIt()) shut();
}
for (const moved of ["pointerenter", "pointerleave", "focusin", "focusout"]) $("steps").addEventListener(moved, () => setTimeout(closeSoon));
onShown(() => {
  stay();
  closeSoon();
});
$("steps").addEventListener("keydown", event => { if (event.key === "Escape") leave(); });

/* --- how it ended ---
   That is told once in each tab that saw it begin, by the page of the version
   that is in use then: the one before it is about to reload. A look that
   failed says nothing: what is held is from before the click. An open window
   tells it as soon as its own document has it. */

function outcome() {
  const update = homeDoc()?.update, awaited = kept("installing"), {mode, doc} = W, hasItsEnd = !!doc && hasEnded(doc);
  if (isOpen() && hasItsEnd && doc.to === awaited && (doc.state !== "done" || awaited === VERSION)) return keep("installing", null);
  if (!update?.line || homeFailed()) return;
  if (update.state === "installing") return hasItsEnd && doc.to === update.to ? null : keep("installing", update.to);
  const isIn = update.installed === awaited;
  if (!awaited || isIn && awaited !== VERSION || mode === "open" && !hasItsEnd && !W.lacks) return;
  keep("installing", null);
  if (mode) shut();
  if (isIn) notify(`Erudition ${awaited} is in use now${S.elsewhere ? ` on ${S.elsewhere.host}` : ""}.`);
  else if (mode === "hidden" && LINES.includes(update.state)) notify(`${titleOf({state: update.state, to: awaited})}.`, "Show steps", show);
}
addEventListener("home-changed", () => {
  outcome();
  drawWindow();
});
holds({runs: () => !!kept("installing")});

/* --- what it says --- */

const STEPS = {
  published: ["Checking who published it", "Publisher checked"],
  fetched: ["Downloading", "Downloaded"],
  installed: ["Installing", "Installed"],
  checked: ["Checking that it works", "Checked that it works"],
  "in use": ["Putting it in use", "In use"],
  page: ["Restarting this page", "Page restarted"],
  tidied: ["Tidying up", "Tidied up"],
};
const titleOf = ({state, to, back}) => ({installing: `${back ? "Going back to" : "Installing"} ${to}`, done: `${to} is in use`,
  failed: `${to} wasn't installed`, "not back": `${to} isn't in use again`})[state];
const reasonOf = ({why}) => here(`${why.charAt(0).toUpperCase()}${why.slice(1).replace(/\.$/, "")}.`);
function nameOf({key}, {from, again}, isFinished) {
  const name = STEPS[key][isFinished ? 1 : 0];
  return key !== "installed" ? name : again && !isFinished ? "Installing once more, without uv's cache" : from ? `${name} beside ${from}` : name;
}
/* The two clocks of another machine's page can differ, so that has no running
   time. What is done took as long as its steps. */
function timeOf({state, at, steps}) {
  const seconds = state === "done" ? steps.reduce((sum, step) => sum + (step.seconds ?? 0), 0)
    : state === "installing" && at && !S.elsewhere ? Math.max(0, Date.now() - Date.parse(at)) / SECOND_MS : null;
  return seconds === null ? "" : `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}
/* Only the personal account runs what a machine is told to do. */
export const isPersonal = () => homeDoc()?.rail?.account?.reads === null;

/* --- its parts --- */

const P = {title: h("h2", {id: "steps-title", tabindex: -1, "data-k": "steps title"}), time: h("span", {class: "took"}), list: h("ol"), notes: h("div", {class: "notes"}),
  asks: h("div", {class: "notes"}), more: h("div", {class: "more"}), leave: btn("", leave, "steps leave"), lines: new Map(), shows: new Map()};
$("steps").append(h("header", {}, P.title, P.time), P.list, P.notes, P.asks, h("div", {class: "acts"}, P.more, P.leave));

const words = (el, text) => { if (el.textContent !== text) el.textContent = text; };
/* A part is made anew when it shows something else. The focus stays on the
   same control, else goes to the title. */
function put(part, shows, make) {
  const now = JSON.stringify(shows);
  if (P.shows.get(part) === now) return;
  P.shows.set(part, now);
  const had = part.contains(document.activeElement) ? document.activeElement.dataset.k : null;
  part.replaceChildren(...[make()].flat(Infinity).filter(Boolean));
  if (had) (part.querySelector(`[data-k="${CSS.escape(had)}"]`) ?? P.title).focus({preventScroll: true});
}
const MARKS = {done: "\u2713", failed: "\u2715"};
function lineOf(step, state, doc) {
  const name = nameOf(step, doc, state === "done" || state === "to come"), took = step.done && step.seconds !== null ? `${step.seconds.toFixed(1)} s` : "";
  const shows = JSON.stringify([name, state, took]), had = P.lines.get(step.key);
  if (had?.shows === shows) return had.el;
  const el = h("li", {class: state.replace(" ", "-")}, h("span", {class: "mark", "aria-hidden": "true"}, MARKS[state] ?? h("i", {})),
    h("span", {}, name, state === "failed" ? ": failed" : h("span", {class: "unseen"}, `, ${state}`)), h("span", {class: "took"}, took));
  P.lines.set(step.key, {shows, el});
  return el;
}
/* While the reload waits, the server of a later version answers this page: a
   step of its own that has no name here is left out. */
function drawSteps(doc) {
  const steps = doc.steps ?? [], at = steps.findIndex(step => !step.done);
  const lines = steps.map((step, i) => STEPS[step.key] ? lineOf(step, step.done ? "done" : i > at ? "to come" : hasFailed(doc) ? "failed" : "at work", doc) : null).filter(Boolean);
  if (lines.length !== P.list.children.length || lines.some((line, i) => line !== P.list.children[i])) P.list.replaceChildren(...lines);
}
/* The one command to copy stands beside "Close", several beside their lines. */
function drawNotes(doc) {
  const toDo = doc.left.flatMap(({to_do}) => to_do), isOwner = isPersonal(), away = hasFailed(doc) ? "" : awayLine();
  const copies = isOwner ? toDo.map(({command}) => copyButton(command, `steps copy ${command}`)).filter(Boolean) : [];
  put(P.notes, [doc.state, doc.why, doc.from, toDo, away, copies.length], () => [
    hasFailed(doc) ? [h("p", {class: "why"}, reasonOf(doc)), doc.from ? h("p", {}, `${doc.from} is still in use.`) : null] : null,
    toDo.map(({line, command}, i) => {
      const [before, ...after] = line.split(command);
      return [h("p", {}, "To do: ", before, h("code", {}, command), `${after.join(command)}.`), copies.length > 1 ? copies[i] : null];
    }),
    toDo.length && isOwner && S.elsewhere ? doItThere() : null, away ? h("p", {}, away) : null]);
  return copies.length === 1 ? copies[0] : null;
}
/* "Try again" is the button of Home's line: health.js gives its `key`, the
   `button` or what it `asks`, and why pressing it came to nothing (`told`). */
let retry = () => null;
export const onRetry = part => { retry = part; };
function drawActs(doc, copy) {
  const again = hasFailed(doc) && homeDoc()?.update?.state === doc.state ? retry() : null, details = S.elsewhere ? null : doc.details;
  put(P.asks, again?.key ?? null, () => [again?.asks, again?.told]);
  put(P.more, [again?.key, details, copy?.dataset.k], () => [again?.button, details ? btn("Copy details", copyDetails, "steps details") : null, copy]);
  words(P.leave, hasEnded(doc) ? "Close" : "Hide");
}
async function copyDetails(event) {
  const button = event.currentTarget;
  try {
    await navigator.clipboard.writeText(W.doc.details);
    button.textContent = "Copied";
  } catch {
    button.textContent = "Couldn't copy";
  }
  setTimeout(() => { button.textContent = "Copy details"; }, 2_000);
}

/* --- drawing --- */

export function drawWindow() {
  if (S.out) return;
  if (isOutdated() && !W.isLetGo) Object.assign(W, {isLetGo: true, doc: null, turn: W.turn + 1});
  const el = $("steps"), isShown = isOpen(), {doc} = W;
  if (isShown) {
    words(P.title, titleOf(doc));
    words(P.time, timeOf(doc));
    drawSteps(doc);
    drawActs(doc, drawNotes(doc));
  }
  if (el.hidden === isShown) {
    const hadFocus = el.contains(document.activeElement);
    el.hidden = !isShown;
    if (hadFocus) document.querySelector("[data-k=title]")?.focus({preventScroll: true});
    tellAway();
  }
  place();
  closeSoon();
}
onAway(() => isOpen() && !hasEnded(W.doc));
addEventListener("away-told", () => { if (isOpen()) drawNotes(W.doc); });
setInterval(() => { if (!S.out && isOpen()) words(P.time, timeOf(W.doc)); }, SECOND_MS);

/* The foot of the page that it takes, its distance to the edge with it, is
   `--foot`: by that the view's end can be scrolled above it. A
   message that would lie over it stands above it, and it leaves room for that
   and for the bar at the top. The column beside (room.js) ends above it too,
   unless the page is so wide that the two don't meet. */
function place() {
  const el = $("steps"), toasts = $("toasts"), at = toasts.getBoundingClientRect(), beside = $("app").querySelector(".beside");
  const meets = ({width, right}) => !el.hidden && width > 0 && right + GAP > el.getBoundingClientRect().left, isMet = meets(at);
  if (beside) beside.style.setProperty("--foot", el.hidden || meets(beside.getBoundingClientRect()) ? "" : "0px");
  el.style.setProperty("--kept-free", `${$("gone").offsetHeight + (isMet ? at.height + GAP : 0)}px`);
  toasts.classList.toggle("above", isMet);
  document.documentElement.style.setProperty("--foot", `${el.hidden ? 0 : el.offsetHeight + parseFloat(getComputedStyle(el).bottom)}px`);
}
const sizes = new ResizeObserver(place);
for (const id of ["steps", "toasts", "gone"]) sizes.observe($(id));
addEventListener("resize", place);
/* Behind the peek and the open rail it is as still as the view. */
const covered = new MutationObserver(() => { $("steps").inert = !$("scrim").hidden || !$("peek-scrim").hidden; });
for (const id of ["scrim", "peek-scrim"]) covered.observe($(id), {attributes: true, attributeFilter: ["hidden"]});
