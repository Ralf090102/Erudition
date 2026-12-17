/* Elements. Text only ever goes in as text: nothing on this page parses
   HTML. `data-k` names what can hold the focus, so a redraw gives it back. */

import {S, address, draw} from "./state.js";
import {plural} from "./format.js";

const SVG = "http://www.w3.org/2000/svg";
const SHAPES = new Set(["svg", "line", "polyline"]);

export function h(tag, props = {}, ...kids) {
  const el = SHAPES.has(tag) ? document.createElementNS(SVG, tag) : document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name.startsWith("on")) el.addEventListener(name.slice(2), value);
    else if (value !== false && value != null) el.setAttribute(name, value === true ? "" : value);
  }
  el.append(...kids.flat(Infinity).filter(kid => kid != null && kid !== false && kid !== ""));
  return el;
}
export const btn = (label, onclick, key, cls) => h("button", {type: "button", class: cls, "data-k": key, onclick}, label);
export const muted = (...kids) => h("p", {class: "small muted"}, ...kids);
export const bad = (...kids) => h("p", {class: "bad small"}, ...kids);
export const tag = account => account && account !== "personal" ? [" ", h("span", {class: "tag"}, account)] : null;
export const title = (...kids) => h("h1", {tabindex: -1, "data-k": "title"}, ...kids);
export const card = (id, ...kids) => h("section", {id, class: "card"}, ...kids);
export const row = (left, right) => h("div", {class: "row"}, h("div", {}, left), h("span", {class: "small muted"}, right));
export const table = rows => h("table", {}, h("tbody", {}, rows.map(cells => h("tr", {}, cells.map(cell => h("td", {}, cell))))));

/* `note` is a path, a `{path}`, or null for one the reader may not open. */
export function noteLink(note, ...kids) {
  const path = note?.path ?? note;
  return path ? h("a", {href: address("note", path), "data-k": `note ${path}`}, ...kids) : kids;
}
export const count = what => dispatchEvent(new CustomEvent("counted", {detail: what}));
export const inObsidian = (open, label, cls) => h("a", {class: cls, href: `obsidian://open?path=${encodeURIComponent(open)}`,
  "data-k": "obsidian", onclick: () => count("obsidian")}, label);

/* Text cut after some lines. `fit` shows the button only where text is cut. */
export function cut(key, cls, ...kids) {
  const open = S.open.has(key);
  return [h("p", {class: open ? cls : `${cls} clamp`}, ...kids),
    h("button", {type: "button", class: "text small", "data-k": `more ${key}`, hidden: !open, onclick: () => flip(key)}, open ? "Less" : "More")];
}
export function flip(key) {
  S.open.has(key) ? S.open.delete(key) : S.open.add(key);
  draw();
}
export const isCut = el => el.scrollHeight > el.clientHeight + 1;
export function fit() {
  for (const el of document.querySelectorAll("p.clamp")) el.nextElementSibling.hidden = !isCut(el);
  for (const el of document.querySelectorAll(".change")) {
    const more = el.querySelector("button");
    if (more && more.dataset.parts === "1") more.hidden = ![...el.querySelectorAll(".clamp")].some(isCut);
  }
}
export function limited(key, list, max) {
  if (S.all.has(key) || list.length <= max) return [list, null];
  return [list.slice(0, max), showAll(key, list.length)];
}
export const showAll = (key, count) => btn(`Show all (${count})`, () => { S.all.add(key); draw(); }, `all ${key}`, "text");

export function fold(key, head, body, props = {}) {
  return h("details", {...props, open: S.open.has(key), ontoggle: event => { event.target.open ? S.open.add(key) : S.open.delete(key); fit(); }},
    h("summary", {"data-k": `fold ${key}`}, head), h("div", {}, body));
}

/* A one-line form: the text lives in `edit.text`, so a redraw keeps it. */
export function lineForm(key, label, edit, save, close, word = "Save") {
  const input = h("input", {type: "text", "data-k": key, "aria-label": label, oninput: event => { edit.text = event.target.value; }});
  input.value = edit.text;
  return h("form", {class: "edit", onsubmit: event => { event.preventDefault(); save(); }, onkeydown: event => { if (event.key === "Escape") close(); }},
    input, h("div", {class: "acts"}, h("button", {class: "main", "data-k": `save ${key}`}, word), btn("Cancel", close, `cancel ${key}`)));
}

export function copyButton(command, key) {
  return btn("Copy command", async event => {
    const button = event.currentTarget;
    try {
      await navigator.clipboard.writeText(command);
      button.textContent = "Copied";
    } catch {
      button.textContent = "Couldn't copy";
    }
    setTimeout(() => { button.textContent = "Copy command"; }, 2000);
  }, key);
}
/* A part of the page that is off or couldn't be built. */
export function stateText(panel, key) {
  return [h("p", {class: panel.state === "error" ? "bad" : "muted"}, panel.state === "error" ? "This part couldn't be read." : "Off."),
    muted(panel.message), panel.fix ? h("p", {}, h("code", {}, panel.fix), " ", copyButton(panel.fix, `fix ${key}`)) : null];
}
/* A whole view that couldn't be loaded. */
export const failed = (what, why, again) => [h("p", {class: "bad", role: "alert"}, what), muted(why), h("p", {}, btn("Try again", again, "again"))];
export const commits = n => plural(n, "commit");
