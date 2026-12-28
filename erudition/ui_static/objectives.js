/* The objectives of a project or area note: tick, add, reword, move. A
   change names its item by the line shown here, never by its place; one that
   someone else changed first comes back as it is now. A list read before a
   change is older than the change, so `feed` refuses it (`mark` says when it
   began). Where a line is its text with something around it, the server sends
   the two ends in its place. */

import {S, $, address, answered, draw, drawSoon, edits, inOrder, isChanged, isOpen, open, reload, sending, saved, passFocus, drawAnswer} from "./state.js";
import {h, btn, limited, failure, field, editForm, fold, GONE} from "./dom.js";
import {plain, few, unique} from "./format.js";
import {call, read, tagOf} from "./server.js";
import {loading, dropNow, STALE} from "./live.js";
import {notify} from "./toasts.js";

const MAX_ITEMS = 8;
const CHANGED = "This changed meanwhile.", TWICE = "This objective is there twice; change one of them in Obsidian.";
/* `adds`, by path: what "Add an objective" goes by, from the list itself or
   from a view that has one of its own (`mayAdd`). `orders`, by path: which
   answer its list is from. */
const O = {lists: new Map(), orders: new Map(), adds: new Map(), ticking: new Map(), justTicked: new Set(), menu: null, told: null, rewords: 0};
const LATER = /^later$/i, NOT_NEXT = /^(later|someday)$/i, NOW = /^now$/i;

export const mark = () => S.changes;
export const listed = path => JSON.stringify(O.lists.get(path));
function orderOf(path) {
  if (!O.orders.has(path)) O.orders.set(path, inOrder());
  return O.orders.get(path);
}
export function feed(path, list, from) {
  if (from !== S.changes) return false;
  orderOf(path).isRead();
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

/* The items that a reword can belong to: those with its line. When none has
   it, those that have come since the list it was last looked up in and say the
   same, such as one ticked meanwhile, or say what was sent, while nobody knows
   what came of that. What stood `beside` its own in that list is another one. */
function candidates(edit, all) {
  const own = all.filter(item => item.line === edit.line), texts = [edit.from.text, isOpen(edit) ? edit.sent.text.trim() : null];
  return own.length ? own : all.filter(item => !edit.beside.has(item.line) && texts.includes(item.text));
}
/* The one it belongs to, never a guess. */
function itemOf(edit, all) {
  const found = candidates(edit, all);
  return found.length === 1 ? found[0] : null;
}
const linesOf = all => new Set(all.map(({line}) => line));
/* `edit` goes by this list from now on. */
function follow(edit, all) {
  const found = candidates(edit, all), [item] = found;
  edit.beside = linesOf(all.filter(other => !found.includes(other)));
  if (found.length === 1) Object.assign(edit, {line: item.line, from: {text: item.text}});
  return found.length === 1;
}
export const lineOf = ({line, before, text, after}) => line ?? `${before}${text}${after}`;
/* `sections` are the names of the note's headings. */
export const mayAdd = (path, {writable, sections}) => { O.adds.set(path, {writable, sections}); };
function take(path, {sections, writable}) {
  O.lists.set(path, {sections: sections.map(({name, items}) => ({name, items: items.map(item => ({...item, line: lineOf(item)}))})), writable});
  mayAdd(path, {writable, sections: sections.map(section => section.name)});
  const all = items(path);
  for (const edit of rewords(path)) follow(edit, all);
}

/* It was asked on an item, whose `id` it is, or by saving an `edit`. A list
   that is older than the one shown is left, and the view is read again. One
   that was read while this was on its way can be from before it: then it
   hasn't the line. */
async function change(path, request, {edit = null, id = null, text = request.text}, done) {
  const turn = orderOf(path).ask();
  S.changes++;
  if (edit) sending(edit);
  const said = await call("/api/objectives", {path, request});
  S.changes++;
  O.ticking.delete(id);
  if (edit) answered(edit, said);
  const made = said.state === "done", isNews = !!said.sections && orderOf(path).isNews(turn);
  if (made) {
    O.told = null;
    if (edit) saved(edit);
    for (const other of rewords(path)) if (other.line === request.line) other.line = said.line;
  }
  if (isNews || made && !items(path).some(({line}) => line === said.line)) take(path, said);
  if (made) {
    done(said.line);
    said.warnings.forEach(text => notify(text));
  } else {
    const why = said.state !== "changed" ? failure("Not saved", said, said.error ?? said.warnings[0] ?? said.state)
      : isTwice(request.line, items(path)) ? TWICE : CHANGED;
    if (edit) edit.told = why;
    else O.told = {path, id, name: few(text), text: why};
    if (!isDrawn(path, edit)) notify(`${few(text)}: ${why}`);
  }
  drawAnswer(edit);
  if (said.sections && !isNews) reload();
}
/* Why it failed stands in the view of its note. In one that shows neither the
   list nor the form, it is said at the foot, by some of its words. */
const isDrawn = (path, edit) => $("app").querySelector(edit ? `[data-k="${CSS.escape(`text ${edit.key}`)}"]` : `[data-path="${CSS.escape(path)}"]`);
const undo = (path, request, control, text) => ["Undo", () => change(path, request, {text}, line => passFocus(`${control} ${idOf(path, line)}`, request.line))];

function tick(path, item, done) {
  O.ticking.set(item.id, done);
  if (done) O.justTicked.add(`${path}\n${item.text}`);
  draw();
  change(path, {do: done ? "tick" : "untick", line: item.line}, item, line => {
    passFocus(`objective ${idOf(path, line)}`, item.id);
    notify(done ? "Ticked." : "Unticked.", ...undo(path, {do: done ? "untick" : "tick", line}, "objective", item.text));
  });
}
/* Undo puts it back over the item it stood before. */
function move(path, item, section, word) {
  const all = items(path), next = all.slice(all.findIndex(other => other.id === item.id) + 1).find(other => other.part === item.part && other.depth <= item.depth);
  O.menu = null;
  draw();
  change(path, {do: "move", line: item.line, section}, item, line =>
    passFocus(notify(`Moved to ${word}.`, ...undo(path, {do: "move", line, section: item.section, before: next?.line}, "menu", item.text)), item.id));
}
function reword(path, item, edit) {
  const {text} = edit.now;
  change(path, {do: "reword", line: edit.line, text}, {edit, text: item.text}, line => {
    passFocus(`menu ${idOf(path, line)}`, edit.key);
    notify("Reworded.", ...undo(path, {do: "reword", line, text: item.text}, "menu", text));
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
  const inView = [], parts = list.sections.map(({name}, part) => {
    const own = shown.filter(item => item.part === part), later = openOnly && NOT_NEXT.test(name ?? "");
    if (!own.length) return openOnly || name === null ? null : [h("h3", {}, name), h("p", {class: "small muted"}, "Nothing here.")];
    if (later) {
      if (own.some(isEdited)) S.open.add(`later ${keys[part]}`);
      if (S.open.has(`later ${keys[part]}`)) inView.push(...own);
      return fold(`later ${keys[part]}`, `${name}, ${own.length}`, own.map(show));
    }
    const [first, more] = openOnly ? limited(`objectives ${keys[part]}`, own, MAX_ITEMS, isEdited) : [own, null];
    inView.push(...first);
    return [name && !(openOnly && NOW.test(name)) ? h("h3", {}, name) : null, first.map(show), more];
  });
  return h("div", {class: "objectives", "data-path": path}, parts, all.length ? null : h("p", {class: "muted"}, "No objectives yet."),
    loose.map(edit => editForm(edit, {back: `add ${path}`, told: edit.told ?? (isTwice(edit.line, all) ? TWICE : CHANGED)}, field(edit, "text", "Objective"),
      list.writable ? h("div", {}, btn("Add as a new objective", () => add(path, edit), `new ${edit.key}`)) : null)),
    adder(path),
    O.told?.path === path && !inView.some(item => item.id === O.told.id) ? told(`${O.told.name}: `) : null);
}
const told = (name = "") => h("p", {class: "bad small", role: "status"}, `${name}${O.told.text}`);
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
/* While a person types, the list may be newer than the menu that they press:
   the form goes by the one that was drawn, and then by the newer. */
function menu(path, item, list) {
  const {id} = item, names = list.sections.map(section => section.name), isLater = LATER.test(item.section ?? "");
  const drawn = linesOf(items(path).filter(other => other.line !== item.line));
  const target = names.find(name => (isLater ? NOW : LATER).test(name ?? "")) ?? (isLater ? null : "Later"), word = isLater ? "Now" : "Later";
  const close = () => { O.menu = null; S.focus = `menu ${id}`; draw(); };
  const edit = () => {
    const all = items(path), form = {kind: "reword", path, line: item.line, from: {text: item.text}, beside: drawn};
    if (!follow(form, all)) {
      O.told = {path, id, name: few(item.text), text: isTwice(item.line, all) ? TWICE : CHANGED};
      return close();
    }
    O.menu = null;
    open(`reword ${++O.rewords}`, form.from, form);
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

/* `doc` is the server's last word, asked for at `mark`, and `gone` the projects that were in one before
   it and are in it no more: what was typed for one of them still shows. */
const V = {doc: null, mark: 0, error: null, gone: new Set()};
const projects = () => V.doc?.projects ?? [];
export const load = () => bring();
async function bring(limit = undefined) {
  const from = mark(), before = V.doc, wasError = V.error, said = await loading("objectives", read("/api/objectives", {}, limit));
  if (!said || from !== mark() || before && said.error && !said.status) return;
  V.error = said.error ?? null;
  if (said.error) return drawSoon();
  [V.doc, V.mark] = [said, from];
  const there = new Set(projects().map(project => project.path)), lost = (before?.projects ?? []).filter(({path}) => !there.has(path));
  for (const {path} of lost) V.gone.add(path);
  for (const project of projects()) {
    V.gone.delete(project.path);
    if (project.sections) feed(project.path, project, from);
  }
  if (lost.length) dropNow();
  else if (wasError || tagOf(said) !== tagOf(before ?? {})) drawSoon();
}
export const follows = () => [{name: "objectives", held: () => V.doc && V.mark !== mark() ? STALE : V.doc, load: bring, lost() {}}];
const openCount = ({path, sections}) => sections ? items(path).filter(item => !item.done).length : 0;
export function view(el) {
  if (!V.doc) {
    el.append(V.error ? h("p", {class: "bad", role: "alert"}, `The projects couldn't be loaded: ${V.error}.`) : h("p", {class: "small muted"}, "Loading"));
    return;
  }
  el.append(V.error ? h("p", {class: "bad small"}, `Not up to date: ${V.error}.`) : "", ...projects().map(project => h("section", {class: "card project-objectives"},
    h("div", {class: "row"}, h("h2", {}, h("i", {class: "tile", "aria-hidden": "true"}, (project.name || "?").slice(0, 1).toUpperCase()), " ",
      h("a", {href: address("project", project.path), "data-k": `objectives project ${project.path}`}, project.name)),
      openCount(project) ? h("span", {class: "mono muted"}, `${openCount(project)} open`) : null),
    project.error ? h("p", {class: "bad small"}, `Couldn't be read: ${project.error.replace(/\.$/, "")}.`) : block(project.path, true))),
  ...[...V.gone].flatMap(unsaved), projects().length ? "" : h("p", {class: "muted"}, "No project with objectives yet."));
}
export function band() {
  const read = projects().filter(project => project.sections);
  return {back: [["Home", address("home")]], name: "Objectives",
    counts: read.length ? [{label: "Open", value: read.reduce((sum, project) => sum + openCount(project), 0)}, {label: "Projects", value: read.length}] : []};
}
export const ready = () => !!(V.doc || V.error);
export const title = () => "Objectives";
