/* The peek: a note read in a panel beside the view that names it (D8). It is
   read-only and modal, and the view behind it stays where it is. It opens
   for a plain click on a note in a thread's Story or its "How it got here", a
   project's Links or Inputs, or a search's results; a link anywhere else goes
   to the note view. */

import {S, $, routeOf} from "./state.js";
import {h, title, muted, inObsidian} from "./dom.js";
import {stem} from "./format.js";
import {read, tagOf} from "./server.js";
import {beside} from "./live.js";
import {drawn, refusal, toLine, dropImages} from "./note.js";
import {goRound} from "./rail.js";

const FROM = {thread: "#story, .how", project: ".links, .inputs", search: ".hit"};
const BEHIND = ["rail", "bar", "app", "skip"];
/* `key` names the link it was opened by, which a redraw replaces; `inBox` is
   Enter in the search box, which opens the first result. */
const P = {asked: 0, key: null, inBox: false, tag: null};
const isOpen = () => !$("peek").hidden;

const isPlain = event => !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey;
function opens(link) {
  const from = FROM[S.route.name];
  return !!from && !!link.closest(from) && routeOf(link.getAttribute("href")).name === "note";
}
document.addEventListener("click", event => {
  const link = event.target.closest?.("a[href]");
  if (!link || !isPlain(event) || !opens(link)) return;
  event.preventDefault();
  open(link);
});

function open(link) {
  const to = link.getAttribute("href"), {arg: path, params} = routeOf(to);
  Object.assign(P, {key: link.dataset.k, inBox: document.activeElement === $("q"), tag: null});
  const body = h("div", {class: "note"}, named(title(stem(path))), muted("Loading"));
  const head = h("div", {class: "peek-head"}, h("button", {type: "button", "aria-label": "Close", "data-k": "close peek", onclick: close}, "\u2715"),
    h("a", {class: "button", href: to, "data-k": "open peek"}, "Open note"));
  $("peek").replaceChildren(head, body);
  show(true);
  $("peek").focus();
  load(path, params, head, body);
}
async function load(path, params, head, body, limit = undefined) {
  const turn = ++P.asked, note = await read("/api/note", {path}, limit);
  if (turn !== P.asked) return;
  beside("peek", note, longer => load(path, params, head, body, longer), () => turn === P.asked && isOpen());
  if (!note.error && tagOf(note) === P.tag) return;
  P.tag = note.error ? null : tagOf(note);
  if (body.contains(document.activeElement)) $("peek").focus();
  head.querySelector("[data-k=obsidian]")?.remove();
  if (note.error) return body.replaceChildren(named(title(stem(path))), ...[refusal(note, () => load(path, params, head, body))].flat());
  const {heading, text, properties, inProperties, lost, isFound, cut} = drawn(note, params);
  head.append(inObsidian(note, "Open in Obsidian", "button"));
  body.replaceChildren(...[named(heading), lost, inProperties ? properties : null, text, cut].filter(Boolean));
  if (isFound) toLine();
}
function named(heading) {
  heading.id = "peek-title";
  heading.dataset.k = "peek title";
  return heading;
}

function show(isShown) {
  $("peek").hidden = $("peek-scrim").hidden = !isShown;
  for (const id of BEHIND) $(id).inert = isShown;
}
export function close() {
  if (!isOpen()) return;
  show(false);
  $("peek").replaceChildren();
  dropImages();
  giveBack();
}
/* To where the peek was opened from, else to the view's title. A link in a
   fold that has closed is behind the fold's own line. */
function giveBack() {
  const link = [...$("app").querySelectorAll("[data-k]")].find(el => el.dataset.k === P.key), folded = link?.closest("details:not([open])");
  const titleOf = id => $(id).querySelector("[data-k=title]");
  for (const el of [P.inBox ? $("q") : null, folded ? folded.querySelector("summary") : link, titleOf("app") ?? titleOf("bar")]) {
    el?.focus({preventScroll: true});
    if (el && document.activeElement === el) return;
  }
}

/* The second click of a double click on a link lands on the scrim. */
$("peek-scrim").addEventListener("click", event => { if (event.detail < 2) close(); });
addEventListener("keydown", event => {
  if (!isOpen()) return;
  if (event.key === "Escape") close();
  if (event.key === "Tab") goRound($("peek"), event);
}, true);
/* Before app.js notes where the focus was, for the way back. */
addEventListener("hashchange", close, true);
