/* What agents remember: read, correct, delete, bring back. A correction
   goes out with the version it was made from, so a newer text is shown and
   never overwritten unseen. */

import {S, draw} from "./state.js";
import {h, btn, title, muted, bad, fold, tag, failed} from "./dom.js";
import {dayOf, shortDay} from "./format.js";
import {call} from "./server.js";
import {notify} from "./toasts.js";

const M = {asked: 0, list: null, trash: [], error: null, filter: "", edit: null, asking: null, told: null};

export async function load() {
  const turn = ++M.asked, said = await call("/api/memories", {});
  if (turn !== M.asked) return;
  M.error = said.error ?? null;
  if (!said.error) [M.list, M.trash] = [said.memories, said.trash];
  draw();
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

async function act(path, body, id, done) {
  const said = await call(`/api/memories/${path}`, body);
  if (said.state === "done") {
    M.told = M.asking = null;
    done(said);
    said.warnings.forEach(text => notify(text));
    return load();
  }
  const why = said.state === "changed" ? "This changed meanwhile." : said.state === "refused" ? "This can't be changed here." : null;
  M.told = {id, changed: said.state === "changed", text: why ?? `Not saved: ${(said.error ?? said.warnings?.[0] ?? "the file is in use").replace(/\.$/, "")}.`};
  M.asking = null;
  await load();
  const now = M.list?.find(memory => memory.id === id);
  if (said.state === "changed" && M.edit?.id === id && now) M.edit.version = now.version;
  draw();
}
const bringBack = undo => act("undo", {undo}, undo, () => notify("It is back."));
const remove = memory => act("delete", {id: memory.id, version: memory.version}, memory.id, ({undo}) => notify("Deleted.", "Undo", () => bringBack(undo)));
const save = memory => act("change", {id: memory.id, version: M.edit.version, text: M.edit.text}, memory.id, () => { M.edit = null; S.focus = `edit ${memory.id}`; notify("Saved."); });

/* --- drawing --- */

const body = text => text.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n+/, "");
const told = id => M.told?.id === id ? h("p", {class: "bad small", role: "status"}, M.told.text) : null;

function entry(memory) {
  const {id} = memory;
  return fold(`memory ${id}`, [h("b", {}, memory.title), memory.description ? h("span", {class: "small muted"}, ` ${memory.description}`) : null],
    [told(id), M.edit?.id === id ? editor(memory) : [h("p", {class: "lines"}, body(memory.text).trim() || "It is empty."),
      memory.writable ? actions(memory) : muted("Only the personal account can change this one.")]], {class: "memory", id: `memory-${id}`});
}
function actions(memory) {
  const {id} = memory;
  if (M.asking === id) {
    return h("div", {class: "acts"}, "Delete this memory?", btn("Delete", () => remove(memory), `sure ${id}`, "main"),
      btn("Keep it", () => { M.asking = null; S.focus = `delete ${id}`; draw(); }, `keep ${id}`));
  }
  return h("div", {class: "acts"}, btn("Edit", () => { M.edit = {id, version: memory.version, text: memory.text}; M.told = null; S.focus = `text ${id}`; draw(); }, `edit ${id}`),
    btn("Delete", () => { M.asking = id; S.focus = `keep ${id}`; draw(); }, `delete ${id}`));
}
function editor(memory) {
  const {id} = memory;
  const close = () => { M.edit = M.told = null; S.focus = `edit ${id}`; draw(); };
  const area = h("textarea", {"data-k": `text ${id}`, "aria-label": `The text of ${memory.title}`, rows: Math.min(M.edit.text.split("\n").length + 2, 20), oninput: event => { M.edit.text = event.target.value; }});
  area.value = M.edit.text;
  return h("form", {class: "edit", onsubmit: event => { event.preventDefault(); save(memory); }, onkeydown: event => { if (event.key === "Escape") close(); }},
    M.told?.id === id && M.told.changed ? [muted("It now reads:"), h("p", {class: "lines small quote"}, memory.text), muted("Your text, which Save puts in its place:")] : null,
    area, h("div", {class: "acts"}, h("button", {class: "main", "data-k": `save ${id}`}, "Save"), btn("Cancel", close, `cancel ${id}`)));
}
function view() {
  if (!M.list) return [title("What agents remember"), M.error ? failed("The memories couldn't be loaded.", `${M.error}.`, load) : muted("Loading")];
  const words = M.filter.trim().toLowerCase();
  const shown = M.list.filter(memory => [memory.title, memory.description, memory.text].some(text => text.toLowerCase().includes(words)) || M.edit?.id === memory.id);
  const places = [...new Set(shown.map(memory => memory.where))].sort((a, b) => (a !== "vault") - (b !== "vault") || a.localeCompare(b));
  const box = h("input", {type: "search", "data-k": "filter", placeholder: "Only those with…", "aria-label": "Show only memories with this text", oninput: event => { M.filter = event.target.value; draw(); }});
  box.value = M.filter;
  return [title("What agents remember"), M.error ? bad(`Not up to date: ${M.error}.`) : null, M.list.length ? box : null,
    places.map(where => {
      const own = shown.filter(memory => memory.where === where), accounts = new Set(own.map(memory => memory.account));
      return h("section", {class: "card"}, h("h2", {}, placeName(where), accounts.size === 1 ? tag(own[0].account) : null), own.map(entry));
    }),
    shown.length ? null : h("p", {class: "muted"}, M.list.length ? "No memory holds this text." : "Nothing yet. What agents note down for later shows here."),
    M.trash.length ? h("section", {class: "card"}, fold("trash", h("b", {}, `Deleted in the last 30 days, ${M.trash.length}`), M.trash.map(gone =>
      h("div", {class: "item"}, h("div", {class: "row"}, h("div", {}, gone.title, h("span", {class: "small muted"}, ` ${placeName(gone.where)}, ${shortDay(dayOf(new Date(gone.deleted)))}`)), btn("Undo", () => bringBack(gone.undo), `undo ${gone.undo}`)), told(gone.undo))))) : null];
}
export default {load, view, enter, ready: () => !!(M.list || M.error), title: () => "What agents remember"};
