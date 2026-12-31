/* The drawing every view shares: the context bar, the ridge of how a
   thread's context grew, and a thread's card. `ground` says what a drawing
   sits on, "canvas" or "panel", and picks the colour roles' forms.

   The contract views call (v17's Shared contracts):

   bar(groups, reserve, {ground, tokens, total}) -> a `div` with role img
     groups   {conversation, tools, servers, memory, system}, each in tokens,
              drawn in that order with 2 px gaps; null when what fills the
              context isn't known yet
     reserve  tokens held back at the end, hatched; null or 0 draws none
     ground   "canvas" (default) or "panel"
     tokens   the tokens in use, drawn as one neutral part; read only when
              `groups` is null
     total    the bar's whole in tokens; by default what is used plus the
              reserve, and what is left of it is drawn as Free (a thread's
              card passes `compacts_at + reserve`)

   ridge(points, marks, limit, {ground, interactive, wide}) -> a `div`
     points `[[iso, tokens]]` oldest first; marks `[{at, tokens, label,
     kind, adds}]`; limit where it compacts by itself, or null; interactive,
     the marks and the end take the focus and show a tip; wide, it is drawn
     for the width it has on the page (one such drawing a page), and a step
     that has `adds`, the tokens its item brought, is named beside its dot.

   legend(ground) -> the five groups' swatches and names.
   threadCard(row, {ground, group, level}) -> a row of `/api/active` as a card;
     group    the name of the T3 Code group it stands for, or null
     level    its title's heading level, 3 by default
   whereLine(row, group) -> the card's first line: project, machine, group
   fullness(row, ground) -> its share, tokens and bar */

import {address} from "./state.js";
import {h} from "./dom.js";
import {tokens as size, percent, time, unique} from "./format.js";

const SVG = "http://www.w3.org/2000/svg";
/* The plan's five groups, in the bar's order, with the legend's words. */
export const GROUPS = [["conversation", "Conversation"], ["tools", "Tool results"], ["servers", "Servers"], ["memory", "Memory"], ["system", "System"]];
const UNKNOWN = "what fills it isn't known yet";

function shape(tag, attrs = {}, ...kids) {
  const el = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attrs)) if (value != null) el.setAttribute(name, value);
  el.append(...kids);
  return el;
}
const count = n => Number.isFinite(n) && n > 0 ? n : 0;

/* --- the bar --- */

/* `groups` holds each group's tokens, or is null when what fills the
   context isn't known: then `tokens` is drawn as one neutral part. The
   bar's whole is `total` (by default what is used and the reserve); what
   is neither used nor held back is free, and `reserve`, held back at the
   end, is hatched. Parts share the width less their 2 px gaps by size; one
   under a pixel is still a pixel. */
export function bar(groups, reserve, {ground = "canvas", tokens = null, total = null} = {}) {
  const parts = groups ? GROUPS.map(([id, name]) => [id, name, count(groups[id])]) : [["unknown", `In use, ${UNKNOWN}`, count(tokens)]];
  const used = parts.reduce((sum, [, , n]) => sum + n, 0), held = count(reserve);
  const whole = Math.max(count(total), used + held), free = whole - used - held;
  const drawn = [...parts, ["free", "Free", free], ["reserve", "Held back", held]].filter(([, , n]) => n > 0);
  const said = drawn.map(([, name, n]) => `${name} ${size(n)}`).join(", ");
  return h("div", {class: `bar on-${ground}`, role: "img", "aria-label": groups ? said : `${said}: ${UNKNOWN}`},
    drawn.map(([id, name, n]) => {
      const part = h("i", {class: id, "data-part": id, title: `${name}: ${size(n)}`});
      part.style.flexGrow = String(n / whole);
      return part;
    }));
}
export function legend(ground = "canvas") {
  return h("ul", {class: `legend-row mono muted on-${ground}`}, GROUPS.map(([id, name]) => h("li", {}, h("i", {class: `swatch ${id}`, "aria-hidden": "true"}), name)));
}

/* --- the ridge --- */

const SMALL = {w: 400, h: 172}, WIDE_H = 220, SIDE = 6, TOP = 30, FOOT = 22, IDLE_MS = 10 * 60_000;
const CHAR = 5.6, LABEL_H = 15, PAD = 8;
let drawings = 0;

/* Each step is one unit along; a pause of more than ten minutes is two, so
   a nine-hour pause doesn't squeeze the rest of the day into a corner. */
function along(points, w) {
  const at = points.map(([when]) => Date.parse(when));
  const units = at.map((moment, i) => i === 0 ? 0 : moment - at[i - 1] > IDLE_MS ? 2 : 1);
  let sum = 0;
  const cumulative = units.map(unit => (sum += unit));
  return cumulative.map(units => sum ? SIDE + units / sum * (w - 2 * SIDE) : w - SIDE);
}
/* The drops: each point lower than half the one before is a compaction. */
const drops = points => points.flatMap(([when, tokens], i) => i && tokens < points[i - 1][1] / 2 ? [{at: when, from: points[i - 1][1], to: tokens}] : []);

/* Boxes in the drawing's units, each placed where it covers no other: above
   its point, below it, then further up; a label with no room is left out
   (the text alternative and the tip still say it). */
function place(labels, {w: wide, h: high}) {
  const placed = [];
  const clash = box => placed.some(other => box.x < other.x + other.w + 2 && other.x < box.x + box.w + 2 && box.y < other.y + other.h + 2 && other.y < box.y + box.h + 2);
  for (const label of labels) {
    const w = label.text.length * CHAR + PAD, x = Math.min(Math.max(label.x - (label.align === "end" ? w : w / 2), 0), wide - w);
    const tries = label.fixed != null ? [label.fixed] : [label.y - 12 - LABEL_H, label.y + 8, ...[1, 2, 3, 4].map(k => label.y - 12 - LABEL_H - k * (LABEL_H + 3))];
    const box = tries.map(y => ({...label, x, y, w, h: LABEL_H})).find(box => box.y >= 0 && box.y + box.h <= high - FOOT - 2 && !clash(box));
    if (box) placed.push(box);
  }
  return placed;
}

/* The names at the jumps, for the largest first. Each stands beside its dot,
   best where the line leaves the drawing free, which is up and to the left of
   a dot that the line rises to, else over the hatching. One that would lie
   over a label, a dot, where it compacts or the edge is left out: its dot's
   tip says it. */
const NAME_H = 11, NAME_MOST = 28, GAP = 2;
const wideness = text => [...text].reduce((sum, one) => sum + (one.codePointAt(0) < 0x250 ? CHAR : 2 * CHAR), 0);
export function shortened(name) {
  const all = [...name], tail = 12;
  return all.length <= NAME_MOST ? name : `${all.slice(0, NAME_MOST - tail - 1).join("")}\u2026${all.slice(-tail).join("")}`;
}
function names(steps, taken, line, {w: wide, h: high}) {
  const placed = [];
  const over = (box, other) => box.x < other.x + other.w + GAP && other.x < box.x + box.w + GAP && box.y < other.y + other.h + GAP && other.y < box.y + box.h + GAP;
  /* What a box has of the line above its lower edge: null for none, else how much of the line it hides. */
  const hides = box => {
    let hidden = null;
    line.forEach(([x, y], i) => {
      const [from, at] = line[i - 1] ?? [x, y], left = Math.max(from, box.x - GAP), right = Math.min(x, box.x + box.w + GAP);
      if (left > right) return;
      const height = where => x === from ? where === left ? at : y : at + (y - at) * (where - from) / (x - from);
      const [high, low] = [height(left), x === from ? y : height(right)].sort((a, b) => a - b);
      if (high >= box.y + box.h + GAP) return;
      const part = low > high ? Math.max(Math.min(low, box.y + box.h) - Math.max(high, box.y), 0) / (low - high) : +(high >= box.y);
      hidden += part * Math.hypot(right - left, low - high);
    });
    return hidden;
  };
  for (const step of steps) {
    const item = shortened(step.label), adds = ` +${size(step.adds)}`, w = wideness(item) + adds.length * CHAR;
    const tries = [[-SIDE - 4 - w, -NAME_H / 2 - 1], ...[0, 1].flatMap(up => [-SIDE - w, SIDE, -w / 2].map(along => [along, -NAME_H - 5 - up * (NAME_H + GAP)])), [SIDE, 5], [-SIDE - w, 5]];
    const fits = tries.map(([x, y]) => ({item, adds, x: step.x + x, y: step.y + y, w, h: NAME_H, isBefore: x < 0}))
      .filter(box => box.x >= 0 && box.x + box.w <= wide && box.y >= 0 && box.y + box.h <= high - FOOT && ![...taken, ...placed].some(other => over(box, other)));
    const box = fits.find(box => hides(box) === null) ?? fits.sort((a, b) => hides(a) - hides(b))[0];
    if (box) placed.push(box);
  }
  return placed;
}

/* A step's largest item as the ridge names it: a path by its file name,
   written with either separator, as `threadpage._label` does for Home. */
export const stepName = item => item.target_kind === "path" ? item.target.replace(/[\\/]+$/, "").split(/[\\/]/).pop() || item.target || item.name
  : item.target || item.name;

/* The drawing for `frame`, its width and height, and the places in it, in
   hundredths, that have a tip. The limit, each compaction and the end are
   boxed; a step is a dot, named in its tip and the text alternative. */
function plotted(points, marks, limit, frame, isNamed) {
  const {w: W, h: H} = frame, BOTTOM = H - FOOT;
  const id = `hatch-${++drawings}`, xs = along(points, W), last = points.at(-1);
  const top = Math.max(count(limit), ...points.map(([, tokens]) => count(tokens)), 1);
  const y = tokens => BOTTOM - count(tokens) / top * (BOTTOM - TOP);
  const xy = points.map(([, tokens], i) => [xs[i], y(tokens)]);
  const nearest = when => {
    const moment = Date.parse(when);
    let best = -1;
    points.forEach(([at], i) => { if (best < 0 || Math.abs(Date.parse(at) - moment) < Math.abs(Date.parse(points[best][0]) - moment)) best = i; });
    return best;
  };
  const shown = (marks ?? []).map(mark => ({...mark, i: nearest(mark.at)})).filter(mark => mark.i >= 0)
    .map(mark => ({...mark, tokens: mark.tokens ?? points[mark.i][1], x: xs[mark.i], y: y(mark.tokens ?? points[mark.i][1])})).sort((a, b) => a.x - b.x);
  const labels = place([
    ...(limit ? [{text: `COMPACTS AT ${size(limit).toUpperCase()}`, x: 0, y: 0, fixed: Math.max(y(limit) - LABEL_H - 2, 0), kind: "limit"}] : []),
    ...(last ? [{text: `NOW ${size(last[1]).toUpperCase()}`, x: W - SIDE, y: y(last[1]), align: "end", kind: "now"}] : []),
    ...shown.filter(mark => mark.kind === "compaction")
      .map(mark => ({text: String(mark.label ?? "").toUpperCase(), x: mark.x, y: mark.y, kind: "compaction"})).filter(label => label.text),
  ], frame);
  const dots = [...shown.map(({x, y}) => [x, y, 3.5]), ...xy.slice(-1).map(([x, y]) => [x, y, 4.5])].map(([x, y, r]) => ({x: x - r, y: y - r, w: 2 * r, h: 2 * r}));
  const jumps = isNamed ? names(shown.filter(mark => mark.kind === "step" && mark.label && mark.adds).sort((a, b) => b.growth - a.growth),
    [...labels, ...dots, ...(limit ? [{x: 0, y: y(limit), w: W, h: 0}] : [])], xy, frame) : [];
  const line = xy.map(([x, at]) => `${x.toFixed(2)},${at.toFixed(2)}`).join(" ");
  const svg = shape("svg", {viewBox: `0 0 ${W} ${H}`, class: "ridge-plot", role: "img", "aria-label": said(points, limit, shown.filter(mark => mark.kind === "step" && mark.label))},
    shape("defs", {}, shape("pattern", {id, width: 5, height: 5, patternUnits: "userSpaceOnUse", patternTransform: "rotate(40)"},
      shape("line", {class: "hatch", x1: 0, y1: 0, x2: 0, y2: 5}))),
    shape("rect", {class: "plot", x: SIDE, y: TOP, width: W - 2 * SIDE, height: BOTTOM - TOP}),
    limit ? shape("line", {class: "limit", x1: 0, x2: W, y1: y(limit), y2: y(limit)}) : "",
    xy.length > 1 ? shape("polygon", {class: "fill", fill: `url(#${id})`, points: `${xs[0]},${BOTTOM} ${line} ${xs.at(-1)},${BOTTOM}`}) : "",
    shape("line", {class: "base", x1: 0, x2: W, y1: BOTTOM, y2: BOTTOM}),
    shape("polyline", {class: "line", points: line}),
    ...shown.map(mark => shape("circle", {class: "mark", cx: mark.x, cy: mark.y, r: 3.5})),
    xy.length ? shape("circle", {class: "end", cx: xy.at(-1)[0], cy: xy.at(-1)[1], r: 4.5}) : "",
    ...labels.map(box => shape("g", {class: `label ${box.kind}`}, shape("rect", {x: box.x, y: box.y, width: box.w, height: box.h, rx: 2}),
      shape("text", {x: box.x + box.w / 2, y: box.y + 10.5, "text-anchor": "middle"}, box.text))),
    ...jumps.map(box => shape("text", {class: "jump", x: box.isBefore ? box.x + box.w : box.x, y: box.y + 8.5, "text-anchor": box.isBefore ? "end" : null}, shape("tspan", {}, box.item), box.adds)),
    ...(points.length ? [shape("text", {class: "axis", x: 0, y: H - 6}, time(points[0][0])),
      points.length > 1 ? shape("text", {class: "axis", x: W, y: H - 6, "text-anchor": "end"}, time(last[0])) : ""] : []));
  const spots = points.length ? [...shown, {x: xy.at(-1)[0], y: xy.at(-1)[1], at: last[0], tokens: last[1], label: "Now", key: "mark now"}] : [];
  return {svg, spots: spots.map(spot => ({...spot, left: `${spot.x / W * 100}%`, top: `${spot.y / H * 100}%`}))};
}

/* The wide drawing is made for the width it has, so its letters are the same
   at every one. A new one is made for the width of the one before, and again,
   before it is painted, when it gets another. A drawing whose dot has the
   focus stays in the page and takes in the parts of the next one (live.js), so
   what is drawn is kept here and not with it. The id tells it from the small
   one, which it never stands in for: only this one is watched. */
const broad = {width: 900, plot: null};
const watcher = new ResizeObserver(entries => {
  for (const {target, contentRect: {width}} of entries) {
    if (!target.isConnected) watcher.unobserve(target);
    else if (width > 0 && Math.abs(width - broad.width) > 0.01) {
      broad.width = width;
      refit(target);
    }
  }
});
function refit(el) {
  const {svg, spots} = broad.plot();
  el.querySelector("svg").replaceWith(svg);
  el.querySelectorAll(".at").forEach((dot, i) => Object.assign(dot.style, {left: spots[i].left, top: spots[i].top}));
  const dot = el.querySelector(".tip:not([hidden])") && el.querySelector(".at:is(.hot, :focus)");
  if (dot) show(dot);
}

export function ridge(points, marks, limit, {ground = "canvas", interactive = false, wide = false} = {}) {
  const anew = () => plotted(points, marks, limit, wide ? {w: broad.width, h: WIDE_H} : SMALL, wide), {svg, spots} = anew();
  const plot = h("div", {class: `ridge on-${ground}`, id: wide ? "wide-ridge" : null}, svg);
  if (interactive && points.length) tips(plot, spots);
  if (wide) {
    broad.plot = anew;
    watcher.observe(plot);
  }
  return plot;
}
function said(points, limit, steps) {
  if (!points.length) return "How the context grew: nothing yet.";
  const now = points.at(-1)[1], falls = drops(points);
  return [`How the context grew: now ${size(now)}${limit ? ` of ${size(limit)}` : ""}`, limit ? `compacts at ${size(limit)}` : null,
    falls.length ? falls.map(fall => `compacted at ${time(fall.at)} from ${size(fall.from)} to ${size(fall.to)}`).join(", ") : "not compacted yet",
    steps.length ? `the costliest steps: ${steps.map(step => `${time(step.at)} ${step.label}`).join(", ")}` : null]
    .filter(Boolean).join("; ") + ".";
}
/* A tip on hover and focus, gone on Escape, on blur and when the pointer
   leaves. Points close together have overlapping hover areas, so the
   pointer shows the point nearest it, within a point's reach. */
const REACH_PX = 12;
/* The mark whose tip the focus shows, by its key: a new drawing of the ridge
   shows it again, where the mark is now. A mark that keeps the focus stands
   in the new drawing, so what it needs is read from the page. */
let told = null;
function tips(plot, spots) {
  const tip = h("div", {class: "tip", hidden: true, "aria-hidden": "true"});
  const keys = unique(spots.map(spot => spot.key ?? `mark ${spot.at}`));
  const dots = spots.map((spot, i) => {
    const dot = h("button", {type: "button", class: "at", "data-k": keys[i], "data-head": `${time(spot.at)} · ${size(spot.tokens ?? 0)}`, "data-label": spot.label || null,
      "aria-label": `${time(spot.at)}: ${size(spot.tokens ?? 0)}${spot.label ? `, ${spot.label}` : ""}`,
      onfocus: event => { told = event.currentTarget.dataset.k; show(event.currentTarget); }, onblur: event => { told = null; hide(event.currentTarget.closest(".ridge")); },
      onkeydown: event => { if (event.key === "Escape") { told = null; hide(event.currentTarget.closest(".ridge")); event.preventDefault(); } }});
    Object.assign(dot.style, {left: spot.left, top: spot.top});
    return dot;
  });
  plot.addEventListener("pointermove", event => {
    const all = [...plot.querySelectorAll(".at")], reach = all.map(dot => dot.getBoundingClientRect())
      .map(box => Math.hypot(box.left + box.width / 2 - event.clientX, box.top + box.height / 2 - event.clientY));
    const near = all[reach.reduce((best, d, i) => d <= REACH_PX && (best < 0 || d < reach[best]) ? i : best, -1)];
    point(plot, near);
    near ? show(near) : hide(plot);
  });
  plot.addEventListener("pointerleave", () => { point(plot, null); hide(plot); });
  plot.append(...dots, tip);
  const again = told && dots.find(dot => dot.dataset.k === told);
  if (again) show(again);
}
function show(dot) {
  const tip = dot.closest(".ridge").querySelector(".tip"), {head, label} = dot.dataset;
  tip.replaceChildren(h("p", {class: "head"}, head), label ? h("p", {}, label) : "");
  tip.style.left = dot.style.left;
  tip.style.top = dot.style.top;
  tip.classList.toggle("left", parseFloat(dot.style.left) > 50);
  tip.hidden = false;
}
const hide = plot => { plot.querySelector(".tip").hidden = true; };
const point = (plot, dot) => { for (const one of plot.querySelectorAll(".at")) one.classList.toggle("hot", one === dot); };

/* --- a thread's card --- */

const STATE = {working: ["ok", "Working"], waiting: ["accent", "Waiting on your answer"]};
function stateLine(row) {
  const [dot, words] = STATE[row.state] ?? ["quiet", row.since ? `Idle since ${time(row.since)}` : "Idle"];
  return h("p", {class: "state mono muted"}, h("span", {class: `dot ${dot}`, "aria-hidden": "true"}), words);
}
export const letterOf = project => String(project?.letter ?? project?.name ?? "").slice(0, 1).toUpperCase();
/* Project and machine, and behind them the name of the group whose only
   thread here it is, cut where the line ends. */
export function whereLine(row, group = null) {
  const letter = letterOf(row.project), where = [row.project?.name, row.machine].filter(Boolean).join(" \u00b7 ");
  if (!where && !group) return null;
  return h("p", {class: "where mono muted"}, letter ? [h("i", {class: "tile", "aria-hidden": "true"}, letter), " "] : null,
    group ? [where ? h("span", {}, `${where} \u00b7\u00a0`) : null, h("bdi", {class: "in-group", title: group}, group)] : where);
}
export function fullness(row, ground) {
  const of = row.tokens == null ? null : row.compacts_at ? `${size(row.tokens)} of ${size(row.compacts_at)}` : `${size(row.tokens)} tokens`;
  return [h("div", {class: "figures"}, row.share == null ? h("span", {class: "small muted"}, "Size not known yet")
    : h("span", {class: row.near ? "numeral accent" : "numeral"}, percent(row.share)), of ? h("span", {class: "mono muted"}, of) : null),
  bar(row.groups, row.reserve, {ground, tokens: row.tokens, total: row.compacts_at ? row.compacts_at + count(row.reserve) : null})];
}
/* A row of `/api/active` as the frames draw a thread that isn't featured:
   project and machine, its title (the link to its page), how full, the bar
   and its state. */
export function threadCard(row, {ground = "canvas", group = null, level = 3} = {}) {
  return h("article", {class: `thread-card on-${ground}`}, whereLine(row, group),
    h(`h${level}`, {class: "card-title"}, h("a", {href: address("thread", row.thread), "data-k": `card ${row.thread}`}, row.title || "Untitled")),
    fullness(row, ground), stateLine(row));
}
