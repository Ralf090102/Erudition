/* A thread's page: how full it is, what waits, its project, its story. It
   asks again every few seconds while it is seen and redraws on a change. */

import {S, draw, drawSoon, say} from "./state.js";
import {h, title, card, muted, bad, noteLink, failed} from "./dom.js";
import {plain, shortDay} from "./format.js";
import {call, ask} from "./server.js";
import {contextPart, fullness, FILLS} from "./context.js";
import {notify} from "./toasts.js";
import {storyPart} from "./story.js";
import {draftsCard} from "./drafts.js";
import {block, feed, mark} from "./objectives.js";
import {syncLine, isTrouble, watch} from "./sync.js";

const POLL_MS = 5_000, STEP = 30, COMPACT_WAIT_MS = 5 * 60_000;
const kept = new Map();

const id = () => S.route.arg || S.thread;
function current() {
  if (!kept.has(id())) {
    kept.set(id(), {asked: 0, drawn: 0, text: "", doc: null, split: null, asking: false, askedAt: "", error: null, shown: STEP,
      settings: undefined, refused: null, settingsAsked: 0, settingsDrawn: 0, moving: new Map(), compact: {state: "idle"}, compactText: ""});
  }
  return kept.get(id());
}

async function load() {
  const thread = id();
  if (!thread) return draw();
  const t = current(), turn = ++t.asked, from = mark();
  const answer = await ask("/api/thread", {thread});
  if (turn < t.drawn) return;
  if (!answer) {
    if (t.doc || S.out) return;
    t.error = "Erudition has stopped";
    return drawSoon();
  }
  const text = await answer.text().catch(() => "");
  if (turn < t.drawn) return;
  t.drawn = turn;
  if (!answer.ok) {
    t.error = said(text);
    return drawSoon();
  }
  const news = text !== t.text || t.error;
  t.error = null;
  if (news) {
    const doc = JSON.parse(text), project = doc.project;
    if (project && !feed(project.note.path, project.objectives, from)) return;
    [t.doc, t.text] = [doc, text];
    keepSplit(t);
    sawCompaction(t);
    drawSoon();
    watch(doc.sync);
  }
  askSplit(thread, t);
  if (S.open.has(FILLS)) askSettings(thread, t);
}
function said(text) {
  try { return JSON.parse(text).error; } catch { return "no answer"; }
}

/* The split holds until a compaction; while a newer one is asked for, the
   bar keeps its colours. The first one also tells the window's size. */
function keepSplit(t) {
  const context = t.doc.context;
  if (context?.split) t.split = {parts: context.split, compactions: context.compactions};
  else if (context && t.split?.compactions === context.compactions) t.doc.context = {...context, split: t.split.parts, stale: true};
}
async function askSplit(thread, t) {
  const context = t.doc?.context;
  if (!context || !context.tokens || (context.split && !context.stale) || t.asking) return;
  const at = `${context.tokens} ${context.compactions}`;
  if (t.askedAt === at) return;
  [t.asking, t.askedAt] = [true, at];
  if (!context.split) drawSoon();
  const {split} = await call("/api/split", {thread});
  t.asking = false;
  if (split && t.doc.context?.compactions === context.compactions) {
    t.split = {parts: split, compactions: context.compactions};
    t.doc.context = {...t.doc.context, split, stale: false};
  }
  drawSoon();
  if (split && context.limit == null) load();
}

/* What the thread's account's settings say. Asked when the list opens, at
   each poll while it is open and after each change, so a change made in a
   terminal shows too. */
async function askSettings(thread, t) {
  const turn = ++t.settingsAsked;
  const said = await call(`/api/context-settings?thread=${encodeURIComponent(thread)}`);
  if (turn < t.settingsDrawn || said.error) return;
  t.settingsDrawn = turn;
  const text = JSON.stringify(said);
  if (text === t.settingsText) return;
  [t.settings, t.refused, t.settingsText] = [said.settings ?? null, said.refused ?? null, text];
  drawSoon();
}
const WHEN = live => live ? "from each thread's next turn" : "from its next thread";
const STATE_SAID = {off: "Off", on: "On", "name-only": "Name only"};
const REASONS = {"changed elsewhere": "Changed elsewhere, try again", "changed since": "Changed since, try again"};
/* A refusal as one sentence without its full stop. */
function reason(said) {
  const text = said.replace(/\.$/, "");
  return REASONS[text] ?? (/required by this account's setup|written by bootstrap/.test(text) ? "Erudition needs this"
    : text.charAt(0).toUpperCase() + text.slice(1));
}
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
  refused ? notify(`Not undone: ${reason(refused)}.`) : say("Undone.");
  await askSettings(thread, t);
  draw();
}

/* "Compact now": one request at a time; after T3 Code took it, the
   thread's compactions say whether it came. */
const WATCHING = ["asked", "unsure"];
async function compactNow(thread, t) {
  if (t.compact.state === "sending" || WATCHING.includes(t.compact.state)) return;
  const from = t.doc?.context?.compactions ?? 0;
  t.compact = {state: "sending", from};
  draw();
  const said = await call("/api/compact", {thread, instructions: t.compactText.trim()});
  if (said.asked) {
    t.compact = {state: said.unsure ? "unsure" : "asked", from, timer: setTimeout(() => {
      if (!WATCHING.includes(t.compact.state)) return;
      t.compact = {state: "none"};
      say("No compaction seen.");
      drawSoon();
    }, COMPACT_WAIT_MS)};
    t.compactText = "";
    say(said.unsure ? "T3 Code took long to answer; the compaction may still come." : "Compaction asked.");
  } else {
    t.compact = {state: "refused", reason: `${reason(said.refused ?? said.error)}.`};
  }
  draw();
}
function sawCompaction(t) {
  if (!WATCHING.includes(t.compact.state) || (t.doc.context?.compactions ?? 0) <= t.compact.from) return;
  clearTimeout(t.compact.timer);
  t.compact = {state: "done"};
  say("Compacted.");
}
function live(thread, t) {
  if (S.open.has(FILLS) && !t.settingsAsked) askSettings(thread, t);
  return {settings: t.settings, refused: t.refused, moving: t.moving, compact: t.compact, compactText: t.compactText,
    change: (kind, key, state) => change(thread, t, kind, key, state),
    typed: text => { t.compactText = text; }, compactNow: () => compactNow(thread, t)};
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

function view() {
  if (!id()) return [title("No thread"), h("p", {class: "muted"}, "This tab was opened without a thread. Home lists the recent ones.")];
  const t = current(), doc = t.doc;
  if (!doc) return t.error ? [title("This thread"), failed("This thread couldn't be loaded.", `${t.error}.`, load)] : [title("This thread"), muted("Loading")];
  const full = doc.context ? h("span", {class: "small muted"}, fullness(doc.context)) : null;
  return [h("div", {class: "top"}, title(doc.title ?? "This thread"), full),
    doc.context ? h("div", {class: "filling"}, contextPart(doc.context, t.asking, live(id(), t))) : null, stateLine(doc),
    t.error ? bad(`Not up to date: ${t.error}.`) : null,
    doc.problems.map(problem => bad(`${PARTS[problem.part] ?? problem.part} couldn't be read. `, h("span", {class: "muted"}, problem.message))),
    isTrouble(doc.sync) ? h("section", {class: "card", "aria-label": "Sync"}, syncLine(doc.sync)) : null,
    draftsCard(doc.drafts, doc.project?.name, !doc.problems.some(problem => problem.part === "drafts")), doc.project ? projectCard(doc.project) : null,
    doc.state === "ok" || doc.story.events.length ? storyPart(doc.story, doc.context, t.shown, () => { t.shown += STEP; draw(); }) : null,
    isTrouble(doc.sync) ? null : h("footer", {}, syncLine(doc.sync))];
}
function projectCard(project) {
  const [, day, words] = /^(\d{4}-\d\d-\d\d)[:,.]?\s+(.*)$/s.exec(project.decision ?? "") ?? [null, null, project.decision];
  return card("project", h("div", {class: "row"}, h("h2", {}, project.name), noteLink(project.note, "Open project")),
    project.state ? h("p", {}, plain(project.state)) : null, block(project.note.path, true),
    words ? h("div", {class: "decided"}, muted(day ? `Decided ${shortDay(day)}` : "Last decision"), h("p", {}, plain(words))) : null);
}

/* When this thread changed the note at `path`, else undefined. */
export const changedHere = path => S.thread && kept.get(S.thread)?.doc?.story.events.find(one => one.kind === "changed" && one.path === path)?.at;

export default {
  load, view, enter: () => load(), ready: () => !id() || !!(current().doc || current().error),
  title: () => id() && current().doc?.title || "This thread",
};
setInterval(() => {
  if (S.route.name === "thread" && document.visibilityState === "visible" && !S.gone && !S.out && S.key) load();
}, POLL_MS);
