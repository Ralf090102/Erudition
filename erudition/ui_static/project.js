/* A project's view (D9), its note's path in the address: the facts (Why,
   State, Decisions), the work (what waits on you, Objectives, Threads, the
   Roadmap, Inputs), Activity at full height, and Links under the first two.
   It draws `/api/project`, `/api/roadmap` and `/api/inputs` and holds no
   vault logic; the only things it changes are an
   objective's tick and a new objective, through `/api/objectives`, the route
   of every other view. The note itself stays one click away, in the note
   reader. */

import {S, $, address, draw, drawSoon, edits, here, passFocus} from "./state.js";
import {h, btn, muted, bad, cut, fold, limited, failed, failure} from "./dom.js";
import {plain, few, plural, shortDay, stem, dayOf, tokens, unique} from "./format.js";
import {call, read} from "./server.js";
import {beside, isLacking, loading} from "./live.js";
import {notify} from "./toasts.js";
import {asOf, foldOthers, threadCards} from "./groups.js";
import {asked, openInT3} from "./waiting.js";
import {needItem, draftItem, editsWithout, isEdited, isHandled, listing} from "./drafts.js";
import {homeDoc} from "./rail.js";
import {adder, lineOf, mayAdd, unsaved} from "./objectives.js";
import {KINDS as LINK_KINDS, graph, legend, nameOf} from "./graph.js";

const DONE_SHOWN = 3, DECISIONS_SHOWN = 3, PAGE = 20, TICKETS_SHOWN = 12, AMENDMENTS_SHOWN = 8, EVIDENCE_CHARS = 160, READING_MS = 2_000, OLD_MS = 60_000, FEW = 3;
const CHANGED = "This changed meanwhile, so it wasn't saved.";
const KINDS = {question: "A thread stopped to ask", error: "Couldn't read", check: "Check failed", access: "Access change",
  blocked: "Blocked", machine: "Machine quiet", draft: "Draft Log line"};
const WEB = /^https?:\/\//i;

/* `docs` and `failures`, by path; `askedAt`, when each document was asked
   for (groups.js); `host`, the machine the cards were drawn
   for; `earlier`, the Activity pages after the first that were opened;
   `ticking`, by each line that an objective had meanwhile, the ticks sent and
   not yet read back, `{done, isHeard, text, depth}`, and `undrawn`, those read
   back in a list that isn't drawn yet; `stood`, by the key of an objective
   that was ticked here, its place then, `{at, isBelow}`, below being among
   the done ones; `roadmaps` and `inputs`,
   each `{asked, given, error}`, `given` undefined until answered;
   `decisions`, every one of a project whose list was opened, `{items, error,
   isAsking}`, `items` null until answered; `linksAs`, "graph" or "list" once
   a person picked one for the Links; `goals`, the objectives as they were
   drawn last, since a box that keeps the focus may be from an older drawing;
   `drafts`, by path, the ids of the drafts that waited on the project so far;
   `card`, what its card shows, and `isKept`, whether that is no longer the
   first thing. */
const P = {docs: new Map(), askedAt: new Map(), failures: new Map(), earlier: new Map(), ticking: new Map(), undrawn: new Map(), stood: new Map(), roadmaps: new Map(), inputs: new Map(), decisions: new Map(), told: null, linksAs: new Map(), host: null, goals: [], drafts: new Map(), card: null, isKept: false};
const pathOf = route => route.arg;
const isShown = path => !S.out && S.route.name === "project" && pathOf(S.route) === path;
/* The server's error as the end of a sentence, with one full stop. */
const sentence = error => `${String(error).replace(/\.$/, "")}.`;
const shown = route => P.docs.get(pathOf(route));

/* --- reading --- */

/* A list read while a tick was on its way is older than the tick: it is
   dropped, and the tick reads the list again when it is answered. */
export const load = (route = S.route) => bring(route);
async function bring(route, limit = undefined) {
  if (route.name !== "project") return;
  const path = pathOf(route), from = S.changes, at = asOf();
  const said = await loading(topicOf(path), read("/api/project", {path}, limit));
  if (from !== S.changes || !said) return;
  if (said.error) {
    P.failures.set(path, said);
    if (said.status === 404 || said.status === 400) P.docs.delete(path);
  } else {
    const before = P.docs.get(path);
    P.docs.set(path, said);
    P.askedAt.set(path, at);
    if (said.objectives) mayAdd(path, said.objectives);
    P.failures.delete(path);
    readBack(path, said.objectives?.items ?? []);
    if (before && !sameActivity(before.activity, said.activity)) reread(path, said);
    if (S.open.has(decisionsKey(path))) readDecisions(path);
  }
  drawSoon();
}
const topicOf = path => `project:${path}`;
/* An address without a path names no project to ask about. */
export const follows = route => !pathOf(route) ? [] : [{name: topicOf(pathOf(route)), held: () => shown(route), load: limit => bring(route, limit), lost: () => {
  P.failures.set(pathOf(route), {error: "This note isn't there any more", status: 404});
  P.docs.delete(pathOf(route));
  drawSoon();
}}];
const sameActivity = (one, other) => one.stamp === other.stamp;
/* A new line on top moves every later line down a page: the earlier pages
   already open are read again, so none is lost or shown twice. */
async function reread(path, doc) {
  const kept = P.earlier.get(path);
  if (!kept?.page) return;
  const pages = kept.page, items = [];
  Object.assign(kept, {asking: true, error: null});
  for (let page = 1; page <= pages; page++) {
    const said = await read("/api/project", {path, page});
    if (P.earlier.get(path) !== kept || doc !== P.docs.get(path)) return;
    if (said.error) {
      Object.assign(kept, {items, page: page - 1, asking: false, error: said.error});
      earlierAgain(path, kept, said);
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
  P.stood.clear();
  foldOthers();
  if (!S.open.has(decisionsKey(pathOf(route)))) P.decisions.delete(pathOf(route));
  load(route);
  readRoadmap(pathOf(route));
  readInputs(pathOf(route));
}
/* Asked when the view is entered, and once a minute while it is open: it is
   large, and changes with a commit. A version being built starts open, once. */
async function readRoadmap(path, limit = undefined) {
  const kept = P.roadmaps.get(path) ?? {asked: 0, given: undefined, error: null}, turn = ++kept.asked, before = JSON.stringify([kept.given, kept.error]);
  P.roadmaps.set(path, kept);
  const said = await read("/api/roadmap", {path}, limit);
  if (turn !== kept.asked) return;
  beside(`roadmap ${path}`, said, longer => readRoadmap(path, longer), () => isShown(path), OLD_MS);
  kept.error = said.error ?? null;
  if (!said.error) {
    const were = new Set((kept.given?.versions ?? []).filter(version => version.open).map(version => version.name));
    for (const {name, open} of said.roadmap?.versions ?? []) if (open && !were.has(name)) S.open.add(versionKey(path, name));
    kept.given = said.roadmap;
  }
  if (JSON.stringify([kept.given, kept.error]) !== before) drawSoon();
}
/* As the roadmap, and sooner while the server still reads the project's
   sessions. What is listed stays until there is an answer, and a refusal is one. */
async function readInputs(path, limit = undefined) {
  const kept = P.inputs.get(path) ?? {asked: 0, given: undefined, error: null}, turn = ++kept.asked, before = JSON.stringify([kept.given, kept.error]);
  P.inputs.set(path, kept);
  const said = await read("/api/inputs", {path}, limit);
  if (turn !== kept.asked) return;
  kept.error = said.error ?? null;
  if (!isLacking(said)) kept.given = said.inputs;
  beside(`inputs ${path}`, said, longer => readInputs(path, longer), () => isShown(path), kept.given?.state === "reading" ? READING_MS : OLD_MS);
  if (JSON.stringify([kept.given, kept.error]) !== before) drawSoon();
}
/* The project brings its newest decisions; the others are asked for when a
   person opens the list, and again with each project that comes while it is
   open. What is listed stays until the answer is there, also when that is
   a refusal. Each question has an entry of its own in `P`: an answer that
   comes after the list was closed, or asked for again, finds another there. */
const decisionsKey = path => `decisions ${path}`;
function toggleDecisions(path) {
  const kept = P.decisions.get(path);
  if (kept?.isAsking && !kept.items) return;
  if (S.open.delete(decisionsKey(path))) {
    P.decisions.delete(path);
    draw();
  } else {
    S.open.add(decisionsKey(path));
    readDecisions(path);
    draw();
  }
}
async function readDecisions(path, limit = undefined) {
  const {items = null, error = null} = P.decisions.get(path) ?? {}, asked = {items, error: items || limit ? error : null, isAsking: !limit};
  P.decisions.set(path, asked);
  const said = await read("/api/decisions", {path}, limit);
  if (P.decisions.get(path) !== asked) return;
  const now = {items: said.error ? items : said.items, error: said.error ?? null, isAsking: false};
  P.decisions.set(path, now);
  if (now.items) S.open.add(decisionsKey(path));
  else S.open.delete(decisionsKey(path));
  beside(`decisions ${path}`, said, longer => readDecisions(path, longer), () => isShown(path) && P.decisions.get(path) === now);
  drawSoon();
}
const versionKey = (path, name) => `roadmap ${path} ${name}`;
async function earlier(path, limit = undefined) {
  const doc = P.docs.get(path), kept = P.earlier.get(path) ?? {items: [], page: 0, asking: false, error: null};
  if (kept.asking) return;
  P.earlier.set(path, Object.assign(kept, {asking: true, error: null}));
  if (!limit) draw();
  const said = await read("/api/project", {path, page: kept.page + 1}, limit);
  kept.asking = false;
  if (P.earlier.get(path) !== kept) return;
  earlierAgain(path, kept, said);
  if (said.error) kept.error = said.error;
  else Object.assign(kept, {items: [...kept.items, ...said.activity.items], page: kept.page + 1});
  drawSoon();
  const now = P.docs.get(path);
  if (now && !sameActivity(doc.activity, now.activity)) reread(path, now);
}
const earlierAgain = (path, kept, said) => beside(`earlier ${path}`, said, longer => earlier(path, longer), () => isShown(path) && P.earlier.get(path) === kept);
addEventListener("home-changed", () => { if (S.route.name === "project" && P.host !== hostNow()) drawSoon(); });
const hostNow = () => homeDoc()?.host ?? null;

/* --- ticking --- */

const ticksOf = path => P.ticking.get(path) ?? P.ticking.set(path, new Map()).get(path);
/* A tick stands until the list that is read after its own answer. The one
   that is read before may hold it already, on a line that isn't known yet. */
function readBack(path, items) {
  const ticks = ticksOf(path), lines = new Set(items.map(lineOf)), undrawn = P.undrawn.get(path) ?? new Map();
  for (const [line, own] of [...ticks]) {
    const now = own.isHeard || lines.has(line) ? null : items.find(item => item.text === own.text && item.depth === own.depth && item.done === own.done);
    if (own.isHeard) undrawn.set(line, own);
    if (own.isHeard) ticks.delete(line);
    if (now) ticks.set(lineOf(now), own);
  }
  P.undrawn.set(path, undrawn);
}

/* Until the list is read again and drawn, which waits for a button that is
   down, a box shows its tick and takes no other: that one would name the line
   as it was before. Until the view is left it stays where it was: the second
   press of a double click would tick what came into its place. */
const isBelow = item => P.stood.get(item.key)?.isBelow ?? item.done;
/* The note's order, but for those that were ticked here. */
function inPlace(items) {
  const [kept, others] = [true, false].map(is => items.filter(item => P.stood.has(item.key) === is));
  for (const item of kept.sort((one, other) => P.stood.get(one.key).at - P.stood.get(other.key).at)) others.splice(P.stood.get(item.key).at, 0, item);
  return others;
}

async function tick(path, item, done) {
  const ticks = ticksOf(path), own = {done, isHeard: false, text: item.text, depth: item.depth}, before = ticks.get(item.line);
  for (const [line, other] of ticks) if (other === before) ticks.set(line, own);
  ticks.set(item.line, own);
  if (!P.stood.has(item.key)) P.stood.set(item.key, {at: P.goals.findIndex(one => one.key === item.key), isBelow: !done});
  P.told = null;
  S.changes++;
  draw();
  const said = await call("/api/objectives", {path, request: {do: done ? "tick" : "untick", line: item.line}});
  S.changes++;
  if (said.state === "done") {
    own.isHeard = true;
    ticks.set(said.line, own);
    passFocus(`objective ${item.key}`, item.key);
    notify(done ? "Ticked." : "Unticked.", "Undo", () => tick(path, {...item, line: said.line}, !done));
  } else {
    for (const [line, other] of ticks) if (other === own) ticks.delete(line);
    const why = said.state === "changed" ? CHANGED : failure("Not saved", said, said.error ?? said.warnings?.[0] ?? said.state ?? "no answer");
    P.told = {path, text: why === CHANGED ? `${why} The list is read again.` : why};
    if (!isShown(path)) notify(`${few(item.text)}: ${why}`);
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
/* A part that couldn't be read, told to a screen reader as other views tell
   theirs, and the way to ask for it again. */
const unread = (part, error, again, key) => [h("p", {class: "bad small", role: "alert"}, `The ${part} couldn't be read: ${sentence(error)}`),
  again ? h("p", {}, btn("Try again", again, key)) : null];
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
  const {isAsking, items, error} = P.decisions.get(path) ?? {}, isMore = given.total > DECISIONS_SHOWN, list = isMore && items || given.items;
  const toggle = isMore ? h("button", {type: "button", class: "head-link mono", "data-k": decisionsKey(path), "aria-expanded": String(!!items),
    onclick: () => toggleDecisions(path)}, items ? "Close" : isAsking ? "Loading" : `All ${given.total}`) : null;
  return h("section", {class: "fact", "aria-label": "Decisions"}, head("Decisions", toggle),
    list.length ? h("ol", {class: "decisions"}, list.map(item => h("li", {},
      h("p", {}, plain(item.decision ?? item.line)),
      item.aside || item.why || item.beat ? h("p", {class: "small muted"}, [item.aside ? `(${item.aside})` : null, item.why, item.beat ? `Beat: ${item.beat}` : null].filter(Boolean).map(plain).join(" ")) : null)))
      : muted("None recorded yet."),
    error ? unread("decisions", error) : null);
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

/* The first thing that waits. A draft that is edited, or whatever a person
   stands on, keeps the card while it waits: their next press is for that. */
const cardOf = (path, item) => [path, item.kind, item.id ?? item.thread ?? item.title].join(" ");
const isOnCard = () => !!document.activeElement?.closest("#app .first-wait");
function firstOf(path, items) {
  const first = items.find(item => item.kind === "draft" && isEdited(item.id)) ?? (isOnCard() ? items.find(item => cardOf(path, item) === P.card) : null) ?? items[0];
  Object.assign(P, {card: cardOf(path, first), isKept: first !== items[0]});
  return first;
}
document.addEventListener("focusout", () => setTimeout(() => { if (S.route.name === "project" && P.isKept && !isOnCard()) drawSoon(); }));
/* What was typed for a draft of this project that waits no more. */
function editsGone(path, items) {
  const own = P.drafts.get(path) ?? new Set(), drafts = items.filter(item => item.kind === "draft");
  P.drafts.set(path, own);
  drafts.forEach(item => own.add(item.id));
  const others = [...edits.values()].filter(edit => edit.kind === "draft" && !own.has(edit.id));
  return editsWithout([...drafts, ...others], !items.some(item => item.kind === "error"));
}
function waitingCard(doc) {
  P.host = hostNow();
  const items = doc.waiting?.items?.filter(item => item.kind !== "draft" || !isHandled(item.id)) ?? [], gone = editsGone(doc.path, items);
  P.isKept = false;
  if (!items.length) return gone;
  const first = firstOf(doc.path, items), more = items.length - 1 + Math.max(0, (doc.waiting.total ?? 0) - doc.waiting.items.length);
  const label = h("p", {class: first.kind === "question" ? "kind mono accent" : "kind mono muted"}, h("span", {class: "n muted"}, "01"), `\u00a0\u00b7 ${KINDS[first.kind] ?? first.kind}`);
  if (first.kind === "draft") listing([first]);
  const body = first.kind === "question" ? h("div", {class: "item question"}, label, h("p", {class: "card-title"}, asked(first)), openInT3(first, true))
    : first.kind === "draft" ? draftItem(first, false, label) : needItem(first, homeDoc() ?? {}, label);
  return [gone, h("article", {class: "first-wait", "aria-label": "Waiting on you"}, body,
    more ? h("p", {class: "small"}, h("a", {href: address("waiting", "", {project: doc.name}), "data-k": `waiting ${doc.path}`}, `and ${more} more`)) : null)];
}
/* An objective comes with its text once and what its line holds around it. */
function objectives(doc) {
  const list = doc.objectives, path = doc.path, control = list ? adder(path, load) : null, lost = list ? [] : unsaved(path);
  const told = P.told?.path === path ? h("p", {class: "bad small", role: "status"}, P.told.text) : null;
  if (!list || !list.items.length) {
    return h("section", {class: "goals", "aria-label": "Objectives"}, head("Objectives"), h("p", {class: "muted"}, "No objectives yet."),
      control ?? (lost.length ? lost : muted("Add one to the note as a line such as \u201c- [ ] Write the menu\u201d under ", h("code", {}, "## Objectives"), ". ", openNote(path))), told);
  }
  const ticks = P.ticking.get(path) ?? new Map(), keys = unique(list.items.map(item => item.text));
  const items = inPlace(list.items.map((item, at) => {
    const line = lineOf(item);
    return {...item, line, key: `${path} ${keys[at]}`, done: ticks.get(line)?.done ?? item.done};
  }));
  P.goals = items;
  P.undrawn.delete(path);
  const next = items.find(item => !item.done && !item.in_thread);
  const open = items.filter(item => !isBelow(item)), done = items.filter(isBelow);
  const [doneShown, more] = limited(`done ${path}`, done, DONE_SHOWN, item => !item.done);
  return h("section", {class: "goals", "aria-label": "Objectives"}, head("Objectives", h("span", {class: "mono muted"}, `${list.total - list.done} open`)),
    list.writable ? null : muted("This account may read this note but not change it, so its objectives can't be ticked here."),
    h("ul", {class: "goal-list"}, [...open, ...doneShown].map(item => goal(path, item, list.writable, item === next))), more, control && h("div", {class: "add"}, control), told);
}
function goal(path, item, writable, isNext) {
  const now = () => P.goals.find(one => one.key === item.key) ?? item, isTicking = () => [P.ticking, P.undrawn].some(ticks => ticks.get(path)?.has(now().line));
  const box = h("input", {type: "checkbox", "data-k": `objective ${item.key}`, disabled: !writable, "aria-disabled": isTicking() ? "true" : null,
    onclick: event => { if (isTicking()) event.preventDefault(); }, onchange: event => tick(path, now(), event.target.checked)});
  box.checked = item.done;
  const state = item.done ? (item.done_on ? when(item.done_on) : "Done") : item.in_thread ? "In a thread now" : isNext ? "Next" : null;
  return h("li", {class: `objective in${Math.min(item.depth, 3)}${item.done ? " done" : ""}`},
    h("label", {}, box, h("span", {}, plain(item.text))), state ? h("p", {class: "mono muted"}, state) : null);
}
const STATES = [["working", "working"], ["waiting", "waiting"], ["idle", "idle"]];
function threads(doc, at) {
  const rows = doc.threads ?? [];
  const said = STATES.map(([state, word]) => [rows.filter(row => row.state === state).length, word]).filter(([n]) => n).map(([n, word]) => `${n} ${word}`);
  return h("section", {class: "threads", "aria-label": "Threads"}, head("Threads", said.length ? h("span", {class: "mono muted"}, said.join(" \u00b7 ")) : null),
    rows.length ? h("div", {class: "cards"}, threadCards(rows, doc.grouped ?? [], at)) : h("p", {class: "muted"}, "No thread is working on this."));
}

/* --- the roadmap --- */

/* The first `max` of a list, and the button that shows the rest. */
function first(key, list, max) {
  if (S.all.has(key) || list.length <= max) return [list, null];
  return [list.slice(0, max), h("p", {}, btn(`${list.length - max} more`, () => { S.all.add(key); draw(); }, `all ${key}`, "text mono"))];
}
function roadmap(path) {
  const {given, error} = P.roadmaps.get(path) ?? {};
  if (!given && !error) return null;
  const versions = given?.versions ?? [];
  return h("section", {class: "roadmap", "aria-label": "Roadmap"}, head("Roadmap", versions.length ? h("span", {class: "mono muted"}, plural(versions.length, "version")) : null),
    error ? unread("roadmap", error, () => readRoadmap(path), `roadmap again ${path}`) : null,
    given?.board_unread ? h("p", {class: "muted"}, "The board couldn't be read.") : null,
    versions.length ? h("ol", {class: "timeline untimed"}, versions.map(version => h("li", {class: /^building$/i.test(version.status) ? "now" : null}, aVersion(path, version))))
      : given && !given.board_unread ? h("p", {class: "muted"}, given.state === "missing" ? here("The repo isn't on this machine.") : "No roadmap yet.") : null);
}
function aVersion(path, version) {
  const key = versionKey(path, version.name), line = h("span", {class: "version"}, h("b", {}, version.name), " ", h("span", {class: "name"}, plain(version.title ?? "")), " ",
    version.unread ? h("span", {class: "small muted"}, "Couldn't be read") : h("span", {class: "mono muted"}, version.status));
  const [changes, more] = first(`amendments ${key}`, version.amendments, AMENDMENTS_SHOWN);
  const parts = [version.goal ? h("p", {}, plain(version.goal)) : null,
    version.build ? h("p", {class: "mono muted"}, `${version.build} build`) : null,
    version.waves.map(wave => tickets(key, wave)),
    version.skipped ? muted(`${plural(version.skipped, "row")} couldn't be read`) : null,
    changes.length ? h("div", {class: "amendments"}, h("h3", {class: "mono muted"}, "Amendments"), h("ul", {class: "bare"}, changes.map((change, at) => h("li", {}, cut(`amendment ${key} ${at}`, "small", plain(change))))), more) : null];
  return parts.flat().some(Boolean) ? fold(key, line, parts) : h("p", {}, line);
}
function tickets(key, {wave, tickets: all}) {
  const [shown, more] = first(`${key} ${wave}`, all, TICKETS_SHOWN);
  return h("div", {class: "tickets"}, wave == null ? null : h("h3", {class: "mono muted"}, `Wave ${wave}`), h("ul", {class: "bare"}, shown.map(ticket)), more);
}
function ticket({number, name, status, evidence, depends}) {
  const said = [...plain(evidence)], isCut = said.length > EVIDENCE_CHARS, state = /^done\b/i.test(status) || !depends ? status : `${status} \u00b7 after ${depends}`;
  return h("li", {}, h("p", {}, number ? [h("span", {class: "mono muted"}, number), " "] : null, plain(name), " ", h("span", {class: "mono muted"}, plain(state))),
    said.length ? h("p", {class: "evidence small muted", title: isCut ? said.join("") : null}, isCut ? `${said.slice(0, EVIDENCE_CHARS).join("").trimEnd()}\u2026` : said.join("")) : null);
}

/* --- the inputs --- */

/* Nothing is counted until every session was read: "never read" could still
   turn out wrong. A note that declares none has nothing to show by then. */
function inputs(path) {
  const {given, error} = P.inputs.get(path) ?? {}, isReady = given?.state === "ready";
  if (!error && (!given || !isReady && !given.inputs.length)) return null;
  const aside = given && (isReady ? `Last ${given.days} days, ${plural(given.sessions, "session")}` : `Reading sessions: ${given.done} of ${given.of}`);
  return h("section", {class: "inputs", "aria-label": "Inputs"}, head("Inputs", aside ? h("span", {class: "mono muted"}, aside) : null),
    error ? unread("inputs", error, () => readInputs(path), `inputs again ${path}`) : null,
    given ? [given.repo === "away" ? h("p", {class: "muted"}, here("The repo isn't on this machine.")) : null,
      given.inputs.length ? h("ul", {class: "bare declared"}, given.inputs.map((one, at) => anInput(one, given, `${path} ${at}`))) : h("p", {class: "muted"}, "This note declares no inputs."),
      isReady && given.undeclared.length ? h("div", {}, h("h3", {class: "mono muted"}, "Read often, not declared"),
        h("ul", {class: "bare undeclared"}, given.undeclared.map(one => h("li", {class: "file"}, named(one.path, one.name, `undeclared ${path}`), figure(`in ${plural(one.sessions, "session")}`), size(one)))),
        given.more ? h("p", {class: "mono muted"}, `${given.more} more`) : null) : null,
      muted("Reads by subagents are counted apart. A search in a file counts as reading it.")] : null);
}
function anInput(one, {state, sessions}, key) {
  const isReady = state === "ready", none = !isReady || one.matched ? null : sessions ? "no session matched" : "no session yet";
  return h("li", {}, h("p", {class: "file"}, h("b", {}, one.label), one.why ? h("span", {class: "small muted"}, plain(one.why)) : null, none ? figure(none) : null),
    one.targets.map((target, at) => h("p", {class: "file target"}, named(target.path, plain(target.said), `input ${key} ${at}`),
      target.missing ? figure(target.kind === "note" ? "no such note" : "not in the repo")
        : !isReady || !one.matched ? null
          : target.read || target.by_subagent || one.matched < FEW ? figure(readIn(target, one.matched)) : h("span", {}, "never read"), size(target))));
}
/* What only a subagent read never came into the session's own context. */
function readIn({read, by_subagent: alone}, matched) {
  const of = plural(matched, "matching session");
  if (!read && alone) return `read by a subagent alone in ${alone} of ${of}`;
  return `read in ${read} of ${of}${alone ? `, by a subagent alone in ${alone} more` : ""}`;
}
const named = (path, name, key) => path ? h("a", {href: noteAt(path), "data-k": `${key} ${path}`}, name) : h("span", {}, name);
const figure = words => h("span", {class: "mono muted"}, words);
const size = one => one.tokens == null ? null : h("span", {class: "size mono muted"}, `\u2248${tokens(one.tokens)} tokens`);

/* --- Activity and Links --- */

const LINE = {tick: text => `Ticked \u201c${text}\u201d`, decision: text => `Decided: ${text}`};
function activity(doc) {
  const kept = P.earlier.get(doc.path), all = [...doc.activity.items, ...(kept?.items ?? [])];
  const left = Math.max(0, doc.activity.total - all.length);
  return h("section", {class: "activity", "aria-label": "Activity"}, head("Activity", doc.activity.total ? h("span", {class: "mono muted"}, `${doc.activity.total} in all`) : null),
    all.length ? h("ol", {class: "timeline"}, all.map(item => h("li", {}, h("span", {class: "at mono muted"}, when(item.at)),
      h("div", {}, h("p", {}, (LINE[item.kind] ?? plain)(plain(item.text))), item.outcome ? h("p", {class: "small muted"}, plain(item.outcome)) : null))))
      : h("p", {class: "muted"}, "Nothing has happened here yet."),
    kept?.error ? unread("earlier lines", kept.error) : null,
    left ? h("p", {class: "earlier"}, btn(kept?.asking ? "Reading\u2026" : `${left} earlier`, () => earlier(doc.path), `earlier ${doc.path}`, "text mono")) : null);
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
        : failure ? failed("This project couldn't be loaded.", `${sentence(failure.error)}`, () => enter(route)) : muted("Loading"),
      failure ? unsaved(path) : null].flat().filter(Boolean));
    return;
  }
  el.append(h("div", {class: "project"}, failure ? bad(`Not up to date: ${sentence(failure.error)}`) : null,
    h("div", {class: "project-grid"}, facts(doc),
      h("div", {class: "work"}, waitingCard(doc), objectives(doc), threads(doc, P.askedAt.get(path)), roadmap(path), inputs(path)),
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
    {label: "Open", said: "Open objectives", value: counts.objectives_total ? counts.objectives_total - counts.objectives_done : "None"},
    {label: "Waiting", said: "Waiting on you", value: waiting, accent: waiting > 0},
    {label: "Threads", value: counts.threads},
    {label: "Touched", said: "Last touched", value: counts.last_touched ? when(counts.last_touched) : "Never"}]};
}
