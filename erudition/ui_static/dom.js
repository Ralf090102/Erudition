/* Elements. Text only ever goes in as text: nothing on this page parses
   HTML. `data-k` names what can hold the focus, so a redraw gives it back. */

import {S, address, draw, edits, here, isChanged} from "./state.js";
import {unsure} from "./format.js";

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
/* Obsidian opens on the machine one sits at: its own copy of a note of
   another machine is named by the vault's folder and the path in it. */
export const inObsidian = ({open, path}, label, cls) => h("a", {class: cls,
  href: S.elsewhere ? `obsidian://open?vault=${encodeURIComponent(S.elsewhere.vault)}&file=${encodeURIComponent(path)}` : `obsidian://open?path=${encodeURIComponent(open)}`,
  "data-k": "obsidian", onclick: () => count("obsidian")}, S.elsewhere ? `${label} on this machine` : label);
/* In the place of a control that works at the machine itself only. */
export const doItThere = () => h("p", {class: "small muted"}, `Do this at ${S.elsewhere.host}.`);

/* Text cut after some lines. `fit` shows the button only where text is cut. */
export function cut(key, cls, ...kids) {
  const open = S.open.has(key);
  return [h("p", {class: open ? cls : `${cls} clamp`}, ...kids),
    h("button", {type: "button", class: "text small", "data-k": `more ${key}`, "aria-expanded": String(open), hidden: !open, onclick: () => flip(key)}, open ? "Less" : "More")];
}
export function flip(key) {
  S.open.has(key) ? S.open.delete(key) : S.open.add(key);
  draw();
}
export const isCut = el => el.scrollHeight > el.clientHeight + 1;
/* A part of the class "opens" shows one line until its button, the one with
   `aria-expanded`, opens it in place. The button is there while the line is cut
   or `data-more` says that something stands under it. One that is the line
   itself stays, and takes no press. */
function fitLine(part) {
  const line = part.querySelector(".clamp"), button = part.querySelector("button[aria-expanded]");
  if (!line || !button) return;
  const isMore = isCut(line) || "more" in part.dataset;
  if (!button.contains(line)) button.hidden = !isMore;
  else if (button !== document.activeElement) button.disabled = !isMore;
}
export function fit() {
  document.querySelectorAll(".opens").forEach(fitLine);
  for (const el of document.querySelectorAll("p.clamp:not(.opens *)")) el.nextElementSibling.hidden = !isCut(el);
  for (const el of document.querySelectorAll(".change")) {
    const more = el.querySelector("button");
    if (more && more.dataset.parts === "1") more.hidden = ![...el.querySelectorAll(".clamp")].some(isCut);
  }
}
/* `keep` says what is never left out, such as one being edited. */
export function limited(key, list, max, keep = () => false) {
  if (S.all.has(key) || list.length <= max) return [list, null];
  return [list.filter((one, at) => at < max || keep(one)), showAll(key, list.length)];
}
export const showAll = (key, count) => btn(`Show all (${count})`, () => { S.all.add(key); draw(); }, `all ${key}`, "text");

/* The click notes the state too: `toggle` comes later, and a redraw between
   the two would close it again. */
export function fold(key, head, body, props = {}) {
  const keep = isOpen => isOpen ? S.open.add(key) : S.open.delete(key);
  return h("details", {...props, open: S.open.has(key), ontoggle: event => { keep(event.target.open); fit(); }},
    h("summary", {"data-k": `fold ${key}`, onclick: event => keep(!event.currentTarget.parentElement.open)}, head), h("div", {}, body));
}

/* The form of an open edit: its text lives in the edit, so a redraw keeps
   it. Escape drops a changed text only after asking. Without `save` the text
   can only be copied. `back` gets the focus when the form closes. */
export const GONE = "This is gone. Your text is still here to copy.";
export function field(edit, name, label, props = {}) {
  const input = h(props.rows ? "textarea" : "input", {type: props.rows ? null : "text", ...props, "data-k": `${name} ${edit.key}`, "aria-label": label,
    oninput: event => { edit.now[name] = event.target.value; }});
  input.value = edit.now[name];
  return input;
}
export function editForm(edit, {save, word = "Save", back, told = edit.told}, ...kids) {
  const {key} = edit;
  edit.isGone = told === GONE;
  const drop = () => { edits.delete(key); S.focus = back; draw(); };
  const ask = asking => { edit.asking = asking; S.focus = asking ? `keep ${key}` : `${Object.keys(edit.now)[0]} ${key}`; draw(); };
  const onkeydown = event => {
    if (event.key !== "Escape" || event.isComposing || event.repeat) return;
    if (edit.asking || isChanged(edit)) ask(!edit.asking);
    else drop();
  };
  return h("form", {class: "edit", onkeydown, onsubmit: event => { event.preventDefault(); if (!edit.isSending) save?.(); }}, told ? h("p", {class: "bad small", role: "status"}, told) : null, kids,
    h("div", {class: "acts"}, edit.asking ? ["Drop what you typed?", btn("Drop it", drop, `drop ${key}`), btn("Keep writing", () => ask(false), `keep ${key}`)]
      : [save ? h("button", {class: "main", "data-k": `save ${key}`}, word) : null, btn(save ? "Cancel" : "Close", drop, `cancel ${key}`)]));
}

/* The command is for `host`, or for the machine whose page this is. For
   another one than the person sits at there is no button: what is copied is
   pasted here. */
export function copyButton(command, key, host = S.elsewhere?.host) {
  if (S.elsewhere && host !== S.elsewhere.visitor) return null;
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
    muted(here(panel.message)), panel.fix ? h("p", {}, h("code", {}, panel.fix), " ", copyButton(panel.fix, `fix ${key}`)) : null];
}
/* A whole view that couldn't be loaded. */
export const failed = (what, why, again) => [h("p", {class: "bad", role: "alert"}, what), muted(here(why)), h("p", {}, btn("Try again", again, "again"))];

const REASONS = {"changed elsewhere": "Changed elsewhere, try again", "changed since": "Changed since, try again"};
/* Why a change wasn't made: `not` is what it then is, such as "Not saved". */
export const failure = (not, {error, isLost}, why = error) => isLost ? `${unsure(not.replace("Not ", ""))}.` : `${not}: ${why.replace(/\.$/, "")}.`;
/* A refusal from the server as one sentence without its full stop. */
export function reason(said) {
  const text = said.replace(/\.$/, "");
  return REASONS[text] ?? (/required by this account's setup|written by bootstrap/.test(text) ? "Erudition needs this"
    : here(text.charAt(0).toUpperCase() + text.slice(1)));
}
