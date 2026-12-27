/* A note to read. The server sends a tree of `[tag, attrs, kids]`; only the
   tags and attributes below become elements, anything else leaves its text. */

import {S, address, routeOf, drawSoon} from "./state.js";
import {h, title, muted, bad, noteLink, inObsidian, fold, table, failed} from "./dom.js";
import {folderName, stem, when, dayOf, dayName, time} from "./format.js";
import {READ_MS, ask, isOutdated, read, tagOf} from "./server.js";
import {loading, dropNow, STALE} from "./live.js";
import {block, feed, mark, listed, unsaved} from "./objectives.js";
import {changedHere} from "./thread.js";

const KEPT = 20, SAME_WRITE_MS = 120_000;
const WITH_OBJECTIVES = ["project", "area"];
const GONE = {error: "There is nothing here to show: no such file, or no access to it", status: 404}, NOT_THERE = [400, 404];
const N = {notes: new Map(), error: null, images: new Map(), long: new Map(), landed: null, landing: false};
const shown = () => N.notes.get(S.route.arg);
const typeOf = note => note.properties.find(([name]) => name === "type")?.[1];

async function load(limit = undefined) {
  const path = S.route.arg, from = mark(), before = shown(), wasError = N.error, list = listed(path);
  const note = await loading(topicOf(path), read("/api/note", {path}, limit));
  if (!note || from !== mark() || S.route.name !== "note" || S.route.arg !== path || before && note.error && !note.status) return;
  N.error = note.error ? note : null;
  if (NOT_THERE.includes(note.status)) N.notes.delete(path);
  if (note.error) return drawSoon();
  if (note.objectives) feed(note.path, note.objectives, from);
  note.mark = from;
  N.notes.delete(path);
  N.notes.set(path, note);
  if (N.notes.size > KEPT) N.notes.delete(N.notes.keys().next().value);
  if (wasError || tagOf(note) !== tagOf(before ?? {}) || listed(path) !== list) drawSoon();
}
const topicOf = path => `note:${path}`;
/* An address without a path names no note to ask about. */
const follows = () => !S.route.arg ? [] : [{name: topicOf(S.route.arg), held: () => shown() && shown().mark !== mark() ? STALE : shown(), load, lost: () => {
  N.notes.delete(S.route.arg);
  N.error = GONE;
  dropNow();
}}];
function enter(from, fresh) {
  N.error = null;
  remember(fresh);
  if (from !== S.route.arg) dropImages();
  load();
}
export function dropImages() {
  N.images.forEach(image => image.url && URL.revokeObjectURL(image.url));
  N.images.clear();
}

/* --- the tree --- */

const PLAIN = new Set("h1 h2 h3 h4 h5 h6 p ul blockquote thead tbody tr strong em mark del code hr br".split(" "));
const ALIGNED = new Set(["left", "center", "right"]);
const WEB = /^(https?:\/\/|mailto:)/i;

const node = (tree, note) => typeof tree === "string" ? tree : element(tree, note);
const all = (kids, note) => glued(kids.map(kid => node(kid, note)));
/* Code and the stop after it stay on one line: a comma never starts one (F10). */
const STOP = /^[,.;:!?)\]]+/;
function glued(nodes) {
  const out = [];
  for (const one of nodes) {
    const before = out.at(-1), stop = typeof one === "string" && STOP.exec(one);
    if (stop && before instanceof Element && before.tagName === "CODE") {
      out[out.length - 1] = h("span", {class: "glued"}, before, stop[0]);
      out.push(one.slice(stop[0].length));
    } else {
      out.push(one);
    }
  }
  return out;
}
/* A kid is a tag's node or a bare string, whose first letter is no tag. */
const isTag = (kid, tag) => Array.isArray(kid) && kid[0] === tag;
const isTask = kids => isTag(kids[0], "check") || (isTag(kids[0], "p") && isTag(kids[0][2][0], "check"));
const startOf = attrs => Number.isInteger(attrs.start) ? attrs.start : null;
const words = tree => typeof tree === "string" ? tree : tree[2].map(words).join("");

function element([tag, attrs, kids], note) {
  if (PLAIN.has(tag)) return h(tag, {}, all(kids, note));
  switch (tag) {
    case "ol": return h("ol", {start: startOf(attrs)}, all(kids, note));
    case "li": return h("li", {class: isTask(kids) ? "task" : null}, all(kids, note));
    case "td": case "th": return h(tag, {class: ALIGNED.has(attrs.align) ? attrs.align : null}, all(kids, note));
    case "table": return h("div", {class: "wide", tabindex: 0, role: "region", "aria-label": "Table"}, h("table", {}, all(kids, note)));
    case "pre": return h("pre", {tabindex: 0}, h("code", {}, all(kids, note)));
    case "a": return WEB.test(attrs.href) ? h("a", {href: attrs.href, target: "_blank", rel: "noopener noreferrer"}, all(kids, note)) : all(kids, note);
    case "note": return h("a", {href: address("note", attrs.path, {at: attrs.at}), "data-k": `note ${attrs.path} ${attrs.at ?? ""}`}, all(kids, note));
    case "check": {
      const box = h("input", {type: "checkbox", disabled: true, "aria-label": attrs.done ? "Done" : "Open"});
      box.checked = attrs.done === true;
      return box;
    }
    case "image": return picture(attrs);
    case "gap": return h("div", {class: "gap"}, muted(`Only Obsidian can draw this (${attrs.what}). `, inObsidian(note, "Open in Obsidian")), h("pre", {tabindex: 0}, h("code", {}, all(kids, note))));
    default: return all(kids, note);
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
  const answer = await ask(`/api/image?path=${encodeURIComponent(path)}`, undefined, {limit: READ_MS});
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
  return [title(own ? all(note.blocks[0][2], note) : note.title), own ? note.blocks.slice(1) : note.blocks];
}
/* In a project's note the list under "Objectives" is the one to tick. Text
   that stands there besides the list stays. */
function withObjectives(note, blocks) {
  if (!note.objectives) return all(blocks, note);
  const live = [h("h2", {}, "Objectives"), block(note.path)], [start, end] = objectivesAt(blocks);
  if (start < 0) return [live, all(blocks, note)];
  const rest = blocks.slice(start + 1, end).filter(tree => tree[0] !== "h3" && !onlyTasks(tree));
  return [all(blocks.slice(0, start), note), live, all(rest, note), all(blocks.slice(end), note)];
}
function objectivesAt(blocks) {
  const start = blocks.findIndex(tree => tree[0] === "h2" && words(tree).trim() === "Objectives");
  const length = blocks.slice(start + 1).findIndex(tree => ["h1", "h2"].includes(tree[0]));
  return [start, length < 0 ? blocks.length : start + 1 + length];
}
/* The peek's: the note's own list under "Objectives" without its boxes,
   what is done struck through as in the list to tick. */
function toRead(note, blocks) {
  const [start, end] = WITH_OBJECTIVES.includes(typeOf(note)) ? objectivesAt(blocks) : [-1, -1];
  return glued(blocks.map((tree, at) => start >= 0 && at > start && at < end ? unboxed(tree, note) : node(tree, note)));
}
const isList = tree => ["ul", "ol"].includes(tree[0]);
const unboxed = (tree, note) => isList(tree) ? h(tree[0], {start: startOf(tree[1])}, tree[2].map(item => unboxedItem(item[2], note))) : node(tree, note);
function unboxedItem(kids, note) {
  const flat = isTag(kids[0], "p") ? [...kids[0][2], ...kids.slice(1)] : kids, box = isTag(flat[0], "check") ? flat[0] : null;
  const own = flat.filter(kid => kid !== box && !isList(kid)), done = box?.[1].done === true;
  return h("li", {class: done ? "done" : null}, h("div", {}, done ? h("span", {class: "unseen"}, "Done: ") : null, all(own, note)), flat.filter(isList).map(list => unboxed(list, note)));
}
const onlyTasks = ([tag, , kids]) => ["ul", "ol"].includes(tag) && kids.every(item => isTask(item[2]) && item[2].every(kid => !["ul", "ol"].includes(kid[0]) || onlyTasks(kid)));

function changed(note) {
  const at = Date.parse(note.modified), here = Date.parse(changedHere(note.path) ?? ""), day = dayName(dayOf(new Date(at)));
  const said = ["Today", "Yesterday"].includes(day) ? `${day.toLowerCase()} ${time(note.modified)}` : when(note.modified);
  return `changed ${said}${Math.abs(here - at) < SAME_WRITE_MS ? " by this thread" : ""}`;
}
function view() {
  const note = shown();
  if (!note) return [title(stem(S.route.arg)), N.error ? [refusal(N.error, () => load()), unsaved(S.route.arg)] : muted("Loading")];
  const {heading, blocks, text, properties, lost, isFound, cut} = drawn(note, S.route.params, withObjectives);
  if (isFound) land();
  const article = h("article", {class: "card note"}, h("div", {class: "row"}, h("div", {}, heading), inObsidian(note, "Open in Obsidian", "button")),
    muted([folderName(note.folder), changed(note)].filter(Boolean).join(" · ")), lost, properties, text, cut,
    note.linked_from.length ? h("section", {id: "linked"}, h("h2", {}, "Linked from"), h("ul", {class: "bare"}, note.linked_from.map(link => h("li", {}, noteLink(link, link.title))))) : null);
  return [N.error ? bad(`Not up to date: ${N.error.error}.`) : null, h("div", {class: "reading"}, article, contents(note.path, blocks))].filter(Boolean);
}
/* Why there is no note to show. */
export const refusal = ({error, status}, again) => status === 404 ? h("p", {class: "muted", role: "alert"}, `${error}.`) : failed("This note couldn't be loaded.", `${error}.`, again);
/* The parts of a note, for its view and for the peek. `params` is what a
   search asks to show: `find` its words, `line` the line that held them. */
export function drawn(note, params, body = toRead) {
  const [heading, blocks] = headed(note), text = h("div", {class: "text"}, body(note, blocks));
  const propertiesKey = `properties ${note.path}`, find = params.get("find"), line = params.get("line") ?? "";
  const properties = note.properties.length ? fold(propertiesKey, `Properties, ${note.properties.length}`, table(note.properties.map(([name, value]) => [name, value])), {class: "small"}) : null;
  /* A match in the frontmatter is among the properties, which open to show it. */
  const inProperties = find && !marked(text, find, line) && properties && marked(properties, find, line);
  if (inProperties) {
    S.open.add(propertiesKey);
    properties.open = true;
  }
  const isFound = !!find && (!!inProperties || !!text.querySelector(".found"));
  const lost = find && !isFound ? h("p", {class: "small muted", role: "status"},
    `\u201c${find}\u201d isn't in ${note.cut ? "the part of this note shown here" : "this note now: it changed after the search"}.`) : null;
  return {heading, blocks, text, properties, inProperties: !!inProperties, lost, isFound, cut: note.cut ? muted("This note is long, so only its start is shown.") : null};
}

/* --- a long note's contents: its h2 and h3, shown once the note is over
   three screens tall --- */

const SCREENS = 3;
function contents(path, blocks) {
  const heads = blocks.filter(tree => tree[0] === "h2" || tree[0] === "h3").map(tree => [tree[0], words(tree).trim()]).filter(([, name]) => name);
  if (heads.length < 2) return null;
  const nav = h("nav", {class: "contents vr", "aria-label": "Contents", "data-path": path, hidden: N.long.get(path) !== true},
    h("p", {class: "mono muted"}, "Contents"),
    h("ul", {class: "bare"}, heads.map(([tag, name]) => h("li", {class: tag}, h("a", {href: address("note", path, {at: name}), "data-k": `contents ${name}`,
      onclick: event => jump(event, name)}, name)))));
  requestAnimationFrame(() => measure(path, nav));
  return nav;
}
function measure(path, nav) {
  const article = document.querySelector(".reading .note");
  if (!article || !nav.isConnected) return;
  const isLong = article.offsetHeight > SCREENS * innerHeight;
  N.long.set(path, isLong);
  nav.hidden = !isLong;
}
/* A window that grows or shrinks changes what three screens are. */
addEventListener("resize", () => requestAnimationFrame(() => {
  const nav = document.querySelector(".reading nav.contents");
  if (nav) measure(nav.dataset.path, nav);
}));
/* A heading of this note is shown where it is; the address stays. */
function jump(event, name) {
  const heading = headingAt(name);
  if (!heading || event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  heading.tabIndex = -1;
  heading.scrollIntoView();
  heading.focus({preventScroll: true});
}

/* --- a search's line: the block that holds it, its words marked, scrolled
   to once a visit --- */

const folded = text => text.normalize("NFD").replace(/\p{M}/gu, "");
const plainWords = text => folded(text).toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
const BLOCKS = "p, li, td, th, h2, h3, h4, h5, h6, pre, .objective > label";
const escaped = word => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
/* Of the blocks that hold every word asked, the narrowest that holds the
   line's words (less its ends, which a cut may have left short), else the
   narrowest of them. */
function marked(text, query, line) {
  const asked = [...new Set(plainWords(query))];
  if (!asked.length) return null;
  const lineWords = plainWords(line), inner = lineWords.length > 2 ? lineWords.slice(1, -1) : lineWords;
  const blocks = [...text.querySelectorAll(BLOCKS)].map(el => [el, ` ${plainWords(ownText(el).map(node => node.textContent).join("")).join(" ")} `]);
  const holding = blocks.filter(([, said]) => asked.every(word => said.includes(` ${word}`)));
  const byLine = inner.length ? holding.filter(([, said]) => said.includes(` ${inner.join(" ")} `)) : [];
  const candidates = byLine.length ? byLine : holding;
  const chosen = candidates.sort(([, a], [, b]) => a.length - b.length)[0]?.[0];
  if (!chosen) return null;
  chosen.classList.add("found");
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}])(?:${asked.map(escaped).join("|")})`, "giu");
  for (const node of ownText(chosen)) {
    const own = node.textContent, said = folded(own);
    if (said.length !== own.length) continue;
    const parts = [];
    let at = 0;
    for (const hit of said.matchAll(pattern)) {
      parts.push(own.slice(at, hit.index), h("mark", {}, own.slice(hit.index, hit.index + hit[0].length)));
      at = hit.index + hit[0].length;
    }
    if (parts.length) node.replaceWith(...parts, own.slice(at));
  }
  return chosen;
}
/* The note's own text in `el`: an image's name, shown until the image
   comes, isn't, and neither is what only assistive tech reads. */
function ownText(el) {
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), nodes = [];
  for (let node = walker.nextNode(); node; node = walker.nextNode()) if (!node.parentElement.closest("[data-image], .unseen")) nodes.push(node);
  return nodes;
}
/* Until the reader moves, an image that arrives above the line doesn't move it away. */
function land() {
  if (N.landed === S.entry?.id) return;
  N.landed = S.entry?.id;
  toLine();
}
export function toLine() {
  N.landing = true;
  setTimeout(toFound);
}
const toFound = () => document.querySelector(".found")?.scrollIntoView({block: "center"});
addEventListener("grown", () => { if (N.landing) toFound(); });
for (const moved of ["wheel", "pointerdown", "keydown", "touchstart"]) addEventListener(moved, () => { N.landing = false; }, {passive: true, capture: true});

/* --- the way back (R2): the band names the view this note was opened from,
   and following it goes back to it as it was --- */

const PLACES = {home: "Home", thread: "Thread", search: "Search", memories: "Memories", log: "Log", health: "Health", waiting: "Waiting on you",
  objectives: "Objectives", settings: "Settings"};
let left = "#/";
addEventListener("hashchange", event => { left = new URL(event.oldURL).hash || "#/"; }, true);
/* A note goes by its title while the page holds it and the account's rights are
   the same, and else by its file. The history keeps no title: it would name on
   what the account lost. */
function placeOf(hash) {
  const route = routeOf(hash);
  if (route.name === "note") return !isOutdated() && N.notes.get(route.arg)?.title || stem(route.arg);
  if (route.name === "project") return stem(route.arg);
  return PLACES[route.name] ?? "Back";
}
/* `fresh`: this visit is a new step in the tab's history, so the step
   before it is where it came from. */
function remember(fresh) {
  if (!fresh || S.route.name !== "note" || !S.entry?.from) return;
  S.entry.back = {hash: left};
  history.replaceState(S.entry, "");
}
function band() {
  const back = S.route.name === "note" ? S.entry?.back : null;
  const crumbs = [["Home", address("home")]];
  if (back && back.hash !== address("home")) crumbs.push([placeOf(back.hash), back.hash]);
  return {back: crumbs, place: "Note"};
}
document.addEventListener("click", event => {
  const link = event.target.closest?.("#bar .crumbs a"), back = S.entry?.back;
  if (!link || !back || S.route.name !== "note" || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  if (link.getAttribute("href") !== back.hash) return;
  event.preventDefault();
  dispatchEvent(new Event("goback"));
}, true);

/* The heading a link leads to, if the note has it. */
export function headingAt(name) {
  const same = text => text.replace(/\s+/g, " ").trim().toLowerCase();
  return [...document.querySelectorAll(".note .text :is(h1, h2, h3, h4, h5, h6)")].find(el => same(el.textContent) === same(name));
}
export default {load: () => load(), follows, view, enter, band, ready: () => !!(shown() || N.error), title: () => shown()?.title ?? stem(S.route.arg)};
