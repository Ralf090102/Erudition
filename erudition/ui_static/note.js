/* A note to read. The server sends a tree of `[tag, attrs, kids]`; only the
   tags and attributes below become elements, anything else leaves its text. */

import {S, address, drawSoon} from "./state.js";
import {h, title, muted, noteLink, inObsidian, fold, table, failed} from "./dom.js";
import {folderName, stem, when, dayOf, dayName, time} from "./format.js";
import {ask, call} from "./server.js";
import {block, feed, mark, listed, unsaved} from "./objectives.js";
import {changedHere} from "./thread.js";

const KEPT = 20, SAME_WRITE_MS = 120_000;
const WITH_OBJECTIVES = ["project", "area"];
const N = {asked: 0, notes: new Map(), error: null, images: new Map()};
const shown = () => N.notes.get(S.route.arg);

async function load() {
  const path = S.route.arg, turn = ++N.asked, from = mark(), before = shown(), wasError = N.error, list = listed(path);
  const note = await call("/api/note", {path});
  if (turn !== N.asked) return;
  N.error = note.error ? note : null;
  if (note.error && (S.gone || !note.status) && shown()) return;
  if (note.error) {
    N.notes.delete(path);
    return drawSoon();
  }
  note.text = JSON.stringify(note);
  const type = note.properties.find(([name]) => name === "type")?.[1];
  if (WITH_OBJECTIVES.includes(type)) {
    const read = await call("/api/objectives", {path: note.path});
    if (turn !== N.asked) return;
    note.objectives = !read.error && (feed(note.path, read, from) || !!block(note.path));
  }
  N.notes.delete(path);
  N.notes.set(path, note);
  if (N.notes.size > KEPT) N.notes.delete(N.notes.keys().next().value);
  if (wasError || note.text !== before?.text || note.objectives !== before.objectives || listed(path) !== list) drawSoon();
}
function enter(from) {
  N.error = null;
  if (from !== S.route.arg) {
    N.images.forEach(image => image.url && URL.revokeObjectURL(image.url));
    N.images.clear();
  }
  load();
}

/* --- the tree --- */

const PLAIN = new Set("h1 h2 h3 h4 h5 h6 p ul blockquote thead tbody tr strong em mark del code hr br".split(" "));
const ALIGNED = new Set(["left", "center", "right"]);
const WEB = /^(https?:\/\/|mailto:)/i;

const node = (tree, open) => typeof tree === "string" ? tree : element(tree, open);
const all = (kids, open) => kids.map(kid => node(kid, open));
const isTask = kids => kids[0]?.[0] === "check" || (kids[0]?.[0] === "p" && kids[0][2][0]?.[0] === "check");
const words = tree => typeof tree === "string" ? tree : tree[2].map(words).join("");

function element([tag, attrs, kids], open) {
  if (PLAIN.has(tag)) return h(tag, {}, all(kids, open));
  switch (tag) {
    case "ol": return h("ol", {start: Number.isInteger(attrs.start) ? attrs.start : null}, all(kids, open));
    case "li": return h("li", {class: isTask(kids) ? "task" : null}, all(kids, open));
    case "td": case "th": return h(tag, {class: ALIGNED.has(attrs.align) ? attrs.align : null}, all(kids, open));
    case "table": return h("div", {class: "wide", tabindex: 0, role: "region", "aria-label": "Table"}, h("table", {}, all(kids, open)));
    case "pre": return h("pre", {tabindex: 0}, h("code", {}, all(kids, open)));
    case "a": return WEB.test(attrs.href) ? h("a", {href: attrs.href, target: "_blank", rel: "noopener noreferrer"}, all(kids, open)) : all(kids, open);
    case "note": return h("a", {href: address("note", attrs.path, {at: attrs.at}), "data-k": `note ${attrs.path} ${attrs.at ?? ""}`}, all(kids, open));
    case "check": {
      const box = h("input", {type: "checkbox", disabled: true, "aria-label": attrs.done ? "Done" : "Open"});
      box.checked = attrs.done === true;
      return box;
    }
    case "image": return picture(attrs);
    case "gap": return h("div", {class: "gap"}, muted(`Only Obsidian can draw this (${attrs.what}). `, inObsidian(open, "Open in Obsidian")), h("pre", {tabindex: 0}, h("code", {}, all(kids, open))));
    default: return all(kids, open);
  }
}
/* An image needs the tab's key, so it is fetched, not linked, and takes the
   place of its name when it is there. */
function picture({path, alt}) {
  const image = N.images.get(path);
  if (image?.url) return h("img", {src: image.url, alt, onload: () => dispatchEvent(new Event("grown"))});
  if (!image) fetchImage(path);
  return h("span", {class: "small muted", "data-image": path, "data-alt": alt}, image?.failed ? `Image: ${alt || stem(path)} (it couldn't be shown)` : `Image: ${alt || stem(path)}`);
}
async function fetchImage(path) {
  const image = {};
  N.images.set(path, image);
  const answer = await ask(`/api/image?path=${encodeURIComponent(path)}`);
  const blob = answer?.ok ? await answer.blob().catch(() => null) : null;
  const url = blob && URL.createObjectURL(blob);
  image.url = url && await opens(url) ? url : null;
  image.failed = !image.url;
  if (N.images.get(path) !== image) return url && URL.revokeObjectURL(url);
  for (const el of document.querySelectorAll("[data-image]")) if (el.dataset.image === path) el.replaceWith(picture({path, alt: el.dataset.alt}));
}
const opens = url => new Promise(done => {
  const probe = new Image();
  probe.onload = () => done(true);
  probe.onerror = () => done(false);
  probe.src = url;
});

/* --- the page --- */

/* The note's own first heading is its title, so the name isn't said twice. */
function headed(note) {
  const own = note.blocks[0]?.[0] === "h1";
  return [title(own ? all(note.blocks[0][2], note.open) : note.title), own ? note.blocks.slice(1) : note.blocks];
}
/* In a project's note the list under "Objectives" is the one to tick. Text
   that stands there besides the list stays. */
function withObjectives(note, blocks) {
  if (!note.objectives) return all(blocks, note.open);
  const isEnd = tree => ["h1", "h2"].includes(tree[0]);
  const start = blocks.findIndex(tree => tree[0] === "h2" && words(tree).trim() === "Objectives");
  const live = [h("h2", {}, "Objectives"), block(note.path)];
  if (start < 0) return [live, all(blocks, note.open)];
  const length = blocks.slice(start + 1).findIndex(isEnd), end = length < 0 ? blocks.length : start + 1 + length;
  const rest = blocks.slice(start + 1, end).filter(tree => tree[0] !== "h3" && !onlyTasks(tree));
  return [all(blocks.slice(0, start), note.open), live, all(rest, note.open), all(blocks.slice(end), note.open)];
}
const onlyTasks = ([tag, , kids]) => ["ul", "ol"].includes(tag) && kids.every(item => isTask(item[2]) && item[2].every(kid => !["ul", "ol"].includes(kid[0]) || onlyTasks(kid)));

function changed(note) {
  const at = Date.parse(note.modified), here = Date.parse(changedHere(note.path) ?? ""), day = dayName(dayOf(new Date(at)));
  const said = ["Today", "Yesterday"].includes(day) ? `${day.toLowerCase()} ${time(note.modified)}` : when(note.modified);
  return `changed ${said}${Math.abs(here - at) < SAME_WRITE_MS ? " by this thread" : ""}`;
}
function view() {
  const note = shown(), back = h("button", {type: "button", "data-k": "back", onclick: () => dispatchEvent(new Event("goback"))}, backWord());
  if (!note) return [h("div", {class: "row"}, back), N.error ? [title(stem(S.route.arg)), N.error.status === 404 ? h("p", {class: "muted", role: "alert"}, `${N.error.error}.`)
    : failed("This note couldn't be loaded.", `${N.error.error}.`, load), unsaved(S.route.arg)] : [title(stem(S.route.arg)), muted("Loading")]];
  const [heading, blocks] = headed(note);
  return [h("div", {class: "row"}, back, inObsidian(note.open, "Open in Obsidian", "button")),
    h("article", {class: "card note"}, heading, muted([folderName(note.folder), changed(note)].filter(Boolean).join(" · ")),
      note.properties.length ? fold(`properties ${note.path}`, `Properties, ${note.properties.length}`, table(note.properties.map(([name, value]) => [name, value])), {class: "small"}) : null,
      h("div", {class: "text"}, withObjectives(note, blocks)),
      note.cut ? muted("This note is long, so only its start is shown.") : null,
      note.linked_from.length ? h("section", {id: "linked"}, h("h2", {}, "Linked from"), h("ul", {class: "bare"}, note.linked_from.map(link => h("li", {}, noteLink(link, link.title))))) : null)];
}
function backWord() {
  const {from} = S.entry ?? {};
  return {thread: "Back to the thread", home: "Back to Home", search: "Back to the search", memories: "Back to the memories", note: "Back"}[from ?? (S.thread ? "thread" : "home")];
}
/* The heading a link leads to, if the note has it. */
export function headingAt(name) {
  const same = text => text.replace(/\s+/g, " ").trim().toLowerCase();
  return [...document.querySelectorAll(".note .text :is(h1, h2, h3, h4, h5, h6)")].find(el => same(el.textContent) === same(name));
}
export default {load, view, enter, ready: () => !!(shown() || N.error), title: () => shown()?.title ?? stem(S.route.arg)};
