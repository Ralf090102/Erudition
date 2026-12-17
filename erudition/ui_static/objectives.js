/* The objectives of a project or area note: tick, add, reword, move. A
   change names its item by the line shown here; one that someone else
   changed first comes back as it is now. A list read before a change is
   older than the change, so `feed` refuses it (`mark` says when it began). */

import {S, draw} from "./state.js";
import {h, btn, limited, lineForm, fold} from "./dom.js";
import {plain} from "./format.js";
import {call} from "./server.js";
import {notify} from "./toasts.js";

const MAX_ITEMS = 8;
const CHANGED = "This changed meanwhile.";
const O = {lists: new Map(), ticking: new Map(), justTicked: new Set(), menu: null, edit: null, told: null};
const LATER = /^later$/i, NOW = /^now$/i;

export const mark = () => S.changes;
export function feed(path, list, from) {
  if (from !== S.changes) return false;
  O.lists.set(path, list);
  return true;
}
export function leave() {
  O.justTicked.clear();
  O.menu = O.told = null;
}

const items = list => list.sections.flatMap(section => section.items.map(item => ({...item, section: section.name})));
const keyOf = (path, item) => `${path}\n${item.line}`;

async function change(path, request, at, done) {
  S.changes++;
  const said = await call("/api/objectives", {path, request});
  S.changes++;
  O.ticking.delete(`${path}\n${request.line}`);
  if (said.sections) O.lists.set(path, {sections: said.sections, writable: said.writable});
  if (said.state === "done") {
    O.told = null;
    if (O.edit?.kind === request.do) O.edit = null;
    done(items(O.lists.get(path)));
    said.warnings.forEach(text => notify(text));
  } else {
    const why = said.state === "changed" ? CHANGED : `Not saved: ${said.error ?? (said.warnings[0] ?? said.state).replace(/\.$/, "")}.`;
    O.told = {path, at, text: why};
    const now = said.sections && items(O.lists.get(path))[at];
    if (O.edit?.kind === "reword" && O.edit.at === at && now) O.edit.line = now.line;
  }
  draw();
}
const undo = (path, request, at) => ["Undo", () => change(path, request, at, () => {})];

function tick(path, item, at, done) {
  O.ticking.set(keyOf(path, item), done);
  if (done) O.justTicked.add(`${path}\n${item.text}`);
  draw();
  change(path, {do: done ? "tick" : "untick", line: item.line}, at, now =>
    notify(done ? "Ticked." : "Unticked.", ...undo(path, {do: done ? "untick" : "tick", line: now[at].line}, at)));
}
function move(path, item, at, section, word) {
  O.menu = null;
  change(path, {do: "move", line: item.line, section}, at, now => {
    const landed = now.filter(other => other.section === section).at(-1) ?? item;
    notify(`Moved to ${word}.`, ...undo(path, {do: "move", line: landed.line, section: item.section}, at));
  });
}

/* --- drawing. `openOnly` leaves out what is done and folds what is for later. --- */

export function block(path, openOnly = false) {
  const list = O.lists.get(path);
  if (!list) return null;
  const all = items(list).map((item, at) => ({...item, at, done: O.ticking.get(keyOf(path, item)) ?? item.done}));
  const shown = openOnly ? all.filter(item => !item.done || O.justTicked.has(`${path}\n${item.text}`)) : all;
  const names = list.sections.map(section => section.name), show = item => itemRow(path, item, list);
  const parts = names.map(name => {
    const own = shown.filter(item => item.section === name), later = openOnly && LATER.test(name ?? "");
    if (!own.length) return openOnly || name === null ? null : [h("h3", {}, name), h("p", {class: "small muted"}, "Nothing here.")];
    if (later) return fold(`later ${path}`, `${name}, ${own.length}`, own.map(show));
    const [first, more] = openOnly ? limited(`objectives ${path} ${name}`, own, MAX_ITEMS) : [own, null];
    return [name && !(openOnly && NOW.test(name)) ? h("h3", {}, name) : null, first.map(show), more];
  });
  return h("div", {class: "objectives"}, parts,
    all.length ? null : h("p", {class: "muted"}, "No objectives yet."), list.writable ? adding(path, names) : null,
    O.told?.path === path && !all.some(item => item.at === O.told.at) ? told() : null);
}
const told = () => h("p", {class: "bad small", role: "status"}, O.told.text);

function itemRow(path, item, list) {
  const key = `${path} ${item.at}`, words = plain(item.text), editing = O.edit?.path === path && O.edit.kind === "reword" && O.edit.at === item.at;
  const box = h("input", {type: "checkbox", "data-k": `objective ${key}`, disabled: !list.writable || O.ticking.has(keyOf(path, item)),
    onchange: event => tick(path, item, item.at, event.target.checked)});
  box.checked = item.done;
  return h("div", {class: `objective in${Math.min(item.depth, 3)}${item.done ? " done" : ""}`},
    h("label", {}, box, h("span", {}, words)),
    list.writable ? h("button", {type: "button", class: "dots", "data-k": `menu ${key}`, "aria-label": `Change: ${words.slice(0, 60)}`, "aria-expanded": String(O.menu === key),
      onclick: () => { O.menu = O.menu === key ? null : key; draw(); }}, "⋯") : null,
    O.menu === key && !editing ? menu(path, item, list, key) : null,
    editing ? lineForm(`reword ${key}`, "Objective", O.edit, () => change(path, {do: "reword", line: O.edit.line, text: O.edit.text}, item.at, now =>
      notify("Reworded.", ...undo(path, {do: "reword", line: now[item.at].line, text: item.text}, item.at))), () => closeEdit(`menu ${key}`)) : null,
    O.told?.path === path && O.told.at === item.at ? told() : null);
}
function menu(path, item, list, key) {
  const names = list.sections.map(section => section.name), isLater = LATER.test(item.section ?? "");
  const target = names.find(name => (isLater ? NOW : LATER).test(name ?? "")) ?? (isLater ? null : "Later"), word = isLater ? "Now" : "Later";
  const close = () => { O.menu = null; S.focus = `menu ${key}`; draw(); };
  return h("div", {class: "acts", onkeydown: event => { if (event.key === "Escape") close(); }},
    btn("Reword", () => { O.menu = null; O.edit = {path, kind: "reword", at: item.at, line: item.line, text: item.text}; S.focus = `reword ${key}`; draw(); }, `do reword ${key}`),
    btn(`Move to ${word}`, () => move(path, item, item.at, target, word), `do move ${key}`));
}
function closeEdit(focus) {
  O.edit = O.told = null;
  S.focus = focus;
  draw();
}
function adding(path, names) {
  const key = `add ${path}`, section = names.find(name => NOW.test(name ?? "")) ?? null;
  if (O.edit?.path !== path || O.edit.kind !== "add") {
    return btn("Add an objective", () => { O.edit = {path, kind: "add", text: ""}; S.focus = `new ${key}`; draw(); }, key, "text");
  }
  return lineForm(`new ${key}`, "New objective", O.edit, () => {
    if (!O.edit.text.trim()) return closeEdit(key);
    change(path, {do: "add", text: O.edit.text, section}, -1, () => { S.focus = key; });
  }, () => closeEdit(key), "Add");
}
