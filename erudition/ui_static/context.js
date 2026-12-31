/* How full a thread's context is and what fills it. The panel leads the
   page: the share full, the bar and its legend, how it grew, and
   compacting. "What fills it" lists the five groups, largest first, each
   opening on its items. Every share on the page is of one base, the point
   where the thread compacts by itself, so the legend and the list agree. */

import {S, draw, here} from "./state.js";
import {h, btn, flip} from "./dom.js";
import {tokens, percent, times, plural, unique} from "./format.js";
import {bar, legend as names, ridge, stepName, GROUPS} from "./ridge.js";
import {compactControl} from "./compact.js";
import {reduced} from "./look.js";

/* The breakdown's words for the groups; the legend's are `GROUPS`'. */
const LABELS = {conversation: "Conversation", tools: "Tool results", servers: "Connected servers", memory: "Memory and notes", system: "System"};

/* A thread can stand over its limit for a moment; its parts still add up to 100%. */
const whole = context => Math.max(context.limit, context.tokens);
/* What every share is of: the compaction point while it is known, else the window. */
export const base = context => context.limit ? whole(context) : context.window ?? whole(context);
const share = (size, context) => percent(size / base(context));
const known = context => !!context.groups;

/* --- the panel --- */

const STEP_MARKS = 3;
/* The moments the ridge names: each compaction, at the size it compacted
   at, and the largest steps since the latest one, each by its largest item. */
function marks(context) {
  const points = context.growth ?? [];
  const falls = points.flatMap(([at, size], i) => i && size < points[i - 1][1] / 2 ? [{at, tokens: points[i - 1][1], label: "Compacted", kind: "compaction"}] : []);
  const steps = [...context.messages?.steps ?? []].sort((a, b) => b.growth - a.growth).slice(0, STEP_MARKS).filter(step => step.growth > 0);
  const largest = step => step.items.reduce((best, item) => !best || item.tokens > best.tokens ? item : best, null);
  return [...falls, ...steps.map(step => [step, largest(step)]).map(([step, item]) =>
    ({at: step.at, tokens: step.tokens, label: item ? stepName(item) : "", kind: "step", adds: item?.tokens, growth: step.growth}))];
}

/* What the legend says: each group's share of the base, or, while what
   fills the context isn't known, the groups' names and why. */
function legendOf(context, asking) {
  if (!known(context)) {
    return [names("panel"), h("p", {class: "small muted"}, asking ? "Asking what fills it\u2026" : "What fills it isn't known right now.")];
  }
  return h("ul", {class: "legend-row mono on-panel", "aria-label": "What fills it, as shares of where it compacts"}, GROUPS.map(([id, name]) =>
    h("li", {"data-group": id}, h("i", {class: `swatch ${id}`, "aria-hidden": "true"}), name, h("span", {class: "share"}, share(context.groups[id], context)))));
}

/* The panel. `live` is what the page may change here (compacting); null
   for a thread whose compaction isn't the viewer's to ask for. In its wide
   form it has two halves: how full and compacting, then how it grew. Without
   that compacting is the second one, and without both there is one. */
export function panel(doc, asking, live, wide = false) {
  const context = doc.context, limit = context.limit;
  const reserve = limit && context.window > limit ? context.window - limit : null;
  const turns = doc.turns_left?.turns;
  const figure = context.share == null ? tokens(context.tokens) : percent(context.share);
  const said = [limit ? h("span", {}, `${tokens(context.tokens)} of ${tokens(limit)}`) : h("span", {}, "tokens in use"),
    Number.isFinite(turns) ? h("span", {}, `about ${plural(turns, "turn")} left`) : null,
    context.compactions ? h("span", {}, `compacted ${times(context.compactions)}`) : null];
  const growth = (context.growth ?? []).length > 1 ? h("div", {class: "grew"}, h("p", {class: "mono muted"}, "How it grew"),
    ridge(context.growth, marks(context), limit, {ground: "panel", interactive: true, wide})) : null;
  const full = [h("div", {class: "figure"}, h("p", {class: doc.near ? "numeral accent" : "numeral", "data-k": "share"}, figure),
    h("p", {class: "mono muted of"}, said)),
  filling(bar(context.groups, reserve, {ground: "panel", tokens: context.tokens, total: limit ? limit + (reserve ?? 0) : null})), legendOf(context, asking)];
  const compact = compacting(doc, live), halves = growth ? [[full, compact], growth] : [[full], compact];
  return h("section", {class: "thread-panel on-panel", "aria-label": "How full it is"},
    wide && halves[1] ? [h("div", {class: "how-full"}, halves[0]), halves[1]] : [full, growth, compact]);
}

/* The bar fills the first time a view shows it. A redraw while it fills
   makes a new bar, which goes on from the same moment. */
const FILL_MS = 600;
let fill = {entry: null, at: 0};
function filling(drawn) {
  if (reduced()) return drawn;
  if (fill.entry !== S.entry?.id) fill = {entry: S.entry?.id, at: performance.now()};
  const gone = performance.now() - fill.at;
  if (gone < FILL_MS) {
    drawn.classList.add("fills-in");
    drawn.style.animationDelay = `-${Math.round(gone)}ms`;
  }
  return drawn;
}

/* "Compacts by itself at N." and what compacting now would free, beside
   the Compact button when the thread is the viewer's to compact. */
function compacting(doc, live) {
  const context = doc.context, frees = doc.frees;
  const lines = [context.limit ? h("span", {}, `Compacts by itself at ${tokens(context.limit)}.`) : null,
    frees ? h("b", {class: "frees-about"}, frees.tokens == null ? "What compacting now frees isn't known." : `Compacting now frees about ${tokens(frees.tokens)}.`) : null];
  if (!lines.some(Boolean) && !(context.compact && live)) return null;
  const says = h("p", {class: "says"}, lines);
  if (!(context.compact && live)) return h("div", {class: "compacting"}, says);
  const form = compactControl({thread: live.thread, compactions: context.compactions}, null);
  form.prepend(says);
  return h("div", {class: "compacting"}, form);
}

/* --- what fills it, group by group ---
   Each number says how sure it is: none for exact, "reported" for what the
   program reported, ≈ for Erudition's estimate. A row is as sure as its
   least sure part. A parent is the sum of its children: what its items
   don't cover is a row of its own. */

const SHOWN = 8;
export const SMALL = 0.005;
const SURE = {exact: 0, reported: 1, estimate: 2};
const MARKS = ["", "reported", "\u2248"];
const MARK_SAYS = ["Exact", "Reported by the program", "Erudition's estimate"];
const KINDS = {prompt: "Your prompts", reply: "Replies", tool: "Tool results", file: "Files", hook: "Hook text", image: "Images",
  subagent: "Subagents", summary: "Compaction summary", other: "Other", skill_text: "Skill lists", memory_text: "CLAUDE.md",
  server_text: "Server instructions and tools", setup_text: "Setup text"};
const PART_KINDS = {"MCP tools": "server", "Skills": "skill"};

const sureOf = source => SURE[source] ?? 0;
const least = list => Math.max(0, ...list.map(one => one.sure));
const sum = list => list.reduce((all, one) => all + (one.tokens ?? 0), 0);
export const named = item => item.kind === "note" && item.target ? item.target : [item.parent, item.name, item.target].filter(Boolean).join(" \u00b7 ");
const amount = (size, sure) => sure === 2 ? `\u2248${tokens(size)}` : sure === 1 ? `${tokens(size)} reported` : tokens(size);
/* A name that ends in a path is cut before its last part, so the file's
   name stays in sight; the whole text is there for hover and for screen
   readers. */
export function nameOf(text) {
  const at = Math.max(text.lastIndexOf("/"), text.lastIndexOf("\\"));
  if (at <= 0 || at >= text.length - 1) return h("span", {class: "name", title: text}, text);
  return h("span", {class: "name cut", title: text}, h("span", {class: "head"}, text.slice(0, at)), h("span", {class: "tail"}, text.slice(at)));
}

const leaf = item => ({label: named(item), tokens: item.tokens, sure: sureOf(item.source), times: item.times,
  kids: item.items?.map(leaf), more: item.more});
function byKind(list) {
  const kinds = new Map();
  for (const item of list) kinds.set(item.kind, [...kinds.get(item.kind) ?? [], leaf(item)]);
  return [...kinds].map(([kind, kids]) => kids.length === 1 ? kids[0] : {label: KINDS[kind] ?? kind, tokens: sum(kids), sure: least(kids), kids});
}
/* `nodes` sized to add up to `total`: shares by largest remainder when they
   say more, a row for what they leave out when they say less. */
function fitted(nodes, total) {
  const said = sum(nodes);
  if (said === total || total == null) return nodes;
  if (said < total) return [...nodes, {label: "Not listed item by item", tokens: total - said, sure: 2}];
  const exact = nodes.map(node => (node.tokens ?? 0) * total / said), sizes = exact.map(Math.floor);
  let left = total - sizes.reduce((a, b) => a + b, 0);
  for (const at of exact.map((size, i) => [size - Math.floor(size), i]).sort((a, b) => b[0] - a[0]).map(([, i]) => i)) {
    if (left-- <= 0) break;
    sizes[at] += 1;
  }
  return nodes.map((node, i) => ({...node, tokens: sizes[i], sure: Math.max(node.sure, 2), kids: node.kids ? fitted(node.kids, sizes[i]) : node.kids}));
}

/* How often each server's tools came back into the context since the last
   compaction. An item names its tool whole (`mcp__<server>__<tool>`, the
   tool's `key`); one read before items carried that falls back to the bare
   name, and a bare name two servers share counts for neither. */
function callsOf(context, servers) {
  const owners = new Map(), whole = new Map();
  for (const server of servers) for (const tool of server.items ?? []) {
    owners.set(tool.name, owners.has(tool.name) ? null : server.name);
    if (tool.key) whole.set(tool.key, server.name);
  }
  const calls = new Map();
  for (const item of [...context.messages?.items ?? [], ...context.notes?.items ?? []]) {
    const owner = (item.tool ? whole.get(item.tool) : null) ?? owners.get(item.name);
    if (owner) calls.set(owner, (calls.get(owner) ?? 0) + (item.times ?? 1));
  }
  return calls;
}
const unusedOf = (context, kind) => new Set((context.never_used?.items ?? []).filter(item => item.kind === kind).map(item => item.name));

function partNode(context, part) {
  const kind = PART_KINDS[part.name], unused = kind ? unusedOf(context, kind) : new Set();
  const calls = kind === "server" ? callsOf(context, part.items ?? []) : new Map();
  const kids = part.items?.map(item => ({...leaf(item), unused: unused.has(item.name), calls: calls.get(item.name) ?? 0,
    setting: kind && item.key && item.switchable !== false ? {kind, key: item.key} : null, server: kind === "server"}));
  return {label: part.name, tokens: part.tokens, sure: 1, more: part.more, kids};
}
/* One group's children: from one source its items, from several a row each. */
function sources(list) {
  const found = list.filter(one => one.tokens > 0 || one.kids?.length);
  return found.length === 1 && found[0].kids ? {kids: found[0].kids, more: found[0].more} : {kids: found};
}

/* The first level: the five groups when the split is known; else what the
   conversation's items tell, and the set-up as one row (being asked, or
   what the rest leaves). */
function groups(context, asking) {
  const messages = context.messages?.items ?? [], notes = context.notes?.items ?? [], parts = context.split?.parts ?? [];
  const talk = group => messages.filter(item => item.fill_group === group);
  const noteRow = notes.length ? {label: "Vault notes", tokens: sum(notes), sure: 2, kids: notes.map(leaf), more: context.notes.more} : null;
  const again = kind => (context.repeats?.items ?? []).filter(one => (one.kind === "note") === (kind === "note"));
  const unplaced = {unplaced: context.messages?.unplaced};
  if (!known(context)) {
    if (!context.messages) return [];
    const told = sum(messages) + sum(notes) + (context.messages.unplaced ?? 0);
    return [
      {id: "conversation", kids: byKind(talk("conversation")), ...unplaced},
      {id: "tools", kids: talk("tools").map(leaf), repeats: again("file")},
      noteRow ? {id: "memory", ...sources([noteRow]), repeats: again("note")} : null,
      {id: "setup", label: "Servers, memory files and system", tokens: asking ? null : Math.max(context.tokens - told, 0), sure: 2, waiting: asking},
    ].filter(Boolean).map(group => ({label: LABELS[group.id], tokens: group.waiting ? null : group.tokens ?? sum(group.kids ?? []), sure: group.sure ?? least(group.kids ?? []), ...group}));
  }
  const of = group => parts.filter(part => part.fill_group === group && part.group === "setup").map(part => partNode(context, part));
  const servers = of("servers").flatMap(part => part.kids ?? []);
  const found = {
    conversation: {kids: byKind(talk("conversation")), ...unplaced},
    tools: {kids: talk("tools").map(leaf), repeats: again("file")},
    servers: {kids: servers},
    memory: {...sources([...of("memory"), noteRow].filter(Boolean)), repeats: again("note")},
    system: sources(of("system")),
  };
  return GROUPS.map(([id]) => {
    const total = context.groups[id], kids = fitted(found[id].kids, total);
    return {...found[id], id, label: LABELS[id], tokens: total, sure: kids.length ? least(kids) : 1, kids};
  });
}

/* Which groups stand open: the setting `breakdown_open` (the largest, all
   or none) until a person opens or folds one. */
const folded = new Set();
const isOpen = (key, first) => S.open.has(key) || !folded.has(key) && ({all: true, none: false}[S.settings?.breakdown_open] ?? first);
function turn(key, open) {
  if (open) {
    S.open.delete(key);
    folded.add(key);
  } else {
    folded.delete(key);
    S.open.add(key);
  }
  draw();
}

/* `live` is what the page may change here: the account's settings (null:
   none here; undefined: not known yet), what is being changed, the thread,
   with the thread view's actions. `swap` is the button to how it got here. */
export function breakdown(context, asking, live, swap) {
  const rows = groups(context, asking).sort((a, b) => (b.tokens ?? Infinity) - (a.tokens ?? Infinity));
  const compacted = context.messages && !context.messages.steps.length && !context.messages.items.length && context.compactions;
  const summary = known(context) ? context.groups.conversation : null;
  const free = context.limit ? whole(context) - context.tokens : null;
  return h("section", {class: "fills rt", id: "fills", "aria-label": "What fills it"},
    h("div", {class: "section-head"}, h("h2", {class: "section-label"}, "What fills it"),
      h("div", {}, swap, rows.length ? h("p", {class: "mono muted"}, "Largest first") : null)),
    rows.length ? h("ul", {class: "tree groups", "aria-label": "Group by group"}, rows.map((group, at) => groupRow(group, at === 0, context, live)),
      free != null ? h("li", {class: "free"}, h("div", {class: "line group", "data-tokens": free}, h("span", {class: "leaf"}, h("span", {class: "name"}, "Free before it compacts")),
        h("span", {class: "num"}, tokens(free)), h("span", {class: "num share"}, share(free, context)), h("span", {class: "mark"}))) : null)
      : h("p", {class: "small muted"}, known(context) || context.split ? "This program names nothing item by item." : asking ? "Asking what fills it\u2026" : "What fills it isn't known right now."),
    compacted ? h("p", {class: "small muted"}, summary == null ? `Just compacted: the summary and the set-up, \u2248${tokens(context.tokens)}.`
      : `Just compacted: the summary, \u2248${tokens(summary)}.`) : null,
    changedHere(live), live?.refused ? h("p", {class: "small muted"}, `Nothing can be changed here: ${here(live.refused)}.`) : null,
    rows.length ? h("p", {class: "small muted key"}, "No mark: exact. reported: as the program reported it. \u2248: Erudition's estimate.") : null);
}

function groupRow(group, first, context, live) {
  const key = `open fills/${group.id}`, kids = group.kids?.length ? group.kids : null, open = kids && isOpen(key, first);
  const name = [GROUPS.some(([id]) => id === group.id) ? h("i", {class: `swatch ${group.id}`, "aria-hidden": "true"}) : null, h("span", {class: "name"}, group.label)];
  const head = kids ? h("button", {type: "button", class: "twisty", "aria-expanded": String(!!open), "data-k": key, onclick: () => turn(key, open)},
    h("span", {class: "chevron", "aria-hidden": "true"}), name) : h("span", {class: "leaf"}, name);
  const numbers = group.tokens == null ? [h("span", {class: "num wait muted"}, group.waiting ? "asking\u2026" : "")]
    : [h("span", {class: "num"}, tokens(group.tokens)), h("span", {class: "num share"}, share(group.tokens, context))];
  return h("li", {"data-group": group.id}, h("div", {class: "line group", "data-tokens": group.tokens ?? ""}, head, numbers,
    h("span", {class: "mark", title: group.tokens == null ? null : MARK_SAYS[group.sure]}, group.tokens == null ? "" : MARKS[group.sure])),
    open ? [said(group), h("ul", {class: "tree"}, level(kids, `fills/${group.id}`, 1, base(context), group.id !== "servers", live)),
      group.more ? h("p", {class: "small muted"}, `${group.more} more not listed`) : null,
      group.id === "servers" ? allUnused(context, group.kids, live) : null] : null);
}

/* Largest first; under `SMALL` of the base folds into "the rest" when
   larger ones stand above it and it is more than one (never a server, so
   every switch stands right under Connected servers); after `SHOWN` rows
   "N more", with what they hold. */
function level(nodes, path, depth, window, folds, live) {
  const names = unique(nodes.map(node => node.label));
  const sorted = nodes.map((node, at) => ({...node, key: `${path}/${names[at]}`})).sort((a, b) => (b.tokens ?? Infinity) - (a.tokens ?? Infinity));
  const floor = folds && window ? window * SMALL : 0;
  let big = sorted.filter(node => node.tokens == null || node.tokens >= floor), small = sorted.filter(node => !big.includes(node));
  if (small.length === 1 || !big.length) [big, small] = [sorted, []];
  const all = S.open.has(`more ${path}`), rows = (all ? big : big.slice(0, SHOWN)).map(node => row(node, depth, window, live));
  if (big.length > SHOWN) {
    const hidden = all ? 0 : sum(big.slice(SHOWN));
    rows.push(h("li", {class: "more"}, h("div", {class: "line", "data-tokens": hidden || ""},
      h("span", {class: "leaf"}, btn(all ? "Fewer" : `${big.length - SHOWN} more`, () => flip(`more ${path}`), `more ${path}`, "text small")),
      h("span", {class: "num"}, hidden ? tokens(hidden) : ""), h("span", {class: "mark"}))));
  }
  if (small.length) rows.push(row({label: `The rest (${small.length})`, key: `${path}/ rest`, tokens: sum(small), sure: least(small), kids: small, rest: true}, depth, window, live));
  return rows;
}
function row(node, depth, window, live) {
  const kids = node.kids?.length ? node.kids : null, key = `open ${node.key}`, open = kids && S.open.has(key);
  const name = [nameOf(node.label), node.times > 1 ? h("span", {class: "small muted times"}, `\u00d7${node.times}`) : null,
    node.unused ? h("span", {class: "small muted use"}, "unused here") : node.calls ? h("span", {class: "small muted use"}, plural(node.calls, "call")) : null];
  const toggle = node.server ? serverSwitch(node, live) : null;
  const head = kids ? h("button", {type: "button", class: "twisty", "aria-expanded": String(!!open), "data-k": key, onclick: () => flip(key)},
    h("span", {class: "chevron", "aria-hidden": "true"}), name) : h("span", {class: "leaf"}, name);
  const numbers = node.tokens == null ? [h("span", {class: "num wait muted"}, node.waiting ? "asking\u2026" : "")] : [h("span", {class: "num"}, tokens(node.tokens))];
  return h("li", {class: node.rest ? "rest" : null}, h("div", {class: "line", "data-tokens": node.tokens ?? ""}, toggle ? h("span", {class: "switched"}, toggle, head) : head, numbers,
    h("span", {class: "mark", title: node.tokens == null ? null : MARK_SAYS[node.sure]}, node.tokens == null ? "" : MARKS[node.sure])),
    node.setting ? (node.server ? fixedLine(node.setting, live) : control(node.label, node.setting, live)) : null,
    open ? [said(node), h("ul", {class: "tree"}, level(kids, node.key, depth + 1, window, !node.rest, live)),
      node.more ? h("p", {class: "small muted"}, `${node.more} more not listed`) : null] : null);
}
/* What the conversation holds besides its items: a file read again and
   again, and what no step could take. */
function said(node) {
  const lines = (node.repeats ?? []).map(one => `${one.target ? baseName(one.target) : one.name} read ${times(one.times)}, ${amount(one.tokens, sureOf(one.source))}`);
  if (node.unplaced) lines.push(`Not placed in a step: \u2248${tokens(node.unplaced)}`);
  return lines.length ? h("ul", {class: "said small muted", "aria-label": "Read more than once"}, lines.map(line => h("li", {}, line))) : null;
}
export const baseName = path => path.split(/[\\/]/).filter(Boolean).at(-1) ?? path;

/* --- turning servers and skills off and on, through the account's settings --- */

const SKILL_STATES = [["on", "On"], ["name-only", "Name only"], ["off", "Off"]];
const settingOf = (settings, moving, kind, key) => moving.get(`${kind} ${key}`) ?? settings[`${kind}s`][key] ?? "on";
/* Why an item has no control: Erudition needs it, or the vault's setup
   sets it; null when the page may change it. */
function fixed(settings, kind, key) {
  if (settings.protected[`${kind}s`].includes(key)) return "Erudition needs this";
  if (!settings.protected.set_off?.[`${kind}s`].includes(key)) return null;
  return settings[`${kind}s`][key] === "name-only" ? "Name only by your setup" : "Off by your setup";
}
function fixedLine({kind, key}, live) {
  const why = live?.settings ? fixed(live.settings, kind, key) : null;
  return why ? h("p", {class: "setting small muted"}, why) : null;
}
function serverSwitch(node, live) {
  const settings = live?.settings, setting = node.setting;
  if (!settings || !setting || fixed(settings, "server", setting.key)) return null;
  const on = settingOf(settings, live.moving, "server", setting.key) !== "off";
  return h("button", {type: "button", role: "switch", class: "toggle", "aria-checked": String(on), "aria-label": `${node.label}, server`,
    "data-k": `switch server ${setting.key}`, onclick: () => live.change("server", setting.key, on ? "off" : "on")});
}
function control(name, {kind, key}, live) {
  const settings = live?.settings;
  if (!settings || !key) return null;
  const why = fixed(settings, kind, key);
  if (why) return h("p", {class: "setting small muted"}, why);
  const now = settingOf(settings, live.moving, kind, key);
  return h("div", {class: "setting segmented", role: "group", "aria-label": `${name}, ${kind}`}, SKILL_STATES.map(([state, label]) =>
    h("button", {type: "button", class: "choice", "aria-pressed": String(now === state), "data-k": `setting ${kind} ${key} ${state}`,
      onclick: () => { if (now !== state) live.change(kind, key, state); }}, label)));
}
/* "Turn off the N unused": every server loaded and never used since the
   last compaction that the page may turn off and that is still on. */
function allUnused(context, servers, live) {
  const settings = live?.settings;
  if (!settings || !live.offAll) return null;
  /* While it works the button stays, so the focus stays on it. */
  if (live.turningOff) return h("p", {class: "unused-all"}, h("button", {type: "button", "aria-disabled": "true", "data-k": unusedKey([])},
    "Turning off the unused\u2026"));
  const off = servers.filter(node => node.unused && node.setting && !fixed(settings, "server", node.setting.key)
    && settingOf(settings, live.moving, "server", node.setting.key) !== "off");
  if (!off.length) return null;
  const words = off.length === 1 ? `Turn off the unused one \u00b7 frees ${tokens(sum(off))}` : `Turn off the ${off.length} unused \u00b7 frees ${tokens(sum(off))}`;
  const keys = off.map(node => node.setting.key);
  return h("p", {class: "unused-all"}, h("button", {type: "button", "data-k": unusedKey(keys), onclick: () => live.offAll(keys)}, words));
}
/* Another set of servers is another control: the same words can stand for
   both, and a press meant for one turns nothing of the other off. */
export const unusedKey = keys => ["turn off unused", ...[...keys].sort()].join(" ");
const STATE_WORDS = {off: "off", "name-only": "name only"};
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

