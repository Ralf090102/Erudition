/* How full a thread's context is: the bar, what fills it, how it grew. The
   bar's whole width is the point where the thread compacts by itself. */

import {S} from "./state.js";
import {h, btn, flip} from "./dom.js";
import {tokens, percent, times, time, moment, dayOf} from "./format.js";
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
export function contextPart(context, asking) {
  const key = "what fills it", open = S.open.has(key), parts = filled(context);
  const bar = filling(h("div", {class: "context", role: "img", "aria-label": `${fullness(context)}: ${parts.map(part => `${part.name} ${size(part, context)}`).join("; ")}`},
    parts.map(part => grown(h("span", {class: `part ${part.group}`, title: `${part.name}: ${tokens(part.tokens)} tokens`}), part.tokens)),
    context.limit ? grown(h("span", {class: "part free", title: "Free"}), whole(context) - context.tokens) : null));
  return [bar, btn(open ? "Hide what fills it" : "Show what fills it", () => flip(key), key, "text small"),
    open ? h("section", {class: "card", id: "fills", "aria-label": "What fills it"}, legend(context, parts, asking), growth(context)) : null];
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

/* --- how it grew: size over time, a dashed line where it compacts --- */

const W = 480, H = 90;
function growth(context) {
  const points = context.growth.map(([at, size]) => ({at, ms: Date.parse(at), size})).filter(point => !Number.isNaN(point.ms));
  if (points.length < 2) return null;
  const first = points[0], last = points.at(-1), top = Math.max(context.limit ?? 0, ...points.map(point => point.size)) || 1;
  const x = point => last.ms === first.ms ? 0 : (point.ms - first.ms) / (last.ms - first.ms) * W;
  const y = size => H - 2 - size / top * (H - 6);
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
  return h("div", {class: "growth"}, h("div", {class: "row"}, h("h3", {}, "How it grew"), readout), chart,
    h("div", {class: "axis small muted"}, h("span", {}, label(first)), marked(h("span", {class: "fell"}, middle), falls.length === 1 ? x(falls[0]) / W : 0.5), h("span", {}, end)));
}
