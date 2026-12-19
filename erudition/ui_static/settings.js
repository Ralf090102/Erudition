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
import {homeDoc, homeFailed, refresh} from "./rail.js";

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
    V.said[key] = error ? {text: `Not saved: ${reason(error)}.`, bad: true} : {text: "Saved", bad: false};
  }
  say(error ? `Not saved: ${reason(error)}.` : "Saved");
  draw();
}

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
    oninput: event => { V.hex = {text: event.target.value, bad: false}; },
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
function theme() {
  const select = h("select", {"data-k": "theme", ...named("theme"), onchange: event => save("theme", event.target.value)},
    S.look.themes.map(one => h("option", {value: one.id, selected: one.id === shown("theme")}, one.name)),
    S.look.refused.map(one => h("option", {value: one.id, disabled: true}, `${stem(one.id)} (can't be used)`)));
  return select;
}
function appearance() {
  const own = shown("accent") ? btn("Use the theme's own accent", () => { V.hex = null; save("accent", ""); }, "accent own", "text small") : null;
  return [
    row("appearance", "Day or night", "Follow the system, or fix one.",
      choices("appearance", [["light", "Day"], ["dark", "Night"], ["system", "System"]])),
    row("accent", "Accent", "Used for what waits on you, where you are, and the one action on a view.", accent(), own),
    row("theme", "Theme", "Ridge is built in. Any JSON file in the vault's themes folder is listed here too. A theme changes colours only.", theme(),
      S.look.refused.map(one => h("small", {class: "bad"}, `${stem(one.id)}.json can't be used: ${one.reason}.`)),
      S.look.notes.length ? h("small", {class: "muted"}, `This theme: ${S.look.notes.join("; ")}.`) : null),
    row("motion", "Motion", "Chart and bar transitions. Reduced also follows the system setting.",
      choices("motion", [["system", "System"], ["on", "On"], ["reduced", "Reduced"]])),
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
