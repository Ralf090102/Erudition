/* A thread's page, drawn for 400 px beside a chat first: its state and
   title, the panel of how full it is, what fills it, its story, then its
   project and drafts. In a full window (room.js) the panel takes the whole
   width, and what fills it, the drafts and the project stand in a column
   beside the story that stays in sight. */

import {S, address, draw, drawSoon, passFocus, say} from "./state.js";
import {h, btn, title, card, muted, bad, failed, failure, reason} from "./dom.js";
import {plain, plural, shortDay, t3Link, when} from "./format.js";
import {call, read, keep, kept as stored} from "./server.js";
import {beside, loading} from "./live.js";
import {panel, breakdown, unusedKey} from "./context.js";
import {howItGotHere, swapTo} from "./loadtree.js";
import {homeDoc} from "./rail.js";
import {notify} from "./toasts.js";
import {storyPart} from "./story.js";
import {draftsCard, editsWithout} from "./drafts.js";
import {block, feed, mark, unsaved} from "./objectives.js";
import {syncLine, isTrouble, watch} from "./sync.js";
import {isWide} from "./room.js";
import {seen, unsent} from "./compact.js";

const TREE_MS = 5_000, STEP = 30;
const kept = new Map();
let commands = !!stored("commands"), routine = !!stored("routine"), how = !!stored("how");

const id = () => S.route.arg || S.thread;
function current() {
  if (!kept.has(id())) {
    kept.set(id(), {text: "", doc: null, split: null, asking: false, askedAt: "", error: null, shown: STEP,
      settings: undefined, refused: null, settingsDoc: null, moving: new Map(),
      tree: {}, projects: new Set(), isLost: false});
  }
  return kept.get(id());
}

function load() {
  if (!id()) return draw();
  loadThread(id(), current());
  askSettings(id(), current());
}
async function loadThread(thread, t, limit = undefined) {
  const from = mark();
  const doc = await loading(`thread:${thread}`, read("/api/thread", {thread}, limit));
  if (!doc || doc.error && !doc.status && (t.doc || S.out)) return;
  if (doc.error) {
    t.error = doc.error;
    return drawSoon();
  }
  const project = doc.project;
  if (project && !feed(project.note.path, project.objectives, from)) return;
  const text = JSON.stringify(doc), news = text !== t.text || t.error;
  Object.assign(t, {doc, text, error: null, isLost: false});
  keepSplit(t);
  seen(thread, doc.context?.compactions);
  if (news) drawSoon();
  watch(doc.sync);
  askSplit(thread, t);
  askTree(thread, t);
  askRoutine(thread, t);
}
function follows() {
  const thread = id(), t = thread && current();
  return thread ? [
    {name: `thread:${thread}`, held: () => t.doc, load: limit => loadThread(thread, t, limit), lost: () => {
      Object.assign(t, {doc: null, text: "", error: "It isn't known here any more", isLost: true});
      drawSoon();
    }},
    {name: `settings:${thread}`, held: () => t.settingsDoc, load: limit => askSettings(thread, t, limit), lost: () => {
      Object.assign(t, {settings: null, refused: null, settingsDoc: null});
      drawSoon();
    }}] : [];
}

/* The split holds until a compaction; while a newer one is asked for, the
   bar keeps its colours. The first one also tells the window's size, and
   the five groups come with the next answer about the thread. */
function keepSplit(t) {
  const context = t.doc.context;
  if (context?.split) t.split = {parts: context.split, compactions: context.compactions};
  else if (context && t.split?.compactions === context.compactions) t.doc.context = {...context, split: t.split.parts, stale: true};
}
const isShown = thread => S.route.name === "thread" && id() === thread;
async function askSplit(thread, t, limit = undefined) {
  const context = t.doc?.context;
  if (!context || !context.tokens || (context.split && !context.stale) || t.asking) return;
  const at = `${context.tokens} ${context.compactions}`;
  if (t.askedAt === at) return;
  [t.asking, t.askedAt] = [true, at];
  if (!context.split) drawSoon();
  const said = await read("/api/split", {thread}, limit), {split} = said;
  t.asking = false;
  beside(`split ${thread}`, said, longer => { t.askedAt = null; askSplit(thread, t, longer); }, () => isShown(thread));
  if (split && t.doc.context?.compactions === context.compactions) {
    t.split = {parts: split, compactions: context.compactions};
    t.doc.context = {...t.doc.context, split, stale: false};
  }
  drawSoon();
  askSplit(thread, t);
}

/* How the context came to hold it: asked only while that shows, once for
   each change of the thread (its size, a compaction, the agent starting or
   ending, how far its subagents got while one has no end) and of the answer
   to what fills it, which some of its numbers rest on, and at most every
   `TREE_MS`; `again` is a person's second try. */
async function askTree(thread, t, again = false, limit = undefined) {
  const context = t.doc?.context, tree = t.tree;
  if (!how || !context?.messages || !isShown(thread)) return;
  if (tree.asking) return again ? draw() : undefined;
  const at = [context.tokens, context.compactions, t.doc.thread_state, context.split?.tokens, context.stale, ...Object.values(t.doc.subagents ?? {})].join(" ");
  if (tree.at === at && !again) return;
  const early = again ? 0 : (tree.askedAt ?? 0) + TREE_MS - Date.now();
  if (early > 0) {
    tree.wait ??= setTimeout(() => { tree.wait = null; askTree(thread, t); }, early);
    return;
  }
  Object.assign(tree, {asking: true, at, askedAt: Date.now(), error: null});
  if (again) draw();
  const said = await read("/api/load-tree", {thread}, limit);
  Object.assign(tree, {asking: false}, said.error ? {error: said.error} : {tree: said.tree});
  beside(`tree ${thread}`, said, longer => { tree.at = null; askTree(thread, t, false, longer); }, () => how && isShown(thread));
  drawSoon();
  askTree(thread, t);
}

/* What the thread's account's settings say. Asked after each change too. */
async function askSettings(thread, t, limit = undefined) {
  const said = await loading(`settings:${thread}`, read(`/api/context-settings?thread=${encodeURIComponent(thread)}`, undefined, limit));
  if (!said || said.error) return;
  const news = !t.settingsDoc || JSON.stringify(said) !== JSON.stringify(t.settingsDoc);
  [t.settings, t.refused, t.settingsDoc] = [said.settings ?? null, said.refused ?? null, said];
  if (news) drawSoon();
}
const WHEN = live => live ? "from each thread's next turn" : "from its next thread";
const STATE_SAID = {off: "Off", on: "On", "name-only": "Name only"};
/* One click is one change: the control shows it at once and goes back
   when it is refused. */
async function change(thread, t, kind, key, state) {
  const moving = `${kind} ${key}`;
  if (t.moving.has(moving)) return;
  t.moving.set(moving, state);
  draw();
  const said = await call("/api/context-setting", {thread, kind, key, state});
  await askSettings(thread, t);
  t.moving.delete(moving);
  const refused = said.refused ?? said.error;
  if (refused) notify(`${reason(refused)}.`);
  else if (said.change) notify(`${STATE_SAID[state]} for this account ${WHEN(t.settings?.live)}.`, "Undo", () => undo(thread, t, said.change));
  draw();
}
async function undo(thread, t, id) {
  const said = await call("/api/context-setting/undo", {thread, change: id});
  const refused = said.refused ?? said.error;
  refused ? notify(failure("Not undone", said, reason(refused))) : say("Undone.");
  await askSettings(thread, t);
  draw();
}

/* Every server in `keys` off, one change after another, and one Undo that
   turns them back on, the last first. */
async function offAll(thread, t, keys) {
  if (t.turningOff || keys.some(key => t.moving.has(`server ${key}`))) return;
  for (const key of keys) t.moving.set(`server ${key}`, "off");
  t.turningOff = true;
  passFocus(unusedKey([]), unusedKey(keys));
  draw();
  const made = [];
  let refused = null;
  for (const key of keys) {
    const said = await call("/api/context-setting", {thread, kind: "server", key, state: "off"});
    refused = said.refused ?? said.error ?? null;
    if (refused) break;
    if (said.change) made.push(said.change);
  }
  await askSettings(thread, t);
  for (const key of keys) t.moving.delete(`server ${key}`);
  t.turningOff = false;
  if (made.length < keys.length && S.route.name === "thread" && id() === thread) passFocus(unusedKey(keys.slice(made.length)), unusedKey([]));
  if (refused) notify(`${reason(refused)}.`);
  if (made.length) {
    notify(`${plural(made.length, "server")} off for this account ${WHEN(t.settings?.live)}.`, "Undo", async () => {
      for (const id of made.reverse()) await undo(thread, t, id);
    });
  }
  draw();
}

function live(thread, t) {
  return {thread, settings: t.settings, refused: t.refused, moving: t.moving, turningOff: !!t.turningOff,
    change: (kind, key, state) => change(thread, t, kind, key, state), offAll: keys => offAll(thread, t, keys)};
}

const STATES = {
  waiting: "This thread has just started.",
  unreadable: "This thread's conversation can't be read: its file is gone or empty.",
};
function stateLine(doc) {
  if (doc.state === "ok") return null;
  const why = STATES[doc.state] ?? (doc.provider ? "Erudition can't read the conversations of this thread's program yet."
    : "Erudition doesn't know what runs in this thread. That is known once a session starts in it.");
  return h("p", {class: "muted"}, why);
}
const PARTS = {context: "How full it is", project: "The project", drafts: "The drafts", story: "The story"};
const DOING = {working: ["ok", "Working"], waiting: ["accent", "Waiting on your answer"], idle: ["quiet", "Idle"]};

/* This machine's name, as the rail has it. */
const machine = () => homeDoc()?.rail?.machines?.find(one => one.this_machine)?.name ?? null;
let named = null;
addEventListener("home-changed", () => {
  if (S.route.name === "thread" && machine() !== named) drawSoon();
});

/* The state, the title, and where and when it started. */
function top(doc) {
  const [dot, words] = DOING[doc.thread_state] ?? [];
  const started = doc.story.events.find(one => one.kind === "started")?.at ?? doc.context?.growth?.[0]?.[0];
  named = machine();
  const line = [named, started ? `started ${when(started)}` : null].filter(Boolean).join(" \u00b7 ");
  return h("div", {class: "thread-top"}, words ? h("p", {class: "doing mono muted"}, h("span", {class: `dot ${dot}`, "aria-hidden": "true"}), words) : null,
    title(doc.title ?? "This thread"), line ? h("p", {class: "mono muted where"}, line) : null);
}
/* A thread that stopped to ask: the question when T3 Code and the
   transcript agree on it, and the way to it in T3 Code. Erudition never
   answers for the person. */
function question(doc) {
  if (!doc.waiting) return null;
  const words = doc.waiting.question ?? `${doc.title ?? "This thread"} is waiting on your answer.`;
  return h("section", {class: "card question", "aria-label": "Waiting on your answer"}, h("p", {class: "mono accent"}, "Waiting on your answer"),
    h("p", {class: "asked lines"}, words),
    t3Link(doc.link) ? h("a", {class: "button main", href: t3Link(doc.link), "data-k": "open in t3"}, "Open in T3 Code") : muted("Answer it in T3 Code."));
}
/* The routine commands: asked for only while they show, and once for each
   change of the thread's commands; `again` is a person's second try. */
async function askRoutine(thread, t, again = false, limit = undefined) {
  const {story} = t.doc ?? {}, own = t.routine ??= {};
  if (!commands || !routine || !story?.routine) return;
  if (own.asking) return again ? (own.again = true, draw()) : undefined;
  const at = `${story.routine} ${story.commands.length} ${story.commands_more}`;
  if (own.at === at && !again) return;
  Object.assign(own, {asking: true, at, again, error: null});
  if (again) draw();
  const said = await read("/api/routine", {thread}, limit);
  Object.assign(own, {asking: false, again: false}, said.error ? {error: said.error} : {said});
  beside(`routine ${thread}`, said, longer => { own.at = null; askRoutine(thread, t, false, longer); }, () => routine && isShown(thread));
  drawSoon();
  askRoutine(thread, t);
}
/* How the open list stands with them, for `storyPart`. While a newer list
   comes by itself, the older one stays without a word. */
function routineList(t) {
  const thread = id(), {said, error, again} = t.routine ?? {};
  return {open: routine, loading: !said || again, said, error, again: () => askRoutine(thread, t, true),
    swap: () => { routine = !routine; keep("routine", routine ? "shown" : ""); draw(); askRoutine(thread, t, !!error); }};
}
/* The story behind a ruler, its newest first, with "All N" while some are
   folded away. Its commands are out of it until this tab asks for them. */
function story(doc, t) {
  const thread = id(), total = doc.story.events.length;
  const part = storyPart(doc.story, doc.context, t.shown, () => { t.shown += STEP; draw(); }, commands ? routineList(t) : null);
  const swap = () => { commands = !commands; keep("commands", commands ? "shown" : ""); draw(); askRoutine(thread, t); };
  part.classList.add("rt");
  part.querySelector(":scope > h2").replaceWith(h("div", {class: "section-head"}, h("h2", {class: "section-label"}, "Story"),
    h("div", {}, doc.story.commands.length || doc.story.routine ? btn(commands ? "Hide commands" : "Show commands", swap, "commands", "text mono") : null,
      total > t.shown ? btn(`All ${total}`, () => { t.shown = Infinity; draw(); }, "all story", "text mono") : null)));
  return part;
}

/* What fills the context, or, once this tab asks for it, how it got here.
   A program that keeps no steps can't say that. */
function filling(context, t, own) {
  const thread = id(), swap = () => { how = !how; keep("how", how ? "shown" : ""); draw(); askTree(thread, t, !!t.tree.error); };
  if (how && context.messages) return howItGotHere(context, t.tree, () => askTree(thread, t, true), swapTo("What fills it", swap));
  return breakdown(context, t.asking, own, context.messages ? swapTo("How it got here", swap) : null);
}

function view() {
  if (!id()) return [title("No thread"), h("p", {class: "muted"}, "This tab was opened without a thread. Home lists the recent ones.")];
  const t = current(), doc = t.doc;
  if (!doc) return t.error ? [title("This thread"), failed("This thread couldn't be loaded.", `${t.error}.`, load), typedFor(id(), t, null), editsWithout([], false)] : [title("This thread"), muted("Loading")];
  const context = doc.context, own = live(id(), t), wide = isWide(), fills = context ? filling(context, t, own) : null;
  const side = [draftsCard(doc.drafts, doc.project?.name, !doc.problems.some(problem => problem.part === "drafts")), doc.project ? projectCard(doc.project) : null];
  const beside = wide && [fills, ...side].some(Boolean) ? h("section", {class: "beside", "aria-label": "Beside the story"}, fills, side) : null;
  return h("div", {class: wide ? "thread spread" : "thread"}, top(doc), question(doc), stateLine(doc),
    t.error ? bad(`Not up to date: ${t.error}.`) : null,
    typedFor(id(), t, doc), doc.problems.map(problem => bad(`${PARTS[problem.part] ?? problem.part} couldn't be read. `, h("span", {class: "muted"}, problem.message))),
    isTrouble(doc.sync) ? h("section", {class: "card", "aria-label": "Sync"}, syncLine(doc.sync)) : null,
    h("div", {class: "sheet"}, context ? panel(doc, t.asking, own, wide) : null, wide ? beside : fills,
      doc.state === "ok" || doc.story.events.length || doc.story.commands.length ? story(doc, t) : null, wide ? null : h("div", {class: "thread-side"}, side)),
    isTrouble(doc.sync) ? null : h("footer", {}, syncLine(doc.sync)));
}
/* What was typed here for something the page doesn't draw any more: the
   thread itself, its compaction, or a project it was on. */
function typedFor(thread, t, doc) {
  const on = doc?.project?.note.path;
  if (on) t.projects.add(on);
  return [doc?.context?.compact ? null : unsent(thread, !!doc || t.isLost), [...t.projects].filter(path => path !== on).map(unsaved)];
}
function projectCard(project) {
  const [, day, words] = /^(\d{4}-\d\d-\d\d)[:,.]?\s+(.*)$/s.exec(project.decision ?? "") ?? [null, null, project.decision];
  return card("project", h("div", {class: "row"}, h("h2", {}, project.name),
    h("a", {href: address("project", project.note.path), "data-k": `project ${project.note.path}`}, "Open project")),
    project.state ? h("p", {}, plain(project.state)) : null, block(project.note.path, true),
    words ? h("div", {class: "decided"}, muted(day ? `Decided ${shortDay(day)}` : "Last decision"), h("p", {}, plain(words))) : null);
}

/* When this thread changed the note at `path`, else undefined. */
export const changedHere = path => S.thread && kept.get(S.thread)?.doc?.story.events.find(one => one.kind === "changed" && one.path === path)?.at;

/* The way back: Home, then the thread's project. */
function band() {
  const project = id() && current().doc?.project;
  return project ? {back: [["Home", address("home")], [project.name, address("project", project.note.path)]]} : {back: [["Home", address("home")]], place: "Thread"};
}

export default {
  load, follows, view, band, enter: () => load(), ready: () => !id() || !!(current().doc || current().error),
  title: () => id() && current().doc?.title || "This thread",
};
