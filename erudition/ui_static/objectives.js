/* The objectives of a project or area note: tick, add, reword, move. A
   change names its item by the line shown here, never by its place; one that
   someone else changed first comes back as it is now. A list read before a
   change is older than the change, so `feed` refuses it (`mark` says when it
   began). */

import {S, address, draw, drawSoon, edits, isChanged, open, sending, saved, passFocus, drawAnswer} from "./state.js";
import {h, btn, limited, field, editForm, fold, GONE} from "./dom.js";
import {plain, unique} from "./format.js";
import {call} from "./server.js";
import {notify} from "./toasts.js";
import {homeDoc, homeFailed, refresh} from "./rail.js";

const MAX_ITEMS = 8;
const CHANGED = "This changed meanwhile.", TWICE = "This objective is there twice; change one of them in Obsidian.";
/* `adds`, by path: what "Add an objective" goes by, from the list itself or
   from a view that has one of its own (`mayAdd`). */
const O = {lists: new Map(), adds: new Map(), ticking: new Map(), justTicked: new Set(), menu: null, told: null, rewords: 0};
const LATER = /^later$/i, NOT_NEXT = /^(later|someday)$/i, NOW = /^now$/i;

export const mark = () => S.changes;
export const listed = path => JSON.stringify(O.lists.get(path));
export function feed(path, list, from) {
  if (from !== S.changes) return false;
  take(path, list);
  return true;
}
export function leave() {
  O.justTicked.clear();
  O.menu = O.told = null;
}

/* The note's items in order. `part` is the place of an item's heading: two
   can have the same name. */
function items(path) {
  const all = O.lists.get(path).sections.flatMap(({name, items}, part) => items.map(item => ({...item, section: name, part})));
  const ids = unique(all.map(item => idOf(path, item.line)));
  return all.map((item, at) => ({...item, id: ids[at]}));
}
const idOf = (path, line) => `${path} ${line}`;
const isTwice = (line, all) => all.filter(item => item.line === line).length > 1;
/* Nothing was typed in it and nothing sent: it holds the note's own words. */
const isOnlyOpened = edit => !isChanged(edit) && !edit.sent;
const rewords = path => [...edits.values()].filter(edit => edit.kind === "reword" && edit.path === path);

/* The item a reword belongs to: the one with its line, else the only one
   that says the same, such as one ticked meanwhile. Never a guess. */
function itemOf(edit, all) {
  const own = all.filter(item => item.line === edit.line), alike = own.length ? own : all.filter(item => item.text === edit.from.text);
  return alike.length === 1 ? alike[0] : null;
}
/* `sections` are the names of the note's headings. */
export const mayAdd = (path, {writable, sections}) => { O.adds.set(path, {writable, sections}); };
function take(path, {sections, writable}) {
  O.lists.set(path, {sections, writable});
  mayAdd(path, {writable, sections: sections.map(section => section.name)});
  const all = items(path);
  for (const edit of rewords(path)) {
    const item = itemOf(edit, all);
    if (item) Object.assign(edit, {line: item.line, from: {text: item.text}});
  }
}

/* It was asked on an item, whose `id` it is, or by saving an `edit`. */
async function change(path, request, {edit = null, id = null}, done) {
  S.changes++;
  if (edit) sending(edit);
  const said = await call("/api/objectives", {path, request});
  S.changes++;
  O.ticking.delete(id);
  const made = said.state === "done";
  if (made) {
    O.told = null;
    if (edit) saved(edit);
    for (const other of rewords(path)) if (other.line === request.line) other.line = said.line;
  }
  if (said.sections) take(path, said);
  if (made) {
    done(said.line);
    said.warnings.forEach(text => notify(text));
  } else {
    const text = said.state !== "changed" ? `Not saved: ${said.error ?? (said.warnings[0] ?? said.state).replace(/\.$/, "")}.`
      : isTwice(request.line, items(path)) ? TWICE : CHANGED;
    if (edit) edit.told = text;
    else O.told = {path, id, text};
  }
  drawAnswer(edit);
}
const undo = (path, request, control) => ["Undo", () => change(path, request, {}, line => passFocus(`${control} ${idOf(path, line)}`, request.line))];

function tick(path, item, done) {
  O.ticking.set(item.id, done);
  if (done) O.justTicked.add(`${path}\n${item.text}`);
  draw();
  change(path, {do: done ? "tick" : "untick", line: item.line}, item, line => {
    passFocus(`objective ${idOf(path, line)}`, item.id);
    notify(done ? "Ticked." : "Unticked.", ...undo(path, {do: done ? "untick" : "tick", line}, "objective"));
  });
}
/* Undo puts it back over the item it stood before. */
function move(path, item, section, word) {
  const all = items(path), next = all.slice(all.findIndex(other => other.id === item.id) + 1).find(other => other.part === item.part && other.depth <= item.depth);
  O.menu = null;
  draw();
  change(path, {do: "move", line: item.line, section}, item, line =>
    passFocus(notify(`Moved to ${word}.`, ...undo(path, {do: "move", line, section: item.section, before: next?.line}, "menu")), item.id));
}
function reword(path, item, edit) {
  change(path, {do: "reword", line: edit.line, text: edit.now.text}, {edit}, line => {
    passFocus(`menu ${idOf(path, line)}`, edit.key);
    notify("Reworded.", ...undo(path, {do: "reword", line, text: item.text}, "menu"));
  });
}
function add(path, edit, control, added) {
  change(path, {do: "add", text: edit.now.text, section: addsTo(path)}, {edit}, line => {
    passFocus(control ?? `menu ${idOf(path, line)}`, edit.key);
    added?.();
  });
}
const addsTo = path => O.adds.get(path)?.sections.find(name => NOW.test(name ?? "")) ?? null;

/* --- drawing. `openOnly` leaves out what is done and folds what is for later;
   what is being edited always shows. --- */

export function block(path, openOnly = false) {
  const list = O.lists.get(path);
  if (!list) return null;
  const all = items(path).map(item => ({...item, done: O.ticking.get(item.id) ?? item.done}));
  const editing = new Map(), loose = [];
  for (const edit of rewords(path)) {
    const item = itemOf(edit, all);
    if (item && !editing.has(item.id)) editing.set(item.id, edit);
    else if (!isOnlyOpened(edit)) loose.push(edit);
  }
  const isEdited = item => editing.has(item.id), show = item => itemRow(path, item, list, editing.get(item.id));
  const shown = openOnly ? all.filter(item => !item.done || O.justTicked.has(`${path}\n${item.text}`) || isEdited(item)) : all;
  const keys = unique(list.sections.map(({name}) => `${path} ${name}`));
  const parts = list.sections.map(({name}, part) => {
    const own = shown.filter(item => item.part === part), later = openOnly && NOT_NEXT.test(name ?? "");
    if (!own.length) return openOnly || name === null ? null : [h("h3", {}, name), h("p", {class: "small muted"}, "Nothing here.")];
    if (later) {
      if (own.some(isEdited)) S.open.add(`later ${keys[part]}`);
      return fold(`later ${keys[part]}`, `${name}, ${own.length}`, own.map(show));
    }
    const [first, more] = openOnly ? limited(`objectives ${keys[part]}`, own, MAX_ITEMS, isEdited) : [own, null];
    return [name && !(openOnly && NOW.test(name)) ? h("h3", {}, name) : null, first.map(show), more];
  });
  return h("div", {class: "objectives"}, parts, all.length ? null : h("p", {class: "muted"}, "No objectives yet."),
    loose.map(edit => editForm(edit, {back: `add ${path}`, told: edit.told ?? (isTwice(edit.line, all) ? TWICE : CHANGED)}, field(edit, "text", "Objective"),
      list.writable ? h("div", {}, btn("Add as a new objective", () => add(path, edit), `new ${edit.key}`)) : null)),
    adder(path),
    O.told?.path === path && !shown.some(item => item.id === O.told.id) ? told() : null);
}
const told = () => h("p", {class: "bad small", role: "status"}, O.told.text);
/* What was typed for a note that is gone. An edit that was only opened holds
   the note's own words, and nobody's else. */
export const unsaved = path => [...edits.values()].filter(edit => edit.path === path && isChanged(edit))
  .map(edit => h("section", {class: "card"}, editForm(edit, {back: "title", told: GONE}, field(edit, "text", "Objective"))));

function itemRow(path, item, list, edit) {
  const {id} = item, words = plain(item.text), isTicking = O.ticking.has(id);
  const box = h("input", {type: "checkbox", "data-k": `objective ${id}`, disabled: !list.writable, "aria-disabled": isTicking ? "true" : null,
    onclick: event => { if (isTicking) event.preventDefault(); }, onchange: event => tick(path, item, event.target.checked)});
  box.checked = item.done;
  return h("div", {class: `objective in${Math.min(item.depth, 3)}${item.done ? " done" : ""}`},
    h("label", {}, box, h("span", {}, words)),
    list.writable ? h("button", {type: "button", class: "dots", "data-k": `menu ${id}`, "aria-label": `Change: ${words.slice(0, 60)}`, "aria-expanded": String(O.menu === id),
      onclick: () => { O.menu = O.menu === id ? null : id; draw(); }}, "⋯") : null,
    O.menu === id && !edit ? menu(path, item, list) : null,
    edit ? editForm(edit, {save: () => reword(path, item, edit), back: `menu ${id}`}, field(edit, "text", "Objective")) : null,
    O.told?.id === id ? told() : null);
}
function menu(path, item, list) {
  const {id} = item, names = list.sections.map(section => section.name), isLater = LATER.test(item.section ?? "");
  const target = names.find(name => (isLater ? NOW : LATER).test(name ?? "")) ?? (isLater ? null : "Later"), word = isLater ? "Now" : "Later";
  const close = () => { O.menu = null; S.focus = `menu ${id}`; draw(); };
  const edit = () => {
    if (isTwice(item.line, items(path))) {
      O.told = {path, id, text: TWICE};
      return close();
    }
    O.menu = null;
    open(`reword ${++O.rewords}`, {text: item.text}, {kind: "reword", path, line: item.line});
  };
  return h("div", {class: "acts", onkeydown: event => { if (event.key === "Escape") close(); }},
    btn("Reword", edit, `do reword ${id}`), btn(`Move to ${word}`, () => move(path, item, target, word), `do move ${id}`));
}
/* "Add an objective" for a note known to be one that may be written; a text being
   typed stays. A view with its own list hears of an add through `added`. */
export function adder(path, added) {
  const key = `add ${path}`, edit = edits.get(key);
  if (!edit && !O.adds.get(path)?.writable) return null;
  if (!edit) return btn("Add an objective", () => open(key, {text: ""}, {kind: "add", path}), key, "text");
  const save = () => {
    if (edit.now.text.trim()) return add(path, edit, key, added);
    edits.delete(key);
    S.focus = key;
    draw();
  };
  return editForm(edit, {word: "Add", back: key, save}, field(edit, "text", "New objective"));
}

/* --- the route: every readable project's open objectives, to tick and
   change as on its note. Nothing is said of a project with none open. --- */

const V = {asked: 0, loaded: false, failed: new Map()};
function projectsOf() {
  const home = homeDoc();
  return home?.rail?.projects ?? home?.projects?.projects?.map(project => ({name: project.name, path: project.note?.path})) ?? null;
}
export async function load() {
  if (!homeDoc()) await refresh();
  const turn = ++V.asked, list = (projectsOf() ?? []).filter(project => project.path);
  await Promise.all(list.map(async project => {
    const from = mark(), read = await call("/api/objectives", {path: project.path});
    if (turn !== V.asked) return;
    if (read.error) V.failed.set(project.path, read.error);
    else if (feed(project.path, read, from)) V.failed.delete(project.path);
  }));
  if (turn !== V.asked) return;
  V.loaded = true;
  drawSoon();
}
const openCount = path => O.lists.has(path) ? items(path).filter(item => !item.done).length : 0;
export function view(el) {
  const list = projectsOf();
  if (!V.loaded || !list) {
    el.append(homeFailed() && !list ? h("p", {class: "bad", role: "alert"}, `The projects couldn't be loaded: ${homeFailed()}.`) : h("p", {class: "small muted"}, "Loading"));
    return;
  }
  const shown = list.filter(project => project.path && (O.lists.has(project.path) || V.failed.has(project.path)));
  el.append(...shown.map(project => h("section", {class: "card project-objectives"},
    h("div", {class: "row"}, h("h2", {}, h("i", {class: "tile", "aria-hidden": "true"}, (project.letter ?? project.name ?? "?").slice(0, 1).toUpperCase()), " ",
      h("a", {href: address("project", project.path), "data-k": `objectives project ${project.path}`}, project.name)),
      openCount(project.path) ? h("span", {class: "mono muted"}, `${openCount(project.path)} open`) : null),
    V.failed.has(project.path) ? h("p", {class: "bad small"}, `Couldn't be read: ${V.failed.get(project.path).replace(/\.$/, "")}.`) : block(project.path, true))),
  shown.length ? "" : h("p", {class: "muted"}, "No project with objectives yet."));
}
export function band() {
  const list = V.loaded ? (projectsOf() ?? []).filter(project => O.lists.has(project.path)) : [];
  return {back: [["Home", address("home")]], name: "Objectives",
    counts: list.length ? [{label: "Open", value: list.reduce((sum, project) => sum + openCount(project.path), 0)}, {label: "Projects", value: list.length}] : []};
}
export const ready = () => V.loaded || !!homeFailed();
export const title = () => "Objectives";
addEventListener("home-changed", () => { if (S.route.name === "objectives" && !V.loaded) load(); });
