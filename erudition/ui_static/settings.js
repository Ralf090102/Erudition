/* Settings (D12, T11): the look and how the page behaves, kept for this
   account on this machine. Six tabs across the full width, the tab in the
   address (`#/settings/<tab>`), so a tab can be linked and Back works.
   Appearance, Home and Context window change settings; Account and access
   shows a work account its own access and lets the owner change every
   other's (access.js); Machines shows what the server gives and, under it, who
   may open this page from another machine (machines.js); About only shows,
   but for the look for new versions.

   A row is a name, one line about it and its control on the right. A
   control saves on change and says "Saved" by its row; a refused save puts
   the control back and says why. */

import {S, address, draw, drawSoon, here, say} from "./state.js";
import {h, btn, muted, failed, failure, reason} from "./dom.js";
import {plural, moment} from "./format.js";
import {read, bye, dropKey, keep, startOver} from "./server.js";
import {loading, STALE} from "./live.js";
import * as look from "./look.js";
import * as captures from "./capture.js";
import * as access from "./access.js";
import * as machines from "./machines.js";
import * as drafts from "./drafts.js";
import {homeDoc, homeFailed, refresh, drawRail, opensHere} from "./rail.js";
import {bar} from "./ridge.js";

const TABS = [["appearance", "Appearance"], ["home", "Home"], ["context", "Context window"],
  ["access", "Account and access"], ["machines", "Machines"], ["about", "About"]];
const KEPT = new Set(["appearance", "home", "context"]);
const tabOf = route => TABS.find(([slug]) => slug === route.arg) ?? TABS[0];
const isOnAccess = () => S.route.name === "settings" && tabOf(S.route)[0] === "access";
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const HEX = /^#(?:[0-9a-f]{3}){1,2}$/i;
/* `doc` is the look and the settings as the server said them last, `at` the
   settings it left here: a tab that changes settings never shows a value it
   didn't get. `pending` holds each
   change on its way, with its turn; `said` what each row says. */
const V = {doc: null, at: null, error: null, tabbed: null, turn: 0, pending: {}, said: {}, hex: null};

/* --- asking and saving --- */

export function load() {
  refresh();
  if (isOnAccess()) access.load();
  machines.load();
  return bring();
}
/* Every view follows it, and Home's document, which says when the access or the
   machine pages are others (access.js, machines.js): a change in another tab
   shows here too. */
export const followed = {name: "look", held: () => V.doc && V.at !== S.settings ? STALE : V.doc, load: bring, lost() {}};
/* An answer is dropped when the look changed here while it was on its way, or
   a change here waits. */
async function bring(limit = undefined) {
  const before = S.settings, answer = await loading("look", read("/api/look", {}, limit));
  if (!answer || Object.keys(V.pending).length || S.settings !== before || V.doc && answer.error && !answer.status) return;
  const isFirst = !V.doc, isNews = V.error !== (answer.error ?? null) || !answer.error && !(same(answer.look, S.look) && same(answer.settings, S.settings));
  V.error = answer.error ?? null;
  if (isNews) look.apply(answer);
  if (!answer.error) [V.doc, V.at] = [answer, S.settings];
  if (isNews) drawRail();
  if (isNews || isFirst && S.route.name === "settings") drawSoon();
}
const shown = key => key in V.pending ? V.pending[key].value : S.settings[key];
/* `look.change` sends the changes of a moment as one request: its answer
   settles every change asked up to its turn. What a row has said since then,
   as that a colour typed next is none, stays. */
function save(key, value) {
  const turn = ++V.turn;
  V.said[key] = {text: "Saving", bad: false};
  V.pending[key] = {value, turn, said: V.said[key]};
  draw();
  look.change({[key]: value}, answer => settle(turn, answer));
}
function settle(upTo, answer) {
  const {error} = answer;
  let isLast = true;
  for (const [key, {turn, said}] of Object.entries(V.pending)) {
    if (turn > upTo) continue;
    delete V.pending[key];
    const since = V.said[key] === said ? null : V.said[key];
    isLast &&= !since;
    if (error) V.said[key] = {text: [failure("Not saved", answer, refusal(key, error)), since?.text].filter(Boolean).join(" "), bad: true};
    else if (!since) V.said[key] = {text: "Saved", bad: false};
  }
  if (error || isLast) say(error ? failure("Not saved", answer, reason(error)) : "Saved");
  draw();
}
/* The server names the setting in its rule ("idle_hours is a whole number
   from 0 to 24"); by its row the rule is enough. */
const refusal = (key, error) => error.startsWith(`${key} is `) ? `give ${error.slice(key.length + 4)}` : reason(error);

/* --- rows and controls --- */

function row(key, name, about, control = null, ...below) {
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
/* The server names a kept vault theme whose file has gone, in every tab. */
function gone() {
  const id = S.look.missing;
  return id ? h("small", {class: "bad"}, `${stem(id)}.json is gone from the vault's themes folder, so Ridge is used.`) : null;
}
function theme() {
  const select = h("select", {"data-k": "theme", ...named("theme"), onchange: event => save("theme", event.target.value)},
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
    row("machines", "Threads on other machines", here("Home lists this machine's threads only: how full another machine's threads are can't be read. The Machines tab lists every machine."),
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

/* --- Account and access, Machines, About: what `/api/home` gives --- */

const capital = text => text.charAt(0).toUpperCase() + text.slice(1);
const viewer = doc => doc.viewer ?? doc.rail?.account?.name ?? "personal";
const zones = (account, right) => account.zones.filter(zone => zone.allow.includes(right)).map(zone => zone.zone);
function accessTab(doc) {
  const name = viewer(doc), personal = name === "personal", panel = doc.access;
  const own = panel?.state === "ok" ? panel.in_force.find(account => account.account === name) : null;
  const list = right => personal || own?.everything ? "Everything in the vault"
    : own ? zones(own, right).join(", ") || "Nothing" : "Couldn't be read";
  return [
    row("account", "Account", capital(name)),
    row("reads", "Reads", list("read")),
    row("writes", "Writes", list("write")),
    personal ? access.accessPart() : h("p", {class: "small muted"}, "Access is set in the vault's machine manifest and approved from the personal account. It can't be changed from this page."),
  ];
}
const STATES = {ok: "Fine", failed: "Failed checks", silent: "Silent", never: "Never reported", unreadable: "Report can't be read"};
function machinesTab(doc) {
  const list = doc.rail?.state === "ok" ? doc.rail.machines : null;
  if (!list) return h("p", {class: "bad"}, "The machines couldn't be read.");
  if (!list.length) return muted("No machine has reported yet.");
  /* A row's key becomes element ids: by place in the list, never by the
     name a machine chose, which may hold anything and repeat. */
  return [list.map((machine, at) => {
    const seen = machine.last_seen ? `last reported ${moment(machine.last_seen)}` : "no report yet";
    const state = [STATES[machine.state] ?? capital(machine.state), Number.isInteger(machine.threads) ? plural(machine.threads, "thread") : null];
    return row(`machine-${at + 1}`, machine.name, machine.this_machine ? `${S.elsewhere ? "This page's machine" : "This machine"} · ${seen}` : capital(seen),
      h("span", {class: "state"}, h("span", {class: machine.state === "ok" ? "dot ok" : "dot quiet", "aria-hidden": "true"}),
        h("span", {class: "small"}, state.filter(Boolean).join(" · "))));
  }), machines.machinesPart(row, viewer(doc) === "personal")];
}
const FONTS = [["Anton", "anton"], ["Montserrat", "montserrat"], ["DM Mono", "dm-mono"]];
const LOOKS = "Asks PyPI, where Erudition is published, for the newest version once a day while this page is open. It sends nothing about you or your notes.";
function aboutTab(doc) {
  const about = doc.about ?? {version: doc.erudition, vault_pin: null}, toFix = doc.rail?.counts?.health_to_fix;
  return [
    row("version", "Version", `Erudition ${about.version}.${about.vault_pin ? ` This vault pins ${about.vault_pin}.` : ""}`),
    row("new_versions", "Look for new versions", here(`${LOOKS} Off for one account is off for all on this machine.`),
      V.doc && S.look ? choices("new_versions", [["daily", "Daily"], ["off", "Off"]]) : null, V.error ? h("small", {class: "bad"}, `Settings couldn't be loaded: ${reason(V.error)}.`) : null),
    row("health", "Health", Number.isInteger(toFix) ? h("a", {href: address("health"), "data-k": "about health"}, toFix ? `${toFix} to fix` : "Nothing to fix")
      : h("a", {href: address("health"), "data-k": "about health"}, "See Health")),
    row("fonts", "Fonts", "Anton, Montserrat and DM Mono are bundled with Erudition under the SIL Open Font License 1.1.", null,
      h("small", {class: "licences"}, FONTS.map(([name, file]) => h("a", {href: `/fonts/${file}-OFL.txt`, "data-k": `licence ${file}`}, `${name} licence`)))),
    row("sign_out", "Sign out", `${whatEnds(doc)} To open the page again, ${toReopen("erudition ui")}`,
      btn("Sign out of this page", signOut, "sign out")),
  ];
}
/* A tab has a login of its own on each machine whose page it opened, and
   signing out ends the one of the page it stands on. */
const STAYS = "stays: sign out there too, or close the tab.", eitherOf = new Intl.ListFormat("en-GB", {type: "disjunction"});
function whatEnds(doc) {
  if (S.elsewhere) return `Ends this tab's login on ${S.elsewhere.host}. Its login on ${S.elsewhere.visitor} ${STAYS}`;
  const others = opensHere();
  if (!others.length) return "Ends this tab's login.";
  return `Ends this tab's login on ${doc.rail.machines.find(machine => machine.this_machine).name}. If this tab also opened the page of ${eitherOf.format(others)}, its login there ${STAYS}`;
}
/* Waits for the drafts that are held and the lines on their way to the
   inbox, and stays when one didn't arrive. What it says of a draft follows
   the answer that comes after all. Then it says goodbye and ends the
   key on the server, and forgets it: with no key the page asks nothing, and
   its next load shows the signed-out words once (server.js reads `parting`). */
const toReopen = command => S.elsewhere ? `go back to ${S.elsewhere.visitor} and open ${S.elsewhere.host} again.` : `run ${command}, or ask the agent in the thread.`;
const SIGNED_OUT = () => `You signed out of this page. To open it again, ${toReopen("`erudition ui`")}`;
const LEFT = "You left this page, but Erudition didn't answer: its login ends by itself within 7 days.";
let signingOut = false;
async function signOut() {
  if (signingOut) return;
  signingOut = true;
  try {
    await sendAndLeave();
  } finally {
    signingOut = S.key === null;
  }
}
async function sendAndLeave() {
  const anyway = !!V.said.sign_out;
  delete V.said.sign_out;
  draw();
  const {kept, late} = await drafts.allArrived();
  if (kept) {
    const told = staying(kept);
    late?.then(text => {
      if (V.said.sign_out !== told) return;
      if (text) staying(text);
      else delete V.said.sign_out;
      drawSoon();
    });
    return draw();
  }
  if (!await captures.allArrived()) return drafts.reopen();
  const ended = !!(await bye(true))?.ok;
  if (S.out) return;
  if (!ended && !anyway) {
    staying("Erudition didn't answer, so this login hasn't ended.");
    captures.reopen();
    drafts.reopen();
    return draw();
  }
  dropKey();
  keep("parting", ended ? SIGNED_OUT() : LEFT);
  S.key = null;
  startOver();
}

function staying(why) {
  const told = V.said.sign_out = {text: `${why} Sign out again to leave anyway.`, bad: true};
  say(told.text);
  return told;
}

/* --- the view --- */

/* A tab chosen from the bar keeps the focus on the bar, not on the title. */
export function enter(route) {
  if (V.tabbed && S.restore) S.restore.focus = `tab ${V.tabbed}`;
  V.tabbed = null;
  access.arrive();
  machines.arrive();
  load(route);
}
const BODIES = {appearance, home: homeTab, context: contextTab, access: accessTab, machines: machinesTab, about: aboutTab};
function body(tab) {
  if (KEPT.has(tab)) return [h("p", {class: "kept muted"}, here("Kept for this account, on this machine.")), keptBody(tab)];
  const doc = homeDoc();
  if (!doc) return homeFailed() ? failed("This tab couldn't be loaded.", `${reason(homeFailed())}.`, load) : muted("Loading");
  return BODIES[tab](doc);
}
function keptBody(tab) {
  if (V.error && !V.doc) return failed("Settings couldn't be loaded.", `${reason(V.error)}.`, () => { V.error = null; draw(); load(); });
  if (!V.doc || !S.look) return muted("Loading");
  return BODIES[tab]();
}
export function view(el, route) {
  const [tab, name] = tabOf(route);
  el.append(h("nav", {class: "settings-tabs", "aria-label": "Settings"}, TABS.map(([slug, word]) => h("a", {href: address("settings", slug),
    "aria-current": slug === tab ? "page" : null, "data-k": `tab ${slug}`, onclick: () => { V.tabbed = slug; }}, word))),
  h("section", {class: `settings-tab tab-${tab}`, "aria-labelledby": "settings-tab"}, h("h2", {id: "settings-tab", class: "unseen"}, name),
    [body(tab)].flat(Infinity).filter(Boolean)));
}
export const ready = route => KEPT.has(tabOf(route)[0]) ? !!(V.doc || V.error)
  : !!(homeDoc() || homeFailed()) && (tabOf(route)[0] !== "access" || access.isReady()) && (tabOf(route)[0] !== "machines" || machines.isReady());
export const title = () => "Settings";
export function band() {
  const doc = homeDoc(), counts = doc ? [doc.rail?.account?.vault ? {label: "Vault", value: doc.rail.account.vault} : null,
    {label: "Account", value: capital(viewer(doc))}, {label: "Version", value: doc.about?.version ?? doc.erudition}] : [];
  return {back: [["Home", address("home")]], name: "Settings", counts: counts.filter(Boolean)};
}
addEventListener("home-changed", () => {
  if (isOnAccess()) access.news();
  if (S.route.name === "settings") drawSoon();
});
