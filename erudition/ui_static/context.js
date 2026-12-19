/* How full a thread's context is: the bar, what fills it, how it grew. The
   bar's whole width is the point where the thread compacts by itself. */

import {S} from "./state.js";
import {h, btn, flip} from "./dom.js";
import {tokens, percent, times, time, moment, dayOf, unique} from "./format.js";
import {reduced} from "./look.js";

const SOON = 0.8, NOW_MS = 10 * 60_000;
const PARTS = [["setup", "Set-up: tools, skills, CLAUDE.md"], ["conversation", "Conversation"], ["notes", "Vault notes, estimated"]];

/* What the context holds, biggest question first. The split was asked a
   moment ago, so the conversation takes what has changed since. */
function filled(context) {
  if (!context.split) return [{group: "used", name: "In use", tokens: context.tokens}];
  const sum = group => context.split.parts.filter(part => part.group === group).reduce((all, part) => all + part.tokens, 0);
  let left = context.tokens;
  const take = group => { const size = Math.min(sum(group), left); left -= size; return size; };
  const sizes = {setup: take("setup"), notes: take("notes")};
  sizes.conversation = left;
  return PARTS.map(([group, name]) => ({group, name, tokens: sizes[group]})).filter(part => part.tokens > 0);
}
export function fullness(context) {
  const {share, compactions} = context;
  return [share == null ? `${tokens(context.tokens)} tokens` : `${percent(share)} full`, share > SOON ? "compacts soon" : null,
    compactions ? `compacted ${times(compactions)}` : null].filter(Boolean).join(", ");
}
/* `live` is what the page may change here: the account's settings (null:
   none here; undefined: not known yet), what is being changed, and the
   compaction asked for, with the thread view's actions. */
export const FILLS = "what fills it";
export function contextPart(context, asking, live) {
  const key = FILLS, open = S.open.has(key), parts = filled(context);
  const bar = filling(h("div", {class: "context", role: "img", "aria-label": `${fullness(context)}: ${parts.map(part => `${part.name} ${size(part, context)}`).join("; ")}`},
    parts.map(part => grown(h("span", {class: `part ${part.group}`, title: `${part.name}: ${tokens(part.tokens)} tokens`}), part.tokens)),
    context.limit ? grown(h("span", {class: "part free", title: "Free"}), whole(context) - context.tokens) : null));
  return [bar, compactPart(context, live), btn(open ? "Hide what fills it" : "Show what fills it", () => flip(key), key, "text small"),
    open ? h("section", {class: "card", id: "fills", "aria-label": "What fills it"}, legend(context, parts, asking), largest(context),
      items(context, asking, live), growth(context)) : null];
}

/* --- compacting now: one request at a time, then the thread's compactions
   say whether it came --- */

const COMPACT_SAYS = {sending: "Asking T3 Code\u2026", asked: "Compaction asked", done: "Compacted", none: "No compaction seen",
  unsure: "T3 Code took long to answer; the compaction may still come"};
function compactPart(context, live) {
  if (!context.compact || !live) return null;
  const {state, reason} = live.compact, busy = ["sending", "asked", "unsure"].includes(state);
  const text = h("input", {type: "text", maxlength: 500, "data-k": "compact text", "aria-label": "What the compaction should keep, if anything",
    placeholder: "What to keep, if anything", oninput: event => live.typed(event.target.value)});
  text.value = live.compactText;
  return h("form", {class: "compact", onsubmit: event => { event.preventDefault(); live.compactNow(); }}, text,
    h("button", {"data-k": "compact", "aria-disabled": busy ? "true" : null}, "Compact now"),
    state === "idle" ? null : h("p", {class: state === "refused" ? "bad small" : "small muted"}, state === "refused" ? reason : COMPACT_SAYS[state]));
}

/* --- turning set-up items off and on, through the account's settings --- */

const SETTING_STATES = {server: [["on", "On"], ["off", "Off"]], skill: [["on", "On"], ["name-only", "Name only"], ["off", "Off"]]};
const PART_KINDS = {"MCP tools": "server", "Skills": "skill"};
const settingOf = (settings, moving, kind, key) => moving.get(`${kind} ${key}`) ?? settings[`${kind}s`][key] ?? "on";
/* Why an item has no control: Erudition needs it, or the vault's setup
   sets it; null when the page may change it. */
function fixed(settings, kind, key) {
  if (settings.protected[`${kind}s`].includes(key)) return "Erudition needs this";
  if (!settings.protected.set_off?.[`${kind}s`].includes(key)) return null;
  return settings[`${kind}s`][key] === "name-only" ? "Name only by your setup" : "Off by your setup";
}
function control(name, {kind, key}, live) {
  const settings = live?.settings;
  if (!settings || !key) return null;
  const why = fixed(settings, kind, key);
  if (why) return h("p", {class: "setting small muted"}, why);
  const now = settingOf(settings, live.moving, kind, key);
  return h("div", {class: "setting segmented", role: "group", "aria-label": `${name}, ${kind}`}, SETTING_STATES[kind].map(([state, label]) =>
    h("button", {type: "button", class: "choice", "aria-pressed": String(now === state), "data-k": `setting ${kind} ${key} ${state}`,
      onclick: () => { if (now !== state) live.change(kind, key, state); }}, label)));
}
function turnOff(item, live) {
  const settings = live?.settings, kind = item.kind;
  if (!settings || !item.key || !SETTING_STATES[kind] || item.switchable === false) return null;
  if (fixed(settings, kind, item.key)) return null;
  if (settingOf(settings, live.moving, kind, item.key) === "off") return h("span", {class: "small muted off"}, "Off");
  return h("button", {type: "button", class: "text small off", "data-k": `turn off ${kind} ${item.key}`, "aria-label": `Turn off ${item.name}`,
    onclick: () => live.change(kind, item.key, "off")}, "Turn off");
}
const STATE_WORDS = {off: "off", "name-only": "name only"};
function fixedLine(item, live) {
  const why = live?.settings && item.key && SETTING_STATES[item.kind] ? fixed(live.settings, item.kind, item.key) : null;
  return why ? h("p", {class: "setting small muted"}, why) : null;
}
function changedHere(live) {
  const settings = live?.settings;
  const list = settings ? settings.changed.filter(one => one.after !== "on") : [];
  if (!list.length) return null;
  return h("div", {class: "changed"}, h("h3", {}, "Changed here"), h("ul", {class: "tree"}, list.map(one =>
    h("li", {}, h("span", {class: "leaf"}, h("span", {class: "name", title: one.item}, one.item),
      h("span", {class: "small muted"}, `${one.kind}, ${STATE_WORDS[one.after] ?? one.after}`)),
      h("button", {type: "button", class: "text small", "data-k": `back on ${one.kind} ${one.item}`, "aria-label": `Turn back on ${one.item}`,
        onclick: () => live.change(one.kind, one.item, "on")}, "Turn back on")))));
}
function grown(el, share) {
  el.style.flexGrow = share;
  return el;
}
/* The bar fills the first time a view shows it. A redraw while it fills
   makes a new bar, which goes on from the same moment. */
const FILL_MS = 600;
let fill = {entry: null, at: 0};
function filling(bar) {
  if (reduced()) return bar;
  if (fill.entry !== S.entry?.id) fill = {entry: S.entry?.id, at: performance.now()};
  const gone = performance.now() - fill.at;
  if (gone < FILL_MS) {
    bar.classList.add("fills-in");
    bar.style.animationDelay = `-${Math.round(gone)}ms`;
  }
  return bar;
}
/* A thread can stand over its limit for a moment; its parts still add up to 100%. */
const whole = context => Math.max(context.limit, context.tokens);
const size = (part, context) => context.limit ? percent(part.tokens / whole(context)) : `${tokens(part.tokens)} tokens`;
/* What the tree's shares are of: the bar's whole while the limit is known,
   so a part reads the same in the legend and the tree; else the window. */
const base = context => context.limit ? whole(context) : context.window ?? whole(context);

function legend(context, parts, asking) {
  const free = context.limit ? {group: "free", name: "Free", tokens: whole(context) - context.tokens} : null;
  const order = ["conversation", "setup", "notes", "used"];
  const rows = [...parts].sort((a, b) => order.indexOf(a.group) - order.indexOf(b.group)).concat(free ?? []);
  return [h("ul", {class: "legend"}, rows.map(part => h("li", {}, h("span", {class: `swatch ${part.group}`}), h("span", {}, part.name),
    h("span", {class: "small muted"}, size(part, context))))),
    context.split ? null : h("p", {class: "small muted"}, asking ? "Asking what fills it…" : "What fills it isn't known right now."),
    h("p", {class: "small muted"}, [`${tokens(context.tokens)} tokens in use.`, context.limit ? `Compacts at about ${tokens(context.limit)} tokens.` : null,
      context.window ? `The model can hold ${tokens(context.window)}.` : null].filter(Boolean).join(" "))];
}

/* The label stands under its line, but never over the first or last time. */
function marked(el, share) {
  el.style.left = `${Math.min(Math.max(share, 0.3), 0.7) * 100}%`;
  return el;
}

/* --- what fills it, item by item ---
   Each number says how sure it is: none for exact, "reported" for what the
   program reported, ≈ for Erudition's estimate. A row is as sure as its
   least sure part. */

const SHOWN = 8, SMALL = 0.005, BIG_STEP = 0.02, TIP_ITEMS = 3;
const SURE = {exact: 0, reported: 1, estimate: 2};
const MARKS = ["", "reported", "\u2248"];
const MARK_SAYS = ["Exact", "Reported by the program", "Erudition's estimate"];
const KINDS = {prompt: "Your prompts", reply: "Replies", tool: "Tool results", file: "Files", hook: "Hook text", image: "Images",
  subagent: "Subagents", summary: "Compaction summary", other: "Other"};

const sureOf = source => SURE[source] ?? 0;
const least = list => Math.max(0, ...list.map(one => one.sure));
const sum = list => list.reduce((all, one) => all + one.tokens, 0);
/* A note is named by its path; anything else by its fixed name, then its
   tool's server or what it was about when the page may show that. */
const named = item => item.kind === "note" && item.target ? item.target : [item.parent, item.name, item.target].filter(Boolean).join(" \u00b7 ");
const amount = (size, sure) => sure === 2 ? `\u2248${tokens(size)}` : sure === 1 ? `${tokens(size)} reported` : tokens(size);
const ofWindow = (size, window) => !window ? "" : size > 0 && size / window < 0.005 ? "<1%" : `${Math.round(size / window * 100)}%`;
const baseName = path => path.split(/[\\/]/).filter(Boolean).at(-1) ?? path;
/* A name that ends in a path is cut before its last part, so the file's
   name stays in sight; the whole text is there for hover and for screen
   readers. */
function nameOf(text) {
  const at = Math.max(text.lastIndexOf("/"), text.lastIndexOf("\\"));
  if (at <= 0 || at >= text.length - 1) return h("span", {class: "name", title: text}, text);
  return h("span", {class: "name cut", title: text}, h("span", {class: "head"}, text.slice(0, at)), h("span", {class: "tail"}, text.slice(at)));
}

function largest(context) {
  const top = context.top ?? [];
  if (!top.length) return null;
  const list = h("ol", {class: "chips wide", tabindex: 0, "aria-label": `The ${top.length} largest items`, onscroll: () => edges(list)},
    top.map(item => h("li", {class: "chip", title: `${named(item)}, in ${item.group}`},
      nameOf(named(item)), h("span", {class: "muted"}, amount(item.tokens, sureOf(item.source))))));
  new ResizeObserver(() => edges(list)).observe(list);
  return h("div", {class: "largest"}, h("h3", {}, "Largest"), list);
}
/* A strip that scrolls sideways fades where more of it is. */
function edges(list) {
  const left = list.scrollLeft, room = list.scrollWidth - list.clientWidth;
  list.classList.toggle("more-before", left > 1);
  list.classList.toggle("more-after", room - left > 1);
}

const leaf = item => ({label: named(item), tokens: item.tokens, sure: sureOf(item.source), times: item.times,
  kids: item.items?.map(leaf), more: item.more});
function byKind(list) {
  const kinds = new Map();
  for (const item of list) kinds.set(item.kind, [...kinds.get(item.kind) ?? [], leaf(item)]);
  return [...kinds].map(([kind, kids]) => kids.length === 1 ? kids[0]
    : {label: KINDS[kind] ?? kind, tokens: sum(kids), sure: least(kids), kids});
}
/* The first level: the set-up's parts, the messages and the notes. Without
   a split the set-up is one row: still being asked, or what the rest leaves. */
function groups(context, asking) {
  const {split, messages} = context, notes = context.notes?.items ?? [];
  const found = [];
  if (split) {
    for (const part of split.parts.filter(part => part.group === "setup")) {
      const kind = PART_KINDS[part.name];
      found.push({label: part.name, group: "setup", tokens: part.tokens, sure: 1, more: part.more,
        kids: part.items?.map(item => ({...leaf(item), setting: kind && item.key && item.switchable !== false ? {kind, key: item.key} : null}))});
    }
  } else if (messages) {
    const told = sum(messages.items) + sum(notes) + messages.unplaced;
    found.push({label: "Set-up", group: "setup", tokens: asking ? null : Math.max(context.tokens - told, 0), sure: 2, waiting: asking});
  }
  if (messages) {
    if (messages.items.length) {
      found.push({label: "Messages", group: "conversation", tokens: sum(messages.items), sure: 2, kids: byKind(messages.items),
        more: messages.more, unplaced: messages.unplaced, repeats: context.repeats?.items ?? []});
    }
    if (notes.length) found.push({label: "Vault notes", group: "notes", tokens: sum(notes), sure: 2, kids: notes.map(leaf), more: context.notes.more});
  } else if (split) {
    for (const part of split.parts.filter(part => part.group === "conversation" || part.group === "notes")) {
      found.push({label: part.name, group: part.group, tokens: part.tokens, sure: part.group === "notes" ? 2 : 1});
    }
  }
  return found;
}
/* A program that names no items keeps the bar's own list above. */
function items(context, asking, live) {
  const {split, messages} = context;
  if (!messages && !split?.parts.some(part => part.items)) return null;
  const window = base(context);
  const compacted = messages && !messages.steps.length && !messages.items.length && context.compactions;
  const summary = split ? filled(context).find(part => part.group === "conversation")?.tokens ?? 0 : null;
  return h("div", {class: "items"},
    h("ul", {class: "tree", "aria-label": "Item by item"}, level(groups(context, asking), "fills", 0, window, true, live)),
    compacted ? h("p", {class: "small muted"}, summary == null ? `Just compacted: the summary and the set-up, \u2248${tokens(context.tokens)}.`
      : `Just compacted: the summary, \u2248${tokens(summary)}.`) : null,
    changedHere(live), live?.refused ? h("p", {class: "small muted"}, `Nothing can be changed here: ${live.refused}.`) : null,
    unused(context, window, live),
    h("p", {class: "small muted key"}, "No mark: exact. reported: as the program reported it. \u2248: Erudition's estimate."));
}
/* Largest first; under `SMALL` of the window folds into "the rest" when
   larger ones stand above it and it is more than one; after `SHOWN` rows
   "N more". */
function level(nodes, path, depth, window, folds, live) {
  const names = unique(nodes.map(node => node.label));
  const sorted = nodes.map((node, at) => ({...node, key: `${path}/${names[at]}`})).sort((a, b) => (b.tokens ?? Infinity) - (a.tokens ?? Infinity));
  const floor = folds && window ? window * SMALL : 0;
  let big = sorted.filter(node => node.tokens == null || node.tokens >= floor), small = sorted.filter(node => !big.includes(node));
  if (small.length === 1 || !big.length) [big, small] = [sorted, []];
  const all = S.open.has(`more ${path}`), rows = (all ? big : big.slice(0, SHOWN)).map(node => row(node, depth, window, live));
  if (big.length > SHOWN) {
    rows.push(h("li", {class: "more"}, btn(all ? "Fewer" : `${big.length - SHOWN} more`, () => flip(`more ${path}`), `more ${path}`, "text small")));
  }
  if (small.length) rows.push(row({label: `The rest (${small.length})`, key: `${path}/ rest`, tokens: sum(small), sure: least(small), kids: small, rest: true}, depth, window, live));
  return rows;
}
function row(node, depth, window, live) {
  const kids = node.kids?.length ? node.kids : null, key = `open ${node.key}`, open = kids && S.open.has(key);
  const name = [depth === 0 && node.group ? h("span", {class: `swatch ${node.group}`}) : null, nameOf(node.label),
    node.times > 1 ? h("span", {class: "small muted times"}, `\u00d7${node.times}`) : null];
  const head = kids ? h("button", {type: "button", class: "twisty", "aria-expanded": String(!!open), "data-k": key, onclick: () => flip(key)},
    h("span", {class: "chevron", "aria-hidden": "true"}), name) : h("span", {class: "leaf"}, name);
  const numbers = node.tokens == null ? [h("span", {class: "num wait muted"}, node.waiting ? "asking\u2026" : "")]
    : [h("span", {class: "num"}, tokens(node.tokens)), h("span", {class: "num muted"}, ofWindow(node.tokens, window))];
  return h("li", {class: node.rest ? "rest" : null}, h("div", {class: `line${depth ? "" : " group"}`}, head, numbers,
    h("span", {class: "mark", title: node.tokens == null ? null : MARK_SAYS[node.sure]}, node.tokens == null ? "" : MARKS[node.sure])),
    node.setting ? control(node.label, node.setting, live) : null,
    open ? [said(node), h("ul", {class: "tree"}, level(kids, node.key, depth + 1, window, !node.rest, live)),
      node.more ? h("p", {class: "small muted"}, `${node.more} more not listed`) : null] : null);
}
/* What the messages hold besides their items: a file read again and again,
   and what no step could take. */
function said(node) {
  const lines = (node.repeats ?? []).map(one => `${one.target ? baseName(one.target) : one.name} read ${times(one.times)}, ${amount(one.tokens, sureOf(one.source))}`);
  if (node.unplaced) lines.push(`Not placed in a step: \u2248${tokens(node.unplaced)}`);
  return lines.length ? h("ul", {class: "said small muted", "aria-label": "Read more than once"}, lines.map(line => h("li", {}, line))) : null;
}
function unused(context, window, live) {
  const list = context.never_used?.items ?? [];
  if (!list.length) return null;
  return h("div", {class: "unused"}, h("h3", {}, "Loaded, never used since the last compaction"), h("ul", {class: "tree"}, list.map(item =>
    h("li", {"data-key": item.key ?? null}, h("div", {class: "line"}, h("span", {class: "leaf"}, nameOf(item.name),
      h("span", {class: "small muted"}, item.kind), turnOff(item, live)), h("span", {class: "num"}, tokens(item.tokens)), h("span", {class: "num muted"}, ofWindow(item.tokens, window)),
      h("span", {class: "mark", title: MARK_SAYS[sureOf(item.source)]}, MARKS[sureOf(item.source)])), fixedLine(item, live)))),
    context.never_used.more ? h("p", {class: "small muted"}, `${context.never_used.more} more not listed`) : null);
}

/* --- how it grew: size over time, a dashed line where it compacts, a point
   for each step since the last compaction --- */

const W = 480, H = 90;
let chosen = null;
function growth(context) {
  const points = context.growth.map(([at, size]) => ({at, ms: Date.parse(at), size})).filter(point => !Number.isNaN(point.ms));
  if (points.length < 2) return null;
  const first = points[0], last = points.at(-1), top = Math.max(context.limit ?? 0, ...points.map(point => point.size)) || 1;
  const x = point => last.ms === first.ms ? 0 : Math.min(Math.max((point.ms - first.ms) / (last.ms - first.ms), 0), 1) * W;
  const y = size => H - 2 - Math.min(size, top) / top * (H - 6);
  const falls = points.filter((point, at) => at && point.ms === points[at - 1].ms && point.size < points[at - 1].size);
  const oneDay = dayOf(new Date(first.ms)) === dayOf(new Date(last.ms)), label = point => oneDay ? time(point.at) : moment(point.at);
  const end = Date.now() - last.ms < NOW_MS ? "now" : label(last);
  const middle = falls.length === 1 ? `compacted ${label(falls[0])}` : falls.length ? `compacted ${times(falls.length)}` : "";
  const readout = h("p", {class: "small muted", "aria-hidden": "true"}, "\u00a0");
  const hair = h("line", {class: "hair", y1: 0, y2: H, x1: -9, x2: -9});
  const chart = h("svg", {viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", role: "img",
    "aria-label": `From ${tokens(first.size)} tokens at ${label(first)} to ${tokens(last.size)} ${end === "now" ? "now" : `at ${end}`}${middle ? `, ${middle}` : ""}.`,
    onpointermove: event => {
      const box = chart.getBoundingClientRect(), at = (event.clientX - box.left) / box.width * W;
      const near = points.reduce((best, point) => Math.abs(x(point) - at) <= Math.abs(x(best) - at) ? point : best);
      hair.setAttribute("x1", x(near)); hair.setAttribute("x2", x(near));
      readout.textContent = `${label(near)}: ${tokens(near.size)} tokens`;
    },
    onpointerleave: () => { hair.setAttribute("x1", -9); hair.setAttribute("x2", -9); readout.textContent = "\u00a0"; }},
    context.limit ? h("line", {class: "dash", x1: 0, x2: W, y1: y(context.limit), y2: y(context.limit)}) : null,
    falls.map(point => h("line", {class: "dash", x1: x(point), x2: x(point), y1: 0, y2: H})),
    h("polyline", {points: points.map(point => `${x(point).toFixed(1)},${y(point.size).toFixed(1)}`).join(" ")}), hair);
  const steps = context.messages?.steps ?? [], window = context.window ?? whole(context);
  return h("div", {class: "growth"}, h("div", {class: "row"}, h("h3", {}, "How it grew"), readout),
    h("div", {class: "plot"}, chart, stepPoints(steps, {x, y, at: label, window})),
    h("div", {class: "axis small muted"}, h("span", {}, label(first)), marked(h("span", {class: "fell"}, middle), falls.length === 1 ? x(falls[0]) / W : 0.5), h("span", {}, end)),
    steps.some(step => step.growth > window * BIG_STEP) ? h("p", {class: "small muted"}, "Large points: a step that added over 2% of the window.") : null);
}
/* One point a step; one of them is in the tab order and the arrow keys
   move between them. Hovering or focusing one shows what came in. */
function stepPoints(steps, {x, y, at: when, window}) {
  const placed = steps.map(step => ({...step, ms: Date.parse(step.at)})).filter(step => !Number.isNaN(step.ms));
  if (!placed.length) return null;
  const big = step => step.growth > window * BIG_STEP;
  const current = placed.some(step => step.at === chosen) ? chosen : (placed.findLast(big) ?? placed.at(-1)).at;
  const tip = h("div", {class: "tip", hidden: true, "aria-hidden": "true"});
  const grew = step => step.growth > 0 ? `grew ${tokens(step.growth)}` : "didn't grow";
  const show = (step, point) => {
    tip.replaceChildren(h("p", {class: "head"}, `${when(step)}: ${grew(step)}`),
      ...step.items.slice(0, TIP_ITEMS).map(item => h("p", {}, nameOf(named(item)),
        h("span", {}, amount(item.tokens, sureOf(item.source))))));
    const share = parseFloat(point.style.left) / 100;
    tip.style.left = `${share * 100}%`;
    tip.style.transform = `translateX(-${share * 100}%)`;
    tip.hidden = false;
  };
  const hide = () => {
    const focused = points.indexOf(document.activeElement);
    if (focused < 0) tip.hidden = true;
    else show(placed[focused], points[focused]);
  };
  const points = placed.map(step => {
    const words = `${when(step)}: ${grew(step)} tokens${big(step) ? ", over 2% of the window" : ""}${step.items.length ? ". " : ""}` +
      step.items.slice(0, TIP_ITEMS).map(item => `${named(item)} ${amount(item.tokens, sureOf(item.source))}`).join(", ");
    const point = h("button", {type: "button", class: big(step) ? "step big" : "step", "aria-label": words, "data-k": `step ${step.at}`,
      tabindex: step.at === current ? 0 : -1,
      onfocus: () => show(step, point), onblur: () => { tip.hidden = true; },
      onpointerenter: () => show(step, point), onpointerleave: hide,
      onkeydown: event => {
        const here = points.indexOf(point), to = {ArrowRight: here + 1, ArrowUp: here + 1, ArrowLeft: here - 1, ArrowDown: here - 1, Home: 0, End: points.length - 1}[event.key];
        if (to == null) return;
        event.preventDefault();
        const next = points[Math.min(Math.max(to, 0), points.length - 1)];
        for (const one of points) one.tabIndex = one === next ? 0 : -1;
        chosen = placed[points.indexOf(next)].at;
        next.focus();
      }});
    point.style.left = `${x(step) / W * 100}%`;
    point.style.top = `${y(step.tokens) / H * 100}%`;
    return point;
  });
  return h("div", {class: "steps", role: "group", "aria-label": "Steps since the last compaction; the arrow keys move between them"}, points, tip);
}
