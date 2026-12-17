/* What agents remember: read, correct, delete, bring back. A correction
   goes out with the version it was made from, so a newer text is shown and
   never overwritten unseen. */

import {S, draw, drawSoon, edits, open, sending, saved, passFocus, drawAnswer} from "./state.js";
import {h, btn, title, muted, bad, fold, tag, failed, field, editForm, GONE} from "./dom.js";
import {dayOf, shortDay} from "./format.js";
import {call} from "./server.js";
import {notify} from "./toasts.js";

const M = {asked: 0, text: "", list: null, trash: [], error: null, filter: "", asking: null, told: null};

/* Whether there is anything new. */
async function ask() {
  const turn = ++M.asked, said = await call("/api/memories", {});
  if (turn !== M.asked) return false;
  const text = JSON.stringify(said), isNew = text !== M.text;
  M.text = text;
  M.error = said.error ?? null;
  if (!said.error) [M.list, M.trash] = [said.memories, said.trash];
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
export const placeName = where => where === "vault" ? "In your notes" : where;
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

function entry(memory) {
  const {id} = memory, edit = editOf(memory);
  return fold(`memory ${id}`, [h("b", {}, memory.title), memory.description ? h("span", {class: "small muted"}, ` ${memory.description}`) : null],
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
  const places = [...new Set(shown.map(memory => memory.where))].sort((a, b) => (a !== "vault") - (b !== "vault") || a.localeCompare(b));
  const box = h("input", {type: "search", "data-k": "filter", placeholder: "Only those with…", "aria-label": "Show only memories with this text", oninput: event => { M.filter = event.target.value; draw(); }});
  box.value = M.filter;
  return [title("What agents remember"), M.error ? bad(`Not up to date: ${M.error}.`) : null, M.list.length ? box : null,
    gone.map(edit => h("section", {class: "card"}, h("h2", {}, edit.title), editForm(edit, {back: "title", told: GONE}, area(edit)))),
    places.map(where => {
      const own = shown.filter(memory => memory.where === where), accounts = new Set(own.map(memory => memory.account));
      return h("section", {class: "card"}, h("h2", {}, placeName(where), accounts.size === 1 ? tag(own[0].account) : null), own.map(entry));
    }),
    shown.length ? null : h("p", {class: "muted"}, M.list.length ? "No memory holds this text." : "Nothing yet. What agents note down for later shows here."),
    M.trash.length ? h("section", {class: "card"}, fold("trash", h("b", {}, `Deleted in the last 30 days, ${M.trash.length}`), M.trash.map(gone =>
      h("div", {class: "item"}, h("div", {class: "row"}, h("div", {}, gone.title, h("span", {class: "small muted"}, ` ${placeName(gone.where)}, ${shortDay(dayOf(new Date(gone.deleted)))}`)), btn("Undo", () => bringBack(gone.undo), `undo ${gone.undo}`)), told(gone.undo))))) : null];
}
export default {load, view, enter, ready: () => !!(M.list || M.error), title: () => "What agents remember"};
