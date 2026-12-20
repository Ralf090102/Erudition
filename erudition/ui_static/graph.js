/* A project's links as a graph (D10, T8), drawn in the project view's Links
   band from `/api/project`'s `links`: the project in the middle, a node per
   linked note by kind, the notes one step further as dots, hairline edges.

   picture(links, title, width) -> {width, height, centre, nodes, dots}
     the layout alone, in pixels: a force layout with a fixed seed and a
     fixed number of steps, so the same data and width give the same
     picture; every node, label and dot inside `width` by `height`.
   graph(links, {title, key}) -> the band's drawing: an image named with the
     counts by kind, then the nodes as a list of links (one Tab stop, the
     arrow keys between them, in the list's order). It is laid out for the
     width it is given and again when that width changes. It never moves
     once drawn: there is no animation to settle.
   legend(links) -> the kinds drawn, and "One step further" when dots are.
   inListOrder(nodes) -> the nodes by kind, as the list shows them.
   nameOf(node, nodes) -> its title, with its folder when another node
     has the same title. */

import {address} from "./state.js";
import {h} from "./dom.js";
import {folderName, plural} from "./format.js";

const SVG = "http://www.w3.org/2000/svg";
export const KINDS = [["project", "Projects", "Project"], ["note", "Notes", "Note"], ["memory", "Memories", "Memory"],
  ["daily", "Daily notes", "Daily"], ["web", "On the web", "Web"]];
const COUNTED = {project: ["project", "projects"], note: ["note", "notes"], memory: ["memory", "memories"],
  daily: ["daily note", "daily notes"], web: ["web link", "web links"]};
const WEB = /^https?:\/\//i;
const SEED = 20261219, STEPS = 260, PASSES = 240;
const CUT = 22, LABEL_SIZE = 10, ADVANCE = 0.6 * LABEL_SIZE + 0.6, LABEL_HEIGHT = 12, LABEL_GAP = 5, SPACE = 6;
const CENTRE_RADIUS = 9, RING = 16, DOT = 2.5;

/* --- what the nodes are called --- */

export function inListOrder(nodes) {
  return KINDS.flatMap(([kind]) => nodes.filter(node => node.kind === kind));
}
export function nameOf(node, nodes) {
  const twin = nodes.some(other => other !== node && other.title === node.title);
  const folder = node.path.split("/").slice(0, -1).join("/");
  return twin && folder && node.kind !== "web" ? `${node.title} (${folderName(folder)})` : node.title;
}
export const cutTitle = title => title.length > CUT ? `${title.slice(0, CUT - 1)}\u2026` : title;
const labelWidth = text => text.length * ADVANCE;

/* "Mill's links: 1 project, 5 notes, and 4 notes one step further." */
function said(links, title) {
  const kinds = KINDS.map(([kind]) => [kind, links.nodes.filter(node => node.kind === kind).length]).filter(([, n]) => n)
    .map(([kind, n]) => `${n} ${COUNTED[kind][n === 1 ? 0 : 1]}`);
  const further = links.points.length ? `${plural(links.points.length, "note")} one step further` : null;
  const parts = [...kinds, further].filter(Boolean);
  const listed = parts.length > 1 ? `${parts.slice(0, -1).join(", ")}, and ${parts.at(-1)}` : parts.join("");
  return `${title}'s links: ${listed}.${links.more ? ` ${links.more} more not shown.` : ""}`;
}

/* --- the layout --- */

function seeded(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

/* A node's box holds its shape and the label under it. */
function boxOf(node) {
  const half = Math.max(node.r + 3, (node.label ? labelWidth(node.label) : 0) / 2 + SPACE / 2);
  return {left: node.x - half, right: node.x + half, top: node.y - node.r - 3, bottom: node.y + node.r + (node.label ? LABEL_GAP + LABEL_HEIGHT : 3)};
}
const meets = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;

function heightFor(width, nodes) {
  const area = nodes.reduce((sum, node) => { const box = boxOf({...node, x: 0, y: 0}); return sum + (box.right - box.left + 18) * (box.bottom - box.top + 18); }, 0);
  return Math.round(clamp(Math.max(150 + 9 * nodes.length, area * 2 / width + 70), 190, 560));
}

/* Fruchterman and Reingold in a square of side 2 around the project, which
   stays at the middle; then the square is stretched to the band. */
function spread(nodes, edges, random) {
  const n = nodes.length, k = 1.7 / Math.sqrt(n + 1), most = Math.max(1, ...nodes.map(node => node.links));
  const at = nodes.map((node, i) => {
    const angle = i * 2.399963 + random() * 0.5, distance = 0.35 + 0.55 * random();
    return [Math.cos(angle) * distance, Math.sin(angle) * distance];
  });
  for (let step = 0; step < STEPS; step++) {
    const reach = 0.1 * (1 - step / STEPS) + 0.002, push = at.map(() => [0, 0]);
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const dx = at[i][0] - at[j][0], dy = at[i][1] - at[j][1], d = Math.max(1e-3, Math.hypot(dx, dy)), f = k * k / d / d;
        push[i][0] += dx * f; push[i][1] += dy * f; push[j][0] -= dx * f; push[j][1] -= dy * f;
      }
      const [x, y] = at[i], d = Math.max(1e-3, Math.hypot(x, y));
      const away = k * k / d / d, pull = d / k * (0.55 + 0.45 * nodes[i].links / most);
      push[i][0] += x * (away - pull); push[i][1] += y * (away - pull);
    }
    for (const [a, b] of edges) {
      const dx = at[a][0] - at[b][0], dy = at[a][1] - at[b][1], f = Math.hypot(dx, dy) / k * 0.3;
      push[a][0] -= dx * f; push[a][1] -= dy * f; push[b][0] += dx * f; push[b][1] += dy * f;
    }
    for (let i = 0; i < n; i++) {
      const [dx, dy] = push[i], d = Math.hypot(dx, dy), move = d > reach ? reach / d : 1;
      at[i][0] = clamp(at[i][0] + dx * move, -1, 1);
      at[i][1] = clamp(at[i][1] + dy * move, -1, 1);
    }
  }
  return at;
}

/* Boxes that meet are pushed apart along the shorter overlap; the project
   holds still, and nothing leaves the band. */
function separate(all, width, height) {
  const keepIn = node => {
    const box = boxOf(node);
    node.x += Math.max(0, 1 - box.left) - Math.max(0, box.right - (width - 1));
    node.y += Math.max(0, 1 - box.top) - Math.max(0, box.bottom - (height - 1));
  };
  for (let pass = 0; pass < PASSES; pass++) {
    let moved = false;
    for (let i = 0; i < all.length; i++) {
      for (let j = i + 1; j < all.length; j++) {
        const a = boxOf(all[i]), b = boxOf(all[j]);
        const across = Math.min(a.right, b.right) - Math.max(a.left, b.left) + 2, down = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) + 2;
        if (across <= 0 || down <= 0) continue;
        moved = true;
        const [one, other] = [all[i], all[j]], share = one.fixed ? [0, 1] : other.fixed ? [1, 0] : [0.5, 0.5];
        if (across < down) {
          const sign = one.x < other.x || (one.x === other.x && i < j) ? -1 : 1;
          one.x += sign * across * share[0]; other.x -= sign * across * share[1];
        } else {
          const sign = one.y < other.y || (one.y === other.y && i < j) ? -1 : 1;
          one.y += sign * down * share[0]; other.y -= sign * down * share[1];
        }
      }
    }
    for (const node of all) if (!node.fixed) keepIn(node);
    if (!moved) break;
  }
}

/* Where crowded, a label is dropped from the smaller nodes: it would cover
   another label or a shape. The title stays on hover and in the list. */
function dropCrowdedLabels(all) {
  const kept = [];
  const shapes = all.map(node => ({left: node.x - node.r, right: node.x + node.r, top: node.y - node.r, bottom: node.y + node.r}));
  const ranked = all.map((node, i) => [node, i]).sort(([a, i], [b, j]) => (b.fixed - a.fixed) || (b.links - a.links) || i - j);
  for (const [node, i] of ranked) {
    if (!node.label) continue;
    const half = labelWidth(node.label) / 2, top = node.y + node.r + LABEL_GAP - 1;
    const box = {left: node.x - half, right: node.x + half, top, bottom: top + LABEL_HEIGHT};
    if (kept.some(other => meets(box, other)) || shapes.some((shape, j) => j !== i && meets(box, shape))) node.label = null;
    else kept.push(box);
  }
}

export function picture(links, title, width) {
  width = Math.max(120, Math.round(width));
  const random = seeded(SEED), most = Math.max(1, ...links.nodes.map(node => node.links));
  const ordered = inListOrder(links.nodes), index = new Map(ordered.map((node, i) => [node.path, i]));
  const nodes = ordered.map(node => ({...node, name: nameOf(node, links.nodes), label: cutTitle(nameOf(node, links.nodes)),
    r: 4 + 3 * Math.sqrt(Math.max(0, node.links - 1) / Math.max(1, most - 1)), x: 0, y: 0}));
  const edges = links.edges.map(([a, b]) => [index.get(a), index.get(b)]).filter(([a, b]) => a != null && b != null);
  const centreNode = {fixed: true, label: cutTitle(title), r: RING, links: Infinity, x: 0, y: 0};
  const height = heightFor(width, [centreNode, ...nodes]);
  Object.assign(centreNode, {x: width / 2, y: height / 2});
  const at = spread(nodes, edges, random);
  const fill = clamp(0.3 + 0.06 * nodes.length, 0.3, 1), reachX = (width / 2 - 40) * fill, reachY = (height / 2 - 24) * fill;
  nodes.forEach((node, i) => Object.assign(node, {x: width / 2 + at[i][0] * reachX, y: height / 2 + at[i][1] * reachY}));
  const all = [centreNode, ...nodes];
  separate(all, width, height);
  centre(all, width, height);
  dropCrowdedLabels(all);
  return {width, height, title, centre: centreNode, nodes, edges, dots: placeDots(links.points, nodes, index, centreNode, width, height)};
}

/* The drawing's bounds are put in the middle of the band. */
function centre(all, width, height) {
  const found = all.map(boxOf);
  const left = Math.min(...found.map(box => box.left)), right = Math.max(...found.map(box => box.right));
  const top = Math.min(...found.map(box => box.top)), bottom = Math.max(...found.map(box => box.bottom));
  const dx = Math.round((width - right - left) / 2), dy = Math.round((height - bottom - top) / 2);
  for (const node of all) { node.x += dx; node.y += dy; }
}

/* A dot sits just outside the node it hangs from, away from the project,
   fanned out from the others of that node; a dot of two nodes sits between
   them. */
function placeDots(points, nodes, index, centreNode, width, height) {
  const fan = new Map();
  return points.map(point => {
    const of = point.of.map(path => index.get(path)).filter(i => i != null);
    if (!of.length) return null;
    const key = of.join(" "), turn = fan.get(key) ?? 0;
    fan.set(key, turn + 1);
    const x0 = of.reduce((sum, i) => sum + nodes[i].x, 0) / of.length, y0 = of.reduce((sum, i) => sum + nodes[i].y, 0) / of.length;
    const out = Math.atan2(y0 - centreNode.y, x0 - centreNode.x) || 0;
    const angle = out + (turn % 2 ? 1 : -1) * Math.ceil(turn / 2) * 0.42;
    const reach = (of.length > 1 ? 6 : Math.max(...of.map(i => nodes[i].r)) + 11) + 6 * Math.floor(turn / 8);
    return {of, x: clamp(x0 + Math.cos(angle) * reach, DOT + 1, width - DOT - 1), y: clamp(y0 + Math.sin(angle) * reach, DOT + 1, height - DOT - 1)};
  }).filter(Boolean);
}

/* --- drawing --- */

function shape(tag, attrs = {}, ...kids) {
  const el = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attrs)) if (value != null) el.setAttribute(name, value);
  el.append(...kids);
  return el;
}
const round = n => Math.round(n * 10) / 10;
function nodeShape(node, i) {
  const {x, y, r} = node, hollow = node.kind === "daily" || node.kind === "web";
  const attrs = {class: `node of-${node.kind}${hollow ? " hollow" : ""}`, "data-n": i};
  return node.kind === "project" || node.kind === "web"
    ? shape("rect", {...attrs, x: round(x - r), y: round(y - r), width: round(2 * r), height: round(2 * r), rx: node.kind === "project" ? 2 : 0})
    : shape("circle", {...attrs, cx: round(x), cy: round(y), r: round(r)});
}
const line = (cls, a, b, more = {}) => shape("line", {class: cls, x1: round(a.x), y1: round(a.y), x2: round(b.x), y2: round(b.y), ...more});
const textUnder = (cls, node) => shape("text", {class: cls, x: round(node.x), y: round(node.y + node.r + LABEL_GAP + LABEL_HEIGHT - 3), "text-anchor": "middle"}, node.label);

function linkOf(node) {
  if (node.kind === "web") return WEB.test(node.path) ? {href: node.path, target: "_blank", rel: "noreferrer"} : {};
  return {href: address(node.kind === "project" ? "project" : "note", node.path)};
}

/* The width a graph was last drawn at, by its key, so a redraw draws at once
   at the width it will have, and the focus a redraw gives back finds its
   node. */
const widths = new Map(), current = new Map();
let hints = 0;
const watcher = new ResizeObserver(entries => {
  for (const {target, contentRect} of entries) {
    if (!target.isConnected) { watcher.unobserve(target); continue; }
    const width = Math.round(contentRect.width);
    if (width > 0 && width !== target.drawnAt) {
      widths.set(target.graphKey, width);
      fill(target, width);
    }
  }
});

/* A graph first drawn under a key is filled once its width is measured,
   before it is painted, so it never shows at a width it doesn't have. */
export function graph(links, {title, key}) {
  const el = h("div", {class: "graph"});
  Object.assign(el, {graphKey: key, links, title});
  if (widths.has(key)) fill(el, widths.get(key));
  watcher.observe(el);
  return el;
}

/* The last layout of each graph, kept while its links, title and width are
   the same: a rail poll reads the project again and would redo it. */
const layouts = new Map();
function laidOut(links, title, width) {
  const same = JSON.stringify([links, title, width]), kept = layouts.get(title);
  if (kept?.same === same) return kept.drawn;
  const drawn = picture(links, title, width);
  layouts.set(title, {same, drawn});
  return drawn;
}

function fill(el, width) {
  const {links, title, graphKey: key} = el, drawn = laidOut(links, title, width), {nodes, edges, dots, centre: middle} = drawn;
  const had = el.contains(document.activeElement) ? document.activeElement.dataset.k : null;
  el.drawnAt = drawn.width;
  el.style.height = `${drawn.height}px`;
  const lines = [...nodes.map((node, i) => line("spoke", middle, node, {"data-n": i})),
    ...edges.map(([a, b]) => line("edge", nodes[a], nodes[b], {"data-a": a, "data-b": b})),
    ...dots.flatMap(dot => dot.of.map(i => line("twig", dot, nodes[i], {"data-n": i})))];
  const svg = shape("svg", {role: "img", "aria-label": said(links, title), width: drawn.width, height: drawn.height, viewBox: `0 0 ${drawn.width} ${drawn.height}`},
    shape("g", {class: "lines"}, ...lines),
    shape("g", {}, ...dots.map(dot => shape("circle", {class: "dot", cx: round(dot.x), cy: round(dot.y), r: DOT}))),
    shape("circle", {class: "ring", cx: round(middle.x), cy: round(middle.y), r: RING}),
    shape("circle", {class: "centre", cx: round(middle.x), cy: round(middle.y), r: CENTRE_RADIUS}),
    ...nodes.map(nodeShape),
    shape("g", {"aria-hidden": "true"}, textUnder("label centre-label", middle), ...nodes.filter(node => node.label).map(node => textUnder("label", node))));
  const kept = current.get(key), chosen = nodes.some(node => node.path === kept) ? kept : nodes[0]?.path;
  const tip = h("p", {class: "graph-tip", "aria-hidden": "true", hidden: true});
  const hint = h("p", {class: "graph-hint mono", id: `graph-hint-${++hints}`}, "Arrow keys move between the notes");
  const hits = nodes.map((node, i) => {
    const box = boxOf(node);
    const hit = h("a", {class: "node-link", ...linkOf(node), "data-k": `node ${node.path}`, tabindex: node.path === chosen ? 0 : -1, "aria-describedby": hint.id,
      onfocus: () => { choose(el, key, i, nodes); mark(el, i, node, tip); }, onblur: () => unmark(el, tip), onpointerenter: () => mark(el, i, node, tip),
      onpointerleave: () => { if (document.activeElement !== hit) back(el, nodes, tip); }},
    h("span", {class: "name"}, node.name));
    Object.assign(hit.style, {left: `${round(box.left)}px`, top: `${round(box.top)}px`, width: `${round(box.right - box.left)}px`, height: `${round(box.bottom - box.top)}px`});
    return h("li", {}, hit);
  });
  const list = h("ul", {class: "graph-nodes", onkeydown: event => step(event, el, nodes, key)}, hits);
  el.replaceChildren(svg, list, tip, hint);
  if (had) el.querySelector(`[data-k="${CSS.escape(had)}"]`)?.focus({preventScroll: true});
}

/* The arrow keys move between the nodes in the list's order, round. */
function step(event, el, nodes, key) {
  const moves = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1, Home: "first", End: "last"};
  if (!(event.key in moves) || !nodes.length) return;
  event.preventDefault();
  const at = nodes.findIndex(node => `node ${node.path}` === document.activeElement?.dataset.k), move = moves[event.key];
  const next = move === "first" ? 0 : move === "last" ? nodes.length - 1 : (Math.max(0, at) + move + nodes.length) % nodes.length;
  choose(el, key, next, nodes);
  el.querySelectorAll(".node-link")[next].focus();
}
/* The node last focused is the graph's one Tab stop. */
function choose(el, key, at, nodes) {
  current.set(key, nodes[at].path);
  el.querySelectorAll(".node-link").forEach((hit, i) => hit.setAttribute("tabindex", i === at ? "0" : "-1"));
}

function mark(el, i, node, tip) {
  unmark(el, tip);
  for (const part of el.querySelectorAll(`[data-n="${i}"], [data-a="${i}"], [data-b="${i}"]`)) part.classList.add("on");
  const box = boxOf(node), above = box.top > 26;
  tip.textContent = node.name;
  tip.hidden = false;
  tip.classList.toggle("below", !above);
  tip.classList.toggle("start", node.x < 140);
  tip.classList.toggle("end", node.x > el.drawnAt - 140);
  Object.assign(tip.style, {left: `${round(node.x)}px`, top: `${round(above ? box.top - 4 : box.bottom + 4)}px`});
}
/* The pointer leaving a node gives the marks back to the focused one. */
function back(el, nodes, tip) {
  const at = nodes.findIndex(node => `node ${node.path}` === document.activeElement?.dataset.k);
  at >= 0 && el.contains(document.activeElement) ? mark(el, at, nodes[at], tip) : unmark(el, tip);
}
function unmark(el, tip) {
  for (const part of el.querySelectorAll(".on")) part.classList.remove("on");
  tip.hidden = true;
}

/* In the frame's order: the circles, then the squares. */
const LEGEND = ["note", "memory", "daily", "project", "web"];
export function legend(links) {
  const kinds = LEGEND.map(kind => KINDS.find(([one]) => one === kind)).filter(([kind]) => links.nodes.some(node => node.kind === kind));
  return h("ul", {class: "graph-legend mono muted", "aria-label": "What the shapes mean"},
    kinds.map(([kind, , word]) => h("li", {}, h("i", {class: `key of-${kind}`, "aria-hidden": "true"}), word)),
    links.points.length ? h("li", {}, h("i", {class: "key further", "aria-hidden": "true"}), "One step further") : null);
}
