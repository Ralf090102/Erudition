/* What agents remember: read, correct, delete, bring back. A correction
   goes out with the version it was made from, so a newer text is shown and
   never overwritten unseen. */

import {S, address, draw, drawSoon, edits, open, sending, saved, passFocus, drawAnswer} from "./state.js";
import {h, btn, title, muted, bad, fold, tag, failed, field, editForm, stateText, GONE} from "./dom.js";
import {dayOf, shortDay, moment, plural} from "./format.js";
import {call} from "./server.js";
import {notify} from "./toasts.js";
import {refresh} from "./rail.js";

const M = {asked: 0, text: "", list: null, trash: [], problems: [], error: null, filter: "", asking: null, told: null, new: null, marking: false, unmarked: null, markedAt: null};

/* Whether there is anything new. */
async function ask() {
  const turn = ++M.asked, said = await call("/api/memories", {});
  if (turn !== M.asked) return false;
  const text = JSON.stringify(said), isNew = text !== M.text;
  M.text = text;
  M.error = said.error ?? null;
  if (!said.error) [M.list, M.trash, M.new, M.problems] = [said.memories, said.trash, said.new ?? null, said.problems ?? []];
  return isNew;
}
export async function load() {
  if (await ask()) drawSoon();
}
function enter() {
  const id = S.route.params.get("open");
  if (id) {
    S.open.add(`memory ${id}`);
    M.filter = "";
  }
  load();
}
/* A project's place is Claude Code's folder name for it; one outside the
   home folder starts with the path's dash ("-code-garden"), not a word. */
export const placeName = where => where === "vault" ? "In your notes" : where.replace(/^-+/, "") || where;
/* A memory's group: the project its folder's sessions work on, when the
   server names one, else its place. */
const groupOf = memory => memory.project?.path ?? memory.where;
const groupName = memory => memory.project?.name ?? placeName(memory.where);
export const newest = count => M.list && [...M.list].sort((a, b) => b.modified.localeCompare(a.modified)).slice(0, count);
export const total = () => M.list?.length ?? 0;
export const problem = () => M.error;

/* --- changing --- */

async function act(path, body, {id, edit = null}, done) {
  if (edit) sending(edit);
  const said = await call(`/api/memories/${path}`, body), isChanged = said.state === "changed";
  await ask();
  M.asking = null;
  if (said.state === "done") {
    M.told = null;
    done(said);
    said.warnings.forEach(text => notify(text));
  } else {
    const text = isChanged ? "This changed meanwhile." : said.state === "refused" ? "This can't be changed here."
      : `Not saved: ${(said.error ?? said.warnings?.[0] ?? "the file is in use").replace(/\.$/, "")}.`;
    if (edit) Object.assign(edit, {told: text, changed: edit.changed || isChanged});
    else M.told = {id, text};
  }
  drawAnswer(edit);
}
const bringBack = undo => act("undo", {undo}, {id: undo}, () => notify("It is back."));
const remove = memory => act("delete", {id: memory.id, version: memory.version}, memory, ({undo}) => passFocus(notify("Deleted.", "Undo", () => bringBack(undo)), memory.id));
/* Text typed since the save is for the version it made, if that is still the
   one that stands there. */
const save = (memory, edit) => act("change", {id: memory.id, version: edit.changed ? memory.version : edit.version, text: edit.now.text}, {id: memory.id, edit}, () => {
  const now = M.list.find(other => other.id === memory.id);
  if (now?.text.trim() === edit.sent.text.trim()) edit.version = now.version;
  edit.changed = false;
  saved(edit);
  passFocus(`edit ${memory.id}`, memory.id);
  notify("Saved.");
});

/* --- drawing --- */

const body = text => text.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n+/, "");
const editOf = memory => edits.get(`memory ${memory.id}`);
const told = id => M.told?.id === id ? h("p", {class: "bad small", role: "status"}, M.told.text) : null;

/* A name made of a file's words joined by `_` reads as words:
   "feedback_no_trailers" is "Feedback no trailers" (R12). A hyphen is
   written in words too ("follow-up"), so a name with hyphens stays. */
export const nameOf = title => /^[\p{L}\p{N}]+(?:_+[\p{L}\p{N}]+)+(?:\.md)?$/u.test(title)
  ? (words => words.charAt(0).toUpperCase() + words.slice(1))(title.replace(/\.md$/i, "").replace(/_+/g, " ")) : title;
/* The other places that hold the same memory, word for word. */
const sameText = memory => `${memory.title}\n${body(memory.text).trim()}`;
const copiesOf = memory => [...new Set(M.list.filter(other => other.id !== memory.id && groupOf(other) !== groupOf(memory) && sameText(other) === sameText(memory)).map(groupName))];

/* --- new since you last looked (D17) --- */

/* When an item happened, as a moment: a decision's day counts to its end,
   since the server compares decisions by day; a time without a zone is UTC. */
function instant(item) {
  if (/^\d{4}-\d{2}-\d{2}$/.test(item.at)) {
    const [year, month, day] = item.at.split("-").map(Number);
    return new Date(year, month - 1, day + 1);
  }
  return new Date(/(Z|[+-]\d{2}:?\d{2})$/.test(item.at) ? item.at : `${item.at}Z`);
}
const two = n => String(Math.abs(n)).padStart(2, "0");
function withZone(date) {
  const offset = -date.getTimezoneOffset();
  return `${dayOf(date)}T${two(date.getHours())}:${two(date.getMinutes())}:${two(date.getSeconds())}${offset < 0 ? "-" : "+"}${two(Math.trunc(offset / 60))}:${two(offset % 60)}`;
}
const newItems = () => [...(M.new?.items ?? [])].sort((a, b) => instant(b) - instant(a));
const isDay = at => /^\d{4}-\d{2}-\d{2}$/.test(at);
/* The mark is the newest memory shown, so whatever was saved after the list
   was drawn stays new, and the newest decision day shown, since a decision
   has no time. With only decisions shown, the memory mark is that day's
   start. */
async function markSeen(items) {
  if (M.marking) return;
  const memory = items.find(item => !isDay(item.at)), decision = items.find(item => isDay(item.at));
  const at = memory ? (/(Z|[+-]\d{2}:?\d{2})$/.test(memory.at) ? memory.at : withZone(instant(memory)))
    : withZone(new Date(...decision.at.split("-").map((n, i) => Number(n) - (i === 1 ? 1 : 0))));
  [M.marking, M.unmarked] = [true, null];
  draw();
  const said = await call("/api/seen", decision ? {at, decided: decision.at} : {at});
  M.marking = false;
  if (said.error) {
    M.unmarked = `Couldn't mark them seen: ${said.error.replace(/\.$/, "")}.`;
  } else {
    [M.new, M.markedAt, M.text] = [{items: [], total: 0, days: M.new?.days}, said.marked_at, ""];
    S.focus = "title";
    refresh();
  }
  draw();
}
function newSince() {
  const items = newItems(), mark = M.new?.marked_at ?? M.markedAt;
  const since = mark ? `New since ${moment(mark)}` : `New in the last ${plural(M.new?.days, "day")}`;
  if (M.new?.state && M.new.state !== "ok") return h("section", {id: "new", class: "card"}, h("h2", {class: "section-label"}, since), stateText(M.new, "new"));
  if (!items.length) return null;
  const more = (M.new.total ?? items.length) - items.length;
  return h("section", {id: "new", class: "card"}, h("div", {class: "row"}, h("h2", {class: "section-label"}, since),
    btn(M.marking ? "Marking…" : "Mark seen", () => markSeen(items), "mark seen")),
    M.unmarked ? h("p", {class: "bad small", role: "status"}, M.unmarked) : null,
    h("ul", {class: "bare new-list"}, items.map(item => h("li", {},
      h("span", {class: "mono muted"}, item.kind === "decision" ? "Decision" : "Memory"),
      h("a", {class: "title", href: item.kind === "decision" ? address("project", item.path) : address("memories", "", {open: item.id}),
        "data-k": `new ${item.kind} ${item.id ?? item.path} ${item.title}`}, nameOf(item.title)),
      h("span", {class: "small muted"}, [item.project, /^\d{4}-\d{2}-\d{2}$/.test(item.at) ? shortDay(item.at) : moment(instant(item).toISOString())].filter(Boolean).join(" · "))))),
    more > 0 ? muted(`and ${plural(more, "more")}`) : null);
}

function entry(memory) {
  const {id} = memory, edit = editOf(memory);
  const copies = copiesOf(memory);
  return fold(`memory ${id}`, [h("b", {}, nameOf(memory.title)), memory.description ? h("span", {class: "small muted"}, ` ${memory.description}`) : null,
    copies.length ? h("span", {class: "small muted"}, ` · also in ${copies.join(", ")}`) : null],
    [told(id), edit ? editor(memory, edit) : [h("p", {class: "lines"}, body(memory.text).trim() || "It is empty."),
      memory.writable ? actions(memory) : muted("Only the personal account can change this one.")]], {class: "memory", id: `memory-${id}`});
}
function actions(memory) {
  const {id} = memory;
  if (M.asking === id) {
    return h("div", {class: "acts"}, "Delete this memory?", btn("Delete", () => remove(memory), `sure ${id}`, "main"),
      btn("Keep it", () => { M.asking = null; S.focus = `delete ${id}`; draw(); }, `keep ${id}`));
  }
  return h("div", {class: "acts"}, btn("Edit", () => {
    M.told = null;
    open(`memory ${id}`, {text: memory.text}, {kind: "memory", id, title: memory.title, version: memory.version, changed: false});
  }, `edit ${id}`),
    btn("Delete", () => { M.asking = id; S.focus = `keep ${id}`; draw(); }, `delete ${id}`));
}
const area = edit => field(edit, "text", `The text of ${edit.title}`, {rows: Math.min(edit.now.text.split("\n").length + 2, 20)});
const editor = (memory, edit) => editForm(edit, {save: () => save(memory, edit), back: `edit ${memory.id}`},
  edit.changed ? [muted("It now reads:"), h("p", {class: "lines small quote"}, memory.text), muted("Your text, which Save puts in its place:")] : null, area(edit));
function view() {
  if (!M.list) return [title("What agents remember"), M.error ? failed("The memories couldn't be loaded.", `${M.error}.`, load) : muted("Loading")];
  const words = M.filter.trim().toLowerCase();
  const shown = M.list.filter(memory => [memory.title, memory.description, memory.text].some(text => text.toLowerCase().includes(words)) || editOf(memory));
  const gone = [...edits.values()].filter(edit => edit.kind === "memory" && !M.list.some(memory => memory.id === edit.id));
  const named = new Map(shown.map(memory => [groupOf(memory), groupName(memory)]));
  const groups = [...named.keys()].sort((a, b) => (a !== "vault") - (b !== "vault") || named.get(a).localeCompare(named.get(b)));
  const box = h("input", {type: "search", "data-k": "filter", placeholder: "Only those with…", "aria-label": "Show only memories with this text", oninput: event => { M.filter = event.target.value; draw(); }});
  box.value = M.filter;
  return [title("What agents remember"), M.error ? bad(`Not up to date: ${M.error}.`) : null,
    M.problems.map(problem => bad("Some memories' projects couldn't be found. ", h("span", {class: "muted"}, problem.message))), newSince(), M.list.length ? box : null,
    gone.map(edit => h("section", {class: "card"}, h("h2", {}, edit.title), editForm(edit, {back: "title", told: GONE}, area(edit)))),
    groups.map(group => {
      const own = shown.filter(memory => groupOf(memory) === group), accounts = new Set(own.map(memory => memory.account));
      return h("section", {class: "card"}, h("h2", {}, named.get(group), accounts.size === 1 ? tag(own[0].account) : null), own.map(entry));
    }),
    shown.length ? null : h("p", {class: "muted"}, M.list.length ? "No memory holds this text." : "Nothing yet. What agents note down for later shows here."),
    M.trash.length ? h("section", {class: "card"}, fold("trash", h("b", {}, `Deleted in the last 30 days, ${M.trash.length}`), M.trash.map(gone =>
      h("div", {class: "item"}, h("div", {class: "row"}, h("div", {}, gone.title, h("span", {class: "small muted"}, ` ${placeName(gone.where)}, ${shortDay(dayOf(new Date(gone.deleted)))}`)), btn("Undo", () => bringBack(gone.undo), `undo ${gone.undo}`)), told(gone.undo))))) : null];
}
function band() {
  const counts = M.list ? [{label: "Memories", value: M.list.length}, ...(M.new?.total ? [{label: "New", value: M.new.total}] : [])] : [];
  return {back: [["Home", address("home")]], place: "Memories", counts};
}
export default {load, view, enter, band, ready: () => !!(M.list || M.error), title: () => "What agents remember"};
