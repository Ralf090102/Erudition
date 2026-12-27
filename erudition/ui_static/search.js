/* Search as you type: notes, memories and Log lines with the line that
   holds the words. The address holds the query, so Back leaves the search
   and comes back to it. */

import {S, $, address, draw, drawSoon, say} from "./state.js";
import {h, title, muted, failed} from "./dom.js";
import {placeName} from "./memories.js";
import {folderName, plain, plural, shortDay} from "./format.js";
import {count, read} from "./server.js";
import {beside} from "./live.js";

const TYPING_MS = 150;
const Q = {asked: 0, for: "", results: null, more: false, error: null, projects: []};
const wanted = () => ({query: S.route.arg, project: S.route.params.get("project") ?? "", archive: S.route.params.has("archive")});
/* A project's name that isn't in the address yet. */
let timer = 0, typed = null;

/* `go` is app.js's: a first key opens the view, the next ones stay in it. */
export function listen(go) {
  const box = $("q");
  const run = () => {
    clearTimeout(timer);
    if (S.route.name === "search") go(here({query: box.value}), true);
    else if (box.value.trim()) go(address("search", box.value));
  };
  box.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, TYPING_MS); });
  box.addEventListener("keydown", event => { if (event.key === "ArrowDown" && step(null, 1)) event.preventDefault(); });
  $("find").addEventListener("submit", event => {
    event.preventDefault();
    const now = wanted();
    if (S.route.name === "search" && box.value === now.query && Q.for === JSON.stringify(now)) links()[0]?.click();
    else run();
  });
  addEventListener("keydown", event => {
    if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey || event.target.closest?.("input:not([type=checkbox]), textarea, select")) return;
    if (S.out) return;
    event.preventDefault();
    box.focus();
    box.select();
  });
  refine = (change, focus) => { clearTimeout(timer); timer = setTimeout(() => go(here(change), true), focus ? 0 : TYPING_MS); };
}
let refine = () => {};
function here(change) {
  const now = wanted(), {query, project, archive} = {...now, query: $("q").value, project: typed ?? now.project, ...change};
  return address("search", query, {project, archive: archive ? "1" : ""});
}

async function load(show = draw, limit = undefined) {
  const now = wanted(), turn = ++Q.asked, query = now.query.trim();
  if (!query) {
    Object.assign(Q, {for: JSON.stringify(now), results: null, error: null});
    draw();
  }
  const said = await read("/api/search", {query, project: now.project.trim() || null, archive: now.archive}, limit), was = Q.error;
  if (turn !== Q.asked) return;
  beside("search", said, longer => load(drawSoon, longer), () => turn === Q.asked && S.route.name === "search");
  Q.projects = said.projects ?? Q.projects;
  if (!query) return show();
  Object.assign(Q, {for: JSON.stringify(now), results: said.results ?? [], more: !!said.more, error: said.error ?? null});
  if (!limit || Q.error !== was) say(Q.error ? "The search failed." : found());
  show();
}
function enter(_, fresh) {
  if (fresh) count("search");
  if ($("q") !== document.activeElement || $("q").value.trim() !== S.route.arg.trim()) $("q").value = S.route.arg;
  load();
}
/* What was typed a moment ago may not bring the search back, and neither
   its count nor a late answer may be said on the next view. */
export function leave() {
  clearTimeout(timer);
  typed = null;
  Q.asked++;
  say("");
}
const found = () => Q.results.length ? `${plural(Q.results.length, "result")}${Q.more ? ", and more" : ""}` : "Nothing found";

const KINDS = {note: "Note", memory: "Memory", log: "Log"};
/* A snippet's text as words: no link brackets, bold marks, backticks or table pipes (F8). */
const snippetText = text => plain(text).replace(/\*\*|\[\[|\]\]/g, "").replace(/\s*\|\s*/g, " · ").replace(/^ · | · $/g, " ");
/* A result opens where its line is, the words marked; a Log line opens its
   day, as a note when the account may read it, else in the whole log. */
function opening(hit, query) {
  const line = hit.line.map(([text]) => text).join("");
  if (hit.kind === "log") return hit.path ? address("note", hit.path, {find: query, line}) : address("log", "", {day: hit.date, find: query});
  if (hit.kind === "memory" && !/\.md$/i.test(hit.path)) return address("memories", "", {open: hit.path});
  return hit.path ? address("note", hit.path, {find: query, line}) : null;
}
function result(hit) {
  const isLog = hit.kind === "log", name = isLog ? shortDay(hit.date) : hit.title, to = opening(hit, S.route.arg.trim());
  return h("li", {class: "hit"}, h("p", {}, to ? h("a", {href: to, "data-k": `hit ${hit.kind} ${hit.path} ${hit.date ?? ""} ${hit.line[0]?.[0] ?? ""}`}, name) : h("b", {}, name),
    " ", h("span", {class: "kind mono small muted"}, KINDS[hit.kind] ?? hit.kind), h("span", {class: "small muted"}, " ",
      isLog ? hit.where : hit.kind === "memory" ? placeName(/\.md$/i.test(hit.path) ? "vault" : hit.where) : folderName(hit.where))),
    h("p", {class: "small snippet"}, hit.line.map(([text, isHit]) => isHit ? h("mark", {}, text) : snippetText(text))));
}
const links = () => [...document.querySelectorAll(".hit a")];
/* The arrows walk over the results and back up into the box. */
function step(from, by) {
  const all = links(), to = from ? all.indexOf(from) + by : 0;
  const target = to < 0 ? $("q") : all[to];
  target?.focus();
  return !!target;
}
function filters({project, archive}) {
  const name = h("input", {type: "text", "data-k": "only project", list: "projects-known", placeholder: "All projects", autocomplete: "off",
    oninput: event => { typed = event.target.value; refine({project: typed}); }});
  name.value = typed ?? project;
  const box = h("input", {type: "checkbox", "data-k": "archive", onchange: event => refine({archive: event.target.checked}, true)});
  box.checked = archive;
  return h("div", {class: "filters small"}, h("label", {}, "Project ", name), h("datalist", {id: "projects-known"}, Q.projects.map(value => h("option", {value}))),
    h("label", {}, box, " Include archive"));
}
function view() {
  const now = wanted(), current = Q.for === JSON.stringify(now);
  if (typed === now.project) typed = null;
  return [title("Search"), filters(now), !now.query.trim() ? h("p", {class: "muted"}, "Type a word from a note, a memory or a Log line.")
    : Q.error && current ? failed("The search failed.", `${Q.error}.`, () => load())
    : !Q.results ? muted("Searching…")
    : [h("p", {class: "small muted"}, current ? `${found()}${Q.results.length ? "" : `${now.project ? ` in ${now.project}` : ""}. ${now.archive ? "" : "The archive isn't searched."}`}` : "Searching…"),
      h("ol", {class: "bare", onkeydown: event => {
        const by = {ArrowDown: 1, ArrowUp: -1}[event.key];
        if (by && step(event.target, by)) event.preventDefault();
      }}, Q.results.map(result)),
      Q.more && current ? muted("There are more. Another word narrows it down.") : null]];
}
export default {load: () => load(drawSoon), view, enter, ready: () => !!Q.results || !!Q.error || !wanted().query.trim(), title: () => S.route.arg.trim() ? `${S.route.arg.trim()}, search` : "Search"};
