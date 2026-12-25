/* How a thread's context came to hold what it holds, in the place of what
   fills it: its turns, the newest first, and in each its items in the order
   they came in, every one with what brought it in. A file named by an
   earlier item is likely what led there; that is a guess and says so. Under
   a subagent's result stands the window of its own: what filled that one
   never came into this context. */

import {S, address, draw} from "./state.js";
import {h, btn, muted, flip, failed} from "./dom.js";
import {plural, stem, tokens, unique, when} from "./format.js";
import {SMALL, base, baseName, named, nameOf} from "./context.js";

const GUESS = "\u2248", BETWEEN = " \u00b7 ";
const total = items => items.reduce((all, item) => all + item.tokens, 0);
const size = n => [h("span", {class: "num"}, tokens(n)), h("span", {class: "mark", title: "Erudition's estimate"}, GUESS)];
/* A path the page can open: a note's, as the vault has it. Any other is
   absolute, begins with `./` in the thread's own checkout, or stands for one
   the viewer may not know. */
const isNote = path => /\.md$/i.test(path) && !/^(?:[\\/~]|\.\/|[A-Za-z]:)/.test(path);
const twisty = (key, isOpen, onclick, ...kids) => h("button", {type: "button", class: "twisty", "aria-expanded": String(isOpen), "data-k": key, onclick},
  h("span", {class: "chevron", "aria-hidden": "true"}), kids);

/* `tree` is `/api/load-tree`'s, undefined while it wasn't read yet; `error`
   why the last asking failed, `again` asks once more. */
export function howItGotHere(context, {tree, error}, again, swap) {
  return h("section", {class: "fills how rt", id: "fills", "aria-label": "How it got here"},
    h("div", {class: "section-head"}, h("h2", {class: "section-label"}, "How it got here"), h("div", {}, swap)),
    error ? failed("How it got here couldn't be read.", `${error}.`, again) : null,
    tree ? turns(tree, base(context)) : error ? null : muted(tree === undefined ? "Reading how it got here\u2026" : "How it got here isn't known right now."));
}

function turns(tree, whole) {
  const keys = unique(tree.turns.map(turn => `how ${turn.kind} ${turn.at}`).reverse()).reverse();
  const newest = Math.max(tree.turns.findIndex(turn => turn.running || turn.items.some(item => !ASKED.has(item.by))), 0);
  return [h("ul", {class: "tree groups", "aria-label": "Turn by turn"}, tree.turns.map((turn, at) => turnRow(turn, keys[at], at === newest, whole))),
    tree.earlier ? muted(`${plural(tree.earlier, "earlier turn")} not listed`) : null,
    tree.others ? h("ul", {class: "tree groups others", "aria-label": "Other subagents"}, others(tree.others)) : null,
    tree.compacted_subagents ? muted(`${plural(tree.compacted_subagents, "subagent")} from before the last compaction ${tree.compacted_subagents === 1 ? "isn't" : "aren't"} listed`) : null,
    h("p", {class: "small muted key"}, `${GUESS} is Erudition's guess: a file named earlier is likely what led there. What a subagent read stays in its own window.`)];
}
/* What brings in the text that starts a turn. */
const ASKED = new Set(["person", "relay", "notice", "task"]);

/* The newest turn stands open until a person folds it. */
const folded = new Set();
const isOpen = (key, first) => S.open.has(key) || first && !folded.has(key);
function turnOver(key, open) {
  open ? S.open.delete(key) : S.open.add(key);
  open ? folded.add(key) : folded.delete(key);
  draw();
}

function turnRow(turn, key, first, whole) {
  const holds = turn.items.length > 0 || turn.running, open = holds && isOpen(key, first), says = started(turn);
  const head = [turn.at ? h("span", {class: "mono muted at"}, when(turn.at)) : null, h("span", {class: "name", title: says}, says)];
  return h("li", {class: "turn"}, h("div", {class: "line group", "data-tokens": turn.tokens},
    holds ? twisty(key, open, () => turnOver(key, open), head) : h("span", {class: "leaf"}, head),
    h("span", {class: "num share"}, plural(turn.count, "item")), size(turn.tokens)),
    open ? [h("ul", {class: "tree"}, level(turn, key, whole)), turn.more ? muted(`${turn.more} more not listed`) : null] : null);
}
/* What started a turn. The program's own wrapping of a task's report and of
   a relayed message is no text to read. */
function started({kind, text, items}) {
  if (kind === "start") return "The thread started";
  if (kind === "compacted") return "After the compaction";
  if (kind === "task") return text && !text.startsWith("<") ? `Background task: ${text}` : "Background task";
  if (kind === "relay") return ["Another thread", /^\[T3 Code: the agent in T3 thread "([^"]+)/.exec(text ?? "")?.[1]].filter(Boolean).join(": ");
  if (kind === "notice") return ["T3 Code", text].filter(Boolean).join(": ");
  const words = text || text === "" && items.some(item => item.kind === "image") && "an image";
  return words ? `You: ${words}` : "You";
}

/* In the order they came in; those under `SMALL` of the base fold into "the
   rest" when larger ones stand above and it is more than one, and none with
   a window of its own does. The subagents still at work come last. One keeps
   its keys when it ends, and so what a person opened. */
function level({items, running = []}, path, whole) {
  const keys = unique([...items, ...running].map(item => `${path}/${labelOf(item)}`));
  const all = items.map((item, at) => ({item, key: keys[at]})), small = all.filter(({item}) => item.tokens < whole * SMALL && !item.own);
  const last = running.map((item, at) => subagentRow(item, keys[items.length + at]));
  if (small.length < 2 || small.length === all.length) return [...all.map(itemRow), ...last];
  const key = `${path}/ rest`, open = S.open.has(key), held = total(small.map(({item}) => item));
  return [...all.filter(one => !small.includes(one)).map(itemRow),
    h("li", {class: "rest"}, h("div", {class: "line", "data-tokens": held}, twisty(key, open, () => flip(key), h("span", {class: "name"}, `The rest (${small.length})`)), size(held)),
      open ? h("ul", {class: "tree"}, small.map(itemRow)) : null), ...last];
}
/* How a subagent stands whose end nobody told of. */
const STANDS = {running: "still running", unknown: "no end known"};
/* One that brought nothing into the context, so without a size. */
const subagentRow = (item, key) => h("li", {}, h("div", {class: "line"}, h("span", {class: "leaf"}, nameOf(labelOf(item)))),
  item.state ? h("p", {class: "small muted why"}, STANDS[item.state]) : null, windows(item.own, key));
/* Those whose call nobody knows. */
function others({items, more}) {
  const key = "how others", open = S.open.has(key), keys = unique(items.map(item => `${key}/${item.target ?? ""}`));
  return h("li", {}, h("div", {class: "line group"}, twisty(key, open, () => flip(key), h("span", {class: "name"}, "Other subagents")), h("span", {class: "num share"}, items.length + more)),
    open ? [h("ul", {class: "tree"}, items.map((item, at) => subagentRow({name: item.target ?? "Subagent", own: item.own}, keys[at]))), more ? muted(`${more} more not listed`) : null] : null);
}
/* Each window of `own` with how full it got and how much it read, which
   opens on the files: a subagent's own, then those it started. What Claude
   Code loaded for it comes last there, and is no file that it read. */
function windows(own, key) {
  return (own ?? []).map((one, at) => {
    const loaded = one.loaded ?? [], files = [...one.files, ...loaded];
    const it = `${key} window ${at}`, open = files.length > 0 && S.open.has(it);
    const read = one.read ? plural(one.read, "file") : loaded.length ? `no file, ${loaded.length + one.more} loaded by ${BY.program}` : "no file";
    const held = `${one.tokens ? `${tokens(one.tokens)} tokens at most` : "no answer yet"}, read ${read}`;
    const whose = one.target ?? "a subagent of its own";
    const says = one.nested ? [h("span", {class: "name", title: whose}, `${whose}:`), h("span", {class: "says"}, held)] : h("span", {}, `its own window: ${held}`);
    return [h("div", {class: "own small muted"}, files.length ? twisty(it, open, () => flip(it), says) : h("span", {class: "leaf"}, says)),
      open ? h("div", {class: "own-files"}, fileRows(files, it, one.files.length), one.more ? muted(`${one.more} more not listed`) : null) : null];
  });
}
/* Those from `opened` on Claude Code loaded by itself. */
const fileRows = (files, key, opened = files.length) => h("ul", {class: "tree"}, files.map((file, at) => h("li", {},
  h("div", {class: "line"}, h("span", {class: "leaf"}, place(file, file, `${key} ${at}`))), at < opened ? null : h("p", {class: "small muted why"}, BY.program))));
/* An item as "What fills it" names it, a shell command by what it read. */
function labelOf({files, ...item}) {
  if (!files) return named(item);
  return [item.target ?? item.name, files.length > 1 ? plural(files.length, "file") : baseName(files[0])].join(BETWEEN);
}
/* A file at the top of the thread's checkout is short enough to stand uncut. */
const pathOf = label => /^\.\/[^\\/]+$/.test(label) ? h("span", {class: "name", title: label}, label) : nameOf(label);
const place = (path, label, key) => {
  const name = pathOf(label);
  return isNote(path ?? "") ? h("a", {class: name.className, title: label, "aria-label": label, href: address("note", path), "data-k": key}, ...name.childNodes) : name;
};
function itemRow({item, key}) {
  const label = labelOf(item), many = item.files?.length > 1, open = many && S.open.has(key);
  const path = item.files ? item.files[0] : item.target_kind === "path" ? item.target : null;
  const times = item.times > 1 ? h("span", {class: "small muted times"}, `\u00d7${item.times}`) : null;
  return h("li", {}, h("div", {class: "line", "data-tokens": item.tokens},
    many ? twisty(key, open, () => flip(key), nameOf(label), times) : h("span", {class: "leaf"}, place(path, label, key), times), size(item.tokens)),
    item.by ? h("p", {class: "small muted why"}, why(item, key)) : null,
    open ? fileRows(item.files, key) : null, windows(item.own, key));
}

const BY = {program: "Claude Code", person: "you", relay: "another thread", notice: "T3 Code", task: "a background task", model: "the model"};
const hook = event => event ? `hook: ${event}` : "a hook";
/* Under an item: what brought it in, what likely led there, whether the
   project declares it, and how a subagent in the background stands. */
function why(item, key) {
  const from = item.named_by;
  return [item.by === "hook" ? hook(item.event) : BY[item.by], item.skill ? `, following ${item.skill}` : null,
    from ? [BETWEEN, from.hint ? "hinted by Erudition" : [`${GUESS} likely from `, source(from, `${key} from`)]] : null,
    item.input ? `${BETWEEN}declared: ${item.input}` : null, item.state ? `${BETWEEN}${STANDS[item.state]}` : null];
}
function source({name, kind, target, target_kind: as, event}, key) {
  if (kind === "hook") return hook(event);
  if (as === "path") return isNote(target) ? h("a", {href: address("note", target), "data-k": key}, stem(target)) : baseName(target);
  return target && kind === "tool" ? `${name}${BETWEEN}${target}` : name;
}

/* The button that swaps the section's two lists. */
export const swapTo = (label, swap) => btn(label, swap, "how", "text mono");
