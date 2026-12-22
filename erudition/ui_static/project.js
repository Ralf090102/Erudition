/* A project's view (D9), its note's path in the address: the facts (Why,
   State, Decisions), the work (what waits on you, Objectives, Threads),
   Activity at full height, and Links under the first two. It draws
   `/api/project` and holds no vault logic; the only things it changes are an
   objective's tick and a new objective, through `/api/objectives`, the route
   of every other view. The note itself stays one click away, in the note
   reader. */

import {S, $, address, draw, drawSoon, passFocus} from "./state.js";
import {h, btn, muted, bad, cut, limited, failed} from "./dom.js";
import {plain, plural, shortDay, stem, dayOf, unique} from "./format.js";
import {call} from "./server.js";
import {notify} from "./toasts.js";
import {threadCard} from "./ridge.js";
import {asked, openInT3} from "./waiting.js";
import {needItem, draftItem, isHandled, listing} from "./drafts.js";
import {homeDoc} from "./rail.js";
import {adder, feed} from "./objectives.js";
import {KINDS as LINK_KINDS, graph, legend, nameOf} from "./graph.js";

const DONE_SHOWN = 3, DECISIONS_SHOWN = 3, PAGE = 20;
const CHANGED = "This changed meanwhile, so it wasn't saved. The list is read again.";
const KINDS = {question: "A thread stopped to ask", error: "Couldn't read", check: "Check failed", access: "Access change",
  blocked: "Blocked", machine: "Machine quiet", draft: "Draft Log line"};
const WEB = /^https?:\/\//i;

/* `docs` and `failures` by path; `earlier`, the Activity pages after the
   first that were opened; `ticking`, the ticks sent and not yet read back;
   `linksAs`, "graph" or "list" once a person picked one for the Links. */
const P = {asked: 0, docs: new Map(), failures: new Map(), earlier: new Map(), ticking: new Map(), told: null, linksAs: new Map()};
const pathOf = route => route.arg;
/* The server's error as the end of a sentence, with one full stop. */
const sentence = error => `${String(error).replace(/\.$/, "")}.`;
const shown = route => P.docs.get(pathOf(route));

/* --- reading --- */

/* A list read while a tick was on its way is older than the tick: it is
   dropped, and the tick reads the list again when it is answered. */
export async function load(route = S.route) {
  if (route.name !== "project") return;
  const path = pathOf(route), turn = ++P.asked, from = S.changes;
  const said = await call("/api/project", {path});
  const goals = said.objectives ? await call("/api/objectives", {path}) : null;
  if (turn !== P.asked || from !== S.changes) return;
  if (said.error) {
    P.failures.set(path, said);
    if (said.status === 404 || said.status === 400) P.docs.delete(path);
  } else {
    const before = P.docs.get(path);
    P.docs.set(path, said);
    if (goals && !goals.error) feed(path, goals, from);
    P.failures.delete(path);
    P.ticking.delete(path);
    if (before && !sameActivity(before.activity, said.activity)) reread(path, said);
  }
  drawSoon();
}
const sameActivity = (one, other) => one.total === other.total && JSON.stringify(one.items) === JSON.stringify(other.items);
/* A new line on top moves every later line down a page: the earlier pages
   already open are read again, so none is lost or shown twice. */
async function reread(path, doc) {
  const kept = P.earlier.get(path);
  if (!kept?.page) return;
  const pages = kept.page, items = [];
  Object.assign(kept, {asking: true, error: null});
  for (let page = 1; page <= pages; page++) {
    const said = await call("/api/project", {path, page});
    if (P.earlier.get(path) !== kept || doc !== P.docs.get(path)) return;
    if (said.error) {
      Object.assign(kept, {items, page: page - 1, asking: false, error: said.error});
      drawSoon();
      return;
    }
    items.push(...said.activity.items);
  }
  Object.assign(kept, {items, page: pages, asking: false});
  drawSoon();
}
export function enter(route) {
  P.earlier.delete(pathOf(route));
  P.told = null;
  load(route);
}
async function earlier(path, doc) {
  const kept = P.earlier.get(path) ?? {items: [], page: 0, asking: false, error: null};
  if (kept.asking) return;
  P.earlier.set(path, Object.assign(kept, {asking: true, error: null}));
  draw();
  const said = await call("/api/project", {path, page: kept.page + 1});
  kept.asking = false;
  if (P.earlier.get(path) !== kept) return;
  if (said.error) kept.error = said.error;
  else Object.assign(kept, {items: [...kept.items, ...said.activity.items], page: kept.page + 1});
  if (doc === P.docs.get(path)) drawSoon();
}
addEventListener("home-changed", () => { if (S.route.name === "project") load(); });

/* --- ticking --- */

async function tick(path, item, done) {
  const ticks = P.ticking.get(path) ?? new Map();
  P.ticking.set(path, ticks.set(item.line, done));
  P.told = null;
  S.changes++;
  draw();
  const said = await call("/api/objectives", {path, request: {do: done ? "tick" : "untick", line: item.line}});
  S.changes++;
  ticks.delete(item.line);
  if (said.state === "done") {
    ticks.set(said.line, done);
    passFocus(`objective ${item.key}`, item.key);
    notify(done ? "Ticked." : "Unticked.", "Undo", () => tick(path, {...item, line: said.line}, !done));
  } else {
    P.told = {path, text: said.state === "changed" ? CHANGED
      : `Not saved: ${(said.error ?? said.warnings?.[0] ?? said.state ?? "no answer").replace(/\.$/, "")}.`};
  }
  draw();
  await load();
}

/* --- drawing --- */

const today = () => dayOf(new Date());
/* "14:22" today, "Today" for a day without a time, else "10 Mar". */
function when(at) {
  if (!at) return "";
  const day = at.slice(0, 10), clock = at.length > 10 ? at.slice(11, 16) : null;
  return day === today() ? clock ?? "Today" : shortDay(day);
}
const head = (name, ...aside) => h("div", {class: "head"}, h("h2", {class: "section-label"}, name), h("div", {class: "aside"}, aside));
const noteAt = (path, heading) => address("note", path, heading ? {at: heading} : {});
const openNote = path => h("a", {class: "mono muted", href: noteAt(path), "data-k": `open note ${path}`}, "Open the note");

/* Why or State: the first paragraph, folded to one line when narrow, and
   the way to the rest of the section in the note. */
function fact(path, name, part, ...aside) {
  return h("section", {class: "fact", "aria-label": name}, head(name, ...aside),
    cut(`${name} ${path}`, "fact-text", plain(part.text)),
    part.more ? h("p", {class: "small"}, h("a", {href: noteAt(path, name), "data-k": `rest ${name} ${path}`}, `The rest of ${name} in the note`)) : null);
}
function decisions(path, given) {
  const key = `decisions ${path}`, open = S.open.has(key), list = open ? given.all : given.items;
  const toggle = given.total > DECISIONS_SHOWN ? h("button", {type: "button", class: "head-link mono", "data-k": key, "aria-expanded": String(open),
    onclick: () => { open ? S.open.delete(key) : S.open.add(key); draw(); }}, open ? "Close" : `All ${given.total}`) : null;
  return h("section", {class: "fact", "aria-label": "Decisions"}, head("Decisions", toggle),
    list.length ? h("ol", {class: "decisions"}, list.map(item => h("li", {},
      h("p", {}, plain(item.decision ?? item.line)),
      item.why || item.beat ? h("p", {class: "small muted"}, [item.why, item.beat ? `Beat: ${item.beat}` : null].filter(Boolean).map(plain).join(" ")) : null)))
      : muted("None recorded yet."));
}
/* "Open the note" sits on the first block there is. */
function facts(doc) {
  const {path} = doc, changed = doc.state?.changed;
  const parts = [doc.why ? fact(path, "Why", doc.why) : null,
    doc.state ? fact(path, "State", doc.state, changed ? h("span", {class: "mono muted"}, `Updated ${changed === today() ? "today" : shortDay(changed)}`) : null) : null,
    doc.decisions ? decisions(path, doc.decisions) : null].filter(Boolean);
  if (parts.length) parts[0].querySelector(".head .aside").prepend(openNote(path));
  else parts.push(h("p", {}, openNote(path)));
  return h("div", {class: "facts"}, parts);
}

/* --- the work: what waits, the objectives, the threads --- */

function waitingCard(doc) {
  const items = doc.waiting?.items?.filter(item => item.kind !== "draft" || !isHandled(item.id)) ?? [];
  if (!items.length) return null;
  const [first] = items, more = items.length - 1 + Math.max(0, (doc.waiting.total ?? 0) - doc.waiting.items.length);
  const label = h("p", {class: first.kind === "question" ? "kind mono accent" : "kind mono muted"}, h("span", {class: "n muted"}, "01"), `\u00a0\u00b7 ${KINDS[first.kind] ?? first.kind}`);
  if (first.kind === "draft") listing([first]);
  const body = first.kind === "question" ? h("div", {class: "item question"}, label, h("p", {class: "card-title"}, asked(first)), openInT3(first, true))
    : first.kind === "draft" ? draftItem(first, false, label) : needItem(first, homeDoc() ?? {}, label);
  return h("article", {class: "first-wait", "aria-label": "Waiting on you"}, body,
    more ? h("p", {class: "small"}, h("a", {href: address("waiting", "", {project: doc.name}), "data-k": `waiting ${doc.path}`}, `and ${more} more`)) : null);
}
function objectives(doc) {
  const list = doc.objectives, path = doc.path, control = list ? adder(path, load) : null;
  if (!list || !list.items.length) {
    return h("section", {class: "goals", "aria-label": "Objectives"}, head("Objectives"), h("p", {class: "muted"}, "No objectives yet."),
      control ?? muted("Add one to the note as a line such as \u201c- [ ] Write the menu\u201d under ", h("code", {}, "## Objectives"), ". ", openNote(path)));
  }
  const ticks = P.ticking.get(path) ?? new Map(), keys = unique(list.items.map(item => item.text));
  const items = list.items.map((item, at) => ({...item, key: `${path} ${keys[at]}`, done: ticks.get(item.line) ?? item.done}));
  const next = items.find(item => !item.done && !item.in_thread);
  const open = items.filter(item => !item.done), done = items.filter(item => item.done);
  const [doneShown, more] = limited(`done ${path}`, done, DONE_SHOWN);
  const share = list.total ? Math.round(list.done / list.total * 100) : 0;
  const bar = h("div", {class: "progress", "aria-hidden": "true"}, h("b", {}));
  bar.firstChild.style.width = `${share}%`;
  return h("section", {class: "goals", "aria-label": "Objectives"}, head("Objectives", h("span", {class: "mono muted"}, `${list.done} of ${list.total}`)), bar,
    list.writable ? null : muted("This account may read this note but not change it, so its objectives can't be ticked here."),
    h("ul", {class: "goal-list"}, [...open, ...doneShown].map(item => goal(path, item, list.writable, item === next))), more, control && h("div", {class: "add"}, control),
    P.told?.path === path ? h("p", {class: "bad small", role: "status"}, P.told.text) : null);
}
function goal(path, item, writable, isNext) {
  const box = h("input", {type: "checkbox", "data-k": `objective ${item.key}`, disabled: !writable,
    onchange: event => tick(path, item, event.target.checked)});
  box.checked = item.done;
  const state = item.done ? (item.done_on ? when(item.done_on) : "Done") : item.in_thread ? "In a thread now" : isNext ? "Next" : null;
  return h("li", {class: `objective in${Math.min(item.depth, 3)}${item.done ? " done" : ""}`},
    h("label", {}, box, h("span", {}, plain(item.text))), state ? h("p", {class: "mono muted"}, state) : null);
}
const STATES = [["working", "working"], ["waiting", "waiting"], ["idle", "idle"]];
function threads(doc) {
  const rows = doc.threads ?? [];
  const said = STATES.map(([state, word]) => [rows.filter(row => row.state === state).length, word]).filter(([n]) => n).map(([n, word]) => `${n} ${word}`);
  return h("section", {class: "threads", "aria-label": "Threads"}, head("Threads", said.length ? h("span", {class: "mono muted"}, said.join(" \u00b7 ")) : null),
    rows.length ? h("div", {class: "cards"}, rows.map(row => threadCard(row))) : h("p", {class: "muted"}, "No thread is working on this."));
}

/* --- Activity and Links --- */

const LINE = {tick: text => `Ticked \u201c${text}\u201d`, decision: text => `Decided: ${text}`};
function activity(doc) {
  const kept = P.earlier.get(doc.path), all = [...doc.activity.items, ...(kept?.items ?? [])];
  const left = Math.max(0, doc.activity.total - all.length);
  return h("section", {class: "activity", "aria-label": "Activity"}, head("Activity", doc.activity.total ? h("span", {class: "mono muted"}, `${doc.activity.total} in all`) : null),
    all.length ? h("ol", {class: "timeline"}, all.map(item => h("li", {}, h("span", {class: "at mono muted"}, when(item.at)),
      h("div", {}, h("p", {}, (LINE[item.kind] ?? plain)(plain(item.text))), item.outcome ? h("p", {class: "small muted"}, plain(item.outcome)) : null))))
      : h("p", {class: "muted"}, "Nothing has happened here yet."),
    kept?.error ? bad(`The earlier lines couldn't be read: ${sentence(kept.error)}`) : null,
    left ? h("p", {class: "earlier"}, btn(kept?.asking ? "Reading\u2026" : `${left} earlier`, () => earlier(doc.path, doc), `earlier ${doc.path}`, "text mono")) : null);
}
function linkTo(node, nodes) {
  const name = nameOf(node, nodes);
  if (node.kind === "web") return WEB.test(node.path) ? h("a", {href: node.path, target: "_blank", rel: "noreferrer", "data-k": `link ${node.path}`}, `${name} \u2197`) : name;
  return h("a", {href: address(node.kind === "project" ? "project" : "note", node.path), "data-k": `link ${node.path}`}, name);
}
/* The graph, and the list by kind behind "As a list"; under 560 px the list
   first and the graph behind "As a graph" (project.css picks while no one
   has). Both hold the same nodes. */
function links(doc) {
  const given = doc.links, path = doc.path;
  if (!given?.total) return null;
  const as = (mode, word, part) => h("button", {type: "button", class: `head-link mono ${part}`, "data-k": `links as ${mode} ${path}`,
    onclick: () => { P.linksAs.set(path, mode); S.focus = `links as ${mode === "list" ? "graph" : "list"} ${path}`; draw(); }}, word);
  const groups = LINK_KINDS.map(([kind, name]) => [name, given.nodes.filter(node => node.kind === kind)]).filter(([, nodes]) => nodes.length);
  return h("section", {class: "links", "aria-label": "Links", "data-show": P.linksAs.get(path) ?? "either"},
    head("Links", h("div", {class: "graph-part"}, legend(given)), h("span", {class: "mono muted"}, plural(given.total, "note")),
      as("list", "As a list", "graph-part"), as("graph", "As a graph", "list-part")),
    h("div", {class: "graph-part"}, graph(given, {title: doc.title, key: path}), given.more ? muted(`${given.more} more not shown`) : null),
    h("div", {class: "list-part"}, h("div", {class: "link-groups"}, groups.map(([name, nodes]) => h("div", {}, h("h3", {class: "mono muted"}, name),
      h("ul", {class: "bare"}, nodes.map(node => h("li", {}, linkTo(node, given.nodes))))))),
    given.more ? muted(`and ${given.more} more`) : null));
}

/* --- the view --- */

function nothingHere() {
  return [h("p", {}, "Nothing is at this address: it may be mistyped, or from another version of Erudition."),
    h("p", {}, h("a", {href: address("home"), "data-k": "unknown home"}, "Home"))];
}
export function view(el, route) {
  const path = pathOf(route), doc = shown(route), failure = P.failures.get(path);
  $("page").style.setProperty("--project-tile", doc ? JSON.stringify(doc.letter || "?") : "none");
  if (!doc) {
    el.append(...[failure?.status === 404 ? nothingHere()
      : failure?.status === 400 ? [h("p", {}, `This note isn't a project: ${sentence(failure.error)}`), h("p", {}, h("a", {href: address("note", path), "data-k": `open note ${path}`}, "Open it as a note"))]
        : failure ? failed("This project couldn't be loaded.", `${sentence(failure.error)}`, () => load(route)) : muted("Loading")].flat());
    return;
  }
  el.append(h("div", {class: "project"}, failure ? bad(`Not up to date: ${sentence(failure.error)}`) : null,
    h("div", {class: "project-grid"}, facts(doc),
      h("div", {class: "work"}, waitingCard(doc), objectives(doc), threads(doc)),
      activity(doc), links(doc))));
}
export const ready = route => P.docs.has(pathOf(route)) || P.failures.has(pathOf(route));
const missing = route => !shown(route) && P.failures.get(pathOf(route))?.status === 404;
export function title(route) {
  return missing(route) ? "No such page" : `${shown(route)?.title ?? stem(pathOf(route))}, project`;
}
export function band(route) {
  const doc = shown(route), home = [["Home", address("home")]];
  if (!doc) return missing(route) ? {back: home, name: "No such page"} : {back: home, place: "Project", name: stem(pathOf(route))};
  const {counts} = doc, handled = (doc.waiting?.items ?? []).filter(item => item.kind === "draft" && isHandled(item.id)).length;
  const waiting = Math.max(0, (counts.waiting ?? 0) - handled);
  return {back: home, place: "Project", name: doc.title, counts: [
    {label: "Done", said: "Objectives done", value: counts.objectives_total ? `${counts.objectives_done} of ${counts.objectives_total}` : "None"},
    {label: "Waiting", said: "Waiting on you", value: waiting, accent: waiting > 0},
    {label: "Threads", value: counts.threads},
    {label: "Touched", said: "Last touched", value: counts.last_touched ? when(counts.last_touched) : "Never"}]};
}
