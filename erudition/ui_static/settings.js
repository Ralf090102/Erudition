/* Settings (D12, T11): the look and how the page behaves, kept for this
   account on this machine. Six tabs across the full width, the tab in the
   address (`#/settings/<tab>`), so a tab can be linked and Back works.
   Appearance, Home and Context window change settings; Account and access,
   Machines and About only show what the server gives.

   A row is a name, one line about it and its control on the right. A
   control saves on change and says "Saved" by its row; a refused save puts
   the control back and says why. */

import {S, address, draw, drawSoon, say} from "./state.js";
import {h, btn, muted, failed, reason} from "./dom.js";
import {call} from "./server.js";
import * as look from "./look.js";
import {homeDoc, homeFailed, refresh, drawRail} from "./rail.js";
import {bar} from "./ridge.js";

const TABS = [["appearance", "Appearance"], ["home", "Home"], ["context", "Context window"],
  ["access", "Account and access"], ["machines", "Machines"], ["about", "About"]];
const KEPT = new Set(["appearance", "home", "context"]);
const tabOf = route => TABS.find(([slug]) => slug === route.arg) ?? TABS[0];
const HEX = /^#(?:[0-9a-f]{3}){1,2}$/i;
/* `loaded` once this view's own ask for the settings was answered: a tab
   that changes settings never shows a value it didn't get. `pending` holds
   each change on its way, with its turn; `said` what each row says. */
const V = {asked: 0, loaded: false, error: null, tabbed: null, turn: 0, pending: {}, said: {}, hex: null};

/* --- asking and saving --- */

export async function load() {
  refresh();
  const turn = ++V.asked, answer = await call("/api/look", {});
  if (turn !== V.asked) return;
  V.error = answer.error ?? null;
  V.loaded = !answer.error;
  if (!answer.error) look.apply(answer);
  drawSoon();
}
const shown = key => key in V.pending ? V.pending[key].value : S.settings[key];
/* `look.change` sends the changes of a moment as one request and answers
   the last asker: that answer settles every change asked up to its turn. */
function save(key, value) {
  const turn = ++V.turn;
  V.pending[key] = {value, turn};
  V.said[key] = {text: "Saving", bad: false};
  draw();
  look.change({[key]: value}, error => settle(turn, error));
}
function settle(upTo, error) {
  for (const [key, {turn}] of Object.entries(V.pending)) {
    if (turn > upTo) continue;
    delete V.pending[key];
    V.said[key] = error ? {text: `Not saved: ${refusal(key, error)}.`, bad: true} : {text: "Saved", bad: false};
  }
  say(error ? `Not saved: ${reason(error)}.` : "Saved");
  draw();
}
/* The server names the setting in its rule ("idle_hours is a whole number
   from 0 to 24"); by its row the rule is enough. */
const refusal = (key, error) => error.startsWith(`${key} is `) ? `give ${error.slice(key.length + 4)}` : reason(error);

/* --- rows and controls --- */

function row(key, name, about, control, ...below) {
  const said = V.said[key];
  return h("div", {class: "set", id: `set-${key}`},
    h("div", {class: "what"}, h("b", {id: `${key}-name`}, name), h("small", {id: `${key}-about`, class: "muted"}, about), below),
    h("div", {class: "how"}, control, said ? h("span", {class: said.bad ? "said bad small" : "said small muted"}, said.text) : null));
}
const named = key => ({"aria-labelledby": `${key}-name`, "aria-describedby": `${key}-about`});
function choices(key, options) {
  return h("div", {class: "seg mono", role: "radiogroup", ...named(key)}, options.map(([value, word]) => h("label", {},
    h("input", {type: "radio", name: key, value, checked: shown(key) === value, "data-k": `${key} ${value}`, onchange: () => save(key, value)}),
    h("span", {}, word))));
}
/* The server judges the number; a refused one is put back with its rule. */
function number(key, min, max, unit) {
  const input = h("input", {type: "number", min, max, step: 1, inputmode: "numeric", "data-k": key, ...named(key),
    onchange: event => save(key, event.target.value === "" ? null : Number(event.target.value))});
  input.value = String(shown(key));
  return h("span", {class: "number"}, input, h("span", {class: "muted", "aria-hidden": "true"}, unit));
}
function toggle(key) {
  const box = h("input", {type: "checkbox", role: "switch", "data-k": key, ...named(key), onchange: event => save(key, event.target.checked)});
  box.checked = shown(key) === true;
  return box;
}
/* Colours go in through the style object: the page's policy refuses style attributes. */
function painted(el, colour) {
  el.style.background = colour;
  return el;
}

/* --- Appearance --- */

const stem = id => id.replace(/^vault\//, "");
function accent() {
  const now = (shown("accent") || S.look.default_accent).toLowerCase();
  const hex = h("input", {type: "text", class: "hex mono", "data-k": "accent hex", "aria-label": "Accent as a hex colour", "aria-describedby": "accent-about",
    spellcheck: "false", autocomplete: "off", maxlength: 7, "aria-invalid": V.hex?.bad ? "true" : null,
    oninput: event => { V.hex = {text: event.target.value, bad: false}; paintSamples(); },
    onchange: event => {
      const text = event.target.value.trim();
      if (!HEX.test(text)) {
        V.hex = {text, bad: true};
        V.said.accent = {text: "Not a colour: write it as #rrggbb, like #d42a20.", bad: true};
        return draw();
      }
      V.hex = null;
      save("accent", text.toLowerCase());
    }});
  hex.value = V.hex?.text ?? now;
  return [h("div", {class: "swatches", role: "radiogroup", ...named("accent")}, Object.entries(S.look.accents).map(([name, colour]) =>
    h("label", {}, h("input", {type: "radio", name: "accent", value: colour, "aria-label": name, checked: colour.toLowerCase() === now,
      "data-k": `accent ${name}`, onchange: () => { V.hex = null; save("accent", colour); }}), painted(h("i", {"aria-hidden": "true"}), colour)))), hex];
}
/* The server answers a kept theme it can't find as Ridge, without its
   name: the tab keeps the vault theme it last saw chosen, under its own
   login as look.js keeps colours, to name a file that has gone since. */
const chosenKey = () => `theme ${S.key}`;
function chosen(id) {
  try { sessionStorage.setItem(chosenKey(), id); } catch { /* Blocked storage: a gone file goes unnamed. */ }
}
function gone() {
  let id = null;
  try { id = sessionStorage.getItem(chosenKey()); } catch { /* Blocked storage. */ }
  const missing = id?.startsWith("vault/") && S.look.theme !== id
    && !S.look.themes.some(one => one.id === id) && !S.look.refused.some(one => one.id === id);
  return missing ? h("small", {class: "bad"}, `${stem(id)}.json is gone from the vault's themes folder, so Ridge is used.`) : null;
}
function theme() {
  if (S.look.theme.startsWith("vault/")) chosen(S.look.theme);
  const select = h("select", {"data-k": "theme", ...named("theme"), onchange: event => { chosen(event.target.value); save("theme", event.target.value); }},
    S.look.themes.map(one => h("option", {value: one.id, selected: one.id === shown("theme")}, one.name)),
    S.look.refused.map(one => h("option", {value: one.id, disabled: true}, `${stem(one.id)} (can't be used)`)));
  return select;
}
/* The preview: one card on the night ground and one on the day ground, in
   the saved palettes with what is chosen but not saved yet put over them. */
const SAMPLE = {conversation: 397_000, tools: 214_000, servers: 55_000, memory: 22_000, system: 17_000};
const SAMPLE_ROLES = {canvas: "canvas", surface: "surface", text: "text", textMuted: "text-muted", border: "border", input: "input",
  accent: "accent", accentFill: "accent-fill", accentFillForeground: "accent-fill-fg", contextConversation: "ctx-conversation",
  contextToolResults: "ctx-tools", contextServers: "ctx-servers", contextMemory: "ctx-memory", contextSystem: "ctx-system"};
function unsaved() {
  const typed = V.hex && HEX.test(V.hex.text.trim()) ? V.hex.text.trim() : null;
  const pickedTheme = "theme" in V.pending ? S.look.themes.find(one => one.id === V.pending.theme.value) : null;
  const picked = typed ?? ("accent" in V.pending ? V.pending.accent.value || (pickedTheme?.swatch[2] ?? S.look.default_accent) : null);
  return {accent: picked ?? (pickedTheme && !shown("accent") ? pickedTheme.swatch[2] : null), canvases: pickedTheme?.swatch};
}
function paintSamples() {
  const {accent, canvases} = unsaved();
  for (const card of document.querySelectorAll(".sample")) {
    const ground = card.dataset.ground, colours = S.look.palettes[ground];
    for (const [role, name] of Object.entries(SAMPLE_ROLES)) card.style.setProperty(`--${name}`, colours[role]);
    if (canvases) for (const name of ["canvas", "surface"]) card.style.setProperty(`--${name}`, canvases[ground === "light" ? 0 : 1]);
    if (accent) for (const name of ["accent", "accent-fill"]) card.style.setProperty(`--${name}`, accent);
  }
}
function sample(ground, word) {
  const set = shown("appearance");
  return h("div", {class: "sample", "data-ground": ground}, h("p", {class: "mono muted"}, set === ground ? `${word} · in use` : word),
    h("div", {class: "figures"}, h("span", {class: "numeral accent"}, "87%"), h("span", {class: "mono muted"}, "783k of 900k")),
    bar(SAMPLE, 90_000, {total: 900_000}),
    h("p", {class: "acts"}, h("span", {class: "button fill"}, "Open in T3 Code"), h("span", {class: "button"}, "Compact"),
      h("span", {class: "mono accent to-fix"}, "2 to fix")));
}
function preview() {
  const figure = h("figure", {class: "samples", "aria-label": "Preview: a thread near its limit, at night and by day, in the colours chosen"},
    h("figcaption", {class: "mono muted", "aria-hidden": "true"}, "Preview"),
    h("div", {class: "pair", "aria-hidden": "true"}, sample("dark", "Night"), sample("light", "Day")));
  queueMicrotask(paintSamples);
  return figure;
}
function appearance() {
  const own = shown("accent") ? btn("Use the theme's own accent", () => { V.hex = null; save("accent", ""); }, "accent own", "text small") : null;
  return [
    row("appearance", "Day or night", "Follow the system, or fix one.",
      choices("appearance", [["light", "Day"], ["dark", "Night"], ["system", "System"]])),
    row("accent", "Accent", "Used for what waits on you, where you are, and the one action on a view.", accent(), own),
    row("theme", "Theme", "Ridge is built in. Any JSON file in the vault's themes folder is listed here too. A theme changes colours only.", theme(), gone(),
      S.look.refused.map(one => h("small", {class: "bad"}, `${stem(one.id)}.json can't be used: ${one.reason}.`)),
      S.look.notes.length ? h("small", {class: "muted"}, `This theme: ${S.look.notes.join("; ")}.`) : null),
    row("motion", "Motion", "Chart and bar transitions. Reduced also follows the system setting.",
      choices("motion", [["system", "System"], ["on", "On"], ["reduced", "Reduced"]])),
    preview(),
  ];
}

/* --- Home and Context window --- */

function homeTab() {
  return [
    row("idle_hours", "Idle threads", "How long a thread stays on Home after its last turn. 0 shows only working and waiting threads.",
      number("idle_hours", 0, 24, "hours")),
    row("machines", "Threads on other machines", "Home lists this machine's threads only: how full another machine's threads are can't be read. The Machines tab lists every machine.",
      h("span", {class: "mono muted"}, "Not shown")),
    row("today_lines", "Lines in Today", "How many Log lines the Today column shows before Show all.", number("today_lines", 5, 50, "lines")),
    row("open_in_threads", "Open the page beside every new thread", "When a thread starts, its agent opens this page beside it.", toggle("open_in_threads")),
  ];
}
function contextTab() {
  return [
    row("near_limit", "Near its limit", "The share of the context window at which a thread is marked near its limit: on Home, in the tab's title and on its page.",
      number("near_limit", 50, 95, "%")),
    row("breakdown_open", "How What fills it opens", "On a thread's page, which groups of the breakdown start open.",
      choices("breakdown_open", [["largest", "Largest"], ["all", "All"], ["none", "None"]])),
  ];
}

/* --- the view --- */

/* A tab chosen from the bar keeps the focus on the bar, not on the title. */
export function enter(route) {
  if (V.tabbed && S.restore) S.restore.focus = `tab ${V.tabbed}`;
  V.tabbed = null;
  load(route);
}
const BODIES = {appearance, home: homeTab, context: contextTab, access: () => null, machines: () => null, about: () => null};
function body(tab) {
  if (KEPT.has(tab)) {
    if (V.error && !V.loaded) return failed("Settings couldn't be loaded.", `${reason(V.error)}.`, () => { V.error = null; draw(); load(); });
    if (!V.loaded || !S.look) return muted("Loading");
  }
  return BODIES[tab]();
}
export function view(el, route) {
  const [tab, name] = tabOf(route);
  el.append(h("nav", {class: "settings-tabs", "aria-label": "Settings"}, TABS.map(([slug, word]) => h("a", {href: address("settings", slug),
    "aria-current": slug === tab ? "page" : null, "data-k": `tab ${slug}`, onclick: () => { V.tabbed = slug; }}, word))),
  h("section", {class: `settings-tab tab-${tab}`, "aria-labelledby": "settings-tab"}, h("h2", {id: "settings-tab", class: "unseen"}, name),
    [body(tab)].flat(Infinity).filter(Boolean)));
}
export const ready = route => KEPT.has(tabOf(route)[0]) ? V.loaded || !!V.error : !!(homeDoc() || homeFailed());
export const title = () => "Settings";
export function band() {
  return {back: [["Home", address("home")]], name: "Settings"};
}
addEventListener("home-changed", () => { if (S.route.name === "settings") drawSoon(); });

/* --- the look changed in another tab --- */

/* The server pushes nothing, so every tab of the account, in any view,
   reads the look again while it is shown. An answer is dropped when the
   look changed here while it was on its way, or a change here waits. */
const LOOK_MS = 5_000;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
async function lookAgain() {
  if (document.hidden || !S.key || S.out || !S.entry || !S.look || Object.keys(V.pending).length) return;
  const before = S.settings, answer = await call("/api/look", {});
  if (answer.error || S.settings !== before || Object.keys(V.pending).length) return;
  if (same(answer.look, S.look) && same(answer.settings, S.settings)) return;
  look.apply(answer);
  drawRail();
  drawSoon();
}
setInterval(lookAgain, LOOK_MS);
