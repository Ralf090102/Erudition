/* The frame every view sits in: the rail (places, projects, machines, the
   account and day or night), the header band (the way back, the view's
   name, its counts), the tab's title, the strip above it all when another
   machine's page is shown, and, under 900 px, the rail as a sheet
   the band's menu opens. It reads `/api/home`'s `rail` key; while that is
   absent or the route fails it still names its places. */

import {S, $, address, drawSoon, say, wouldLose} from "./state.js";
import {h, bad, failure, reason} from "./dom.js";
import {plural} from "./format.js";
import {call, read} from "./server.js";
import {loading, redraw} from "./live.js";
import {needs, held} from "./drafts.js";
import * as look from "./look.js";

const PLACES = [["home", "Home"], ["memories", "Memories"], ["log", "Log"], ["health", "Health"], ["settings", "Settings"]];
const R = {doc: null, failed: null, railKey: "", bandKey: "", stripKey: "null", part: "", open: false, shown: false};
const narrow = matchMedia("(max-width: 899.98px)");

/* --- what it reads --- */

/* The newest `/api/home` answer, from the rail's own asking or from Home's. */
export const homeDoc = () => R.doc;
export const homeFailed = () => R.failed;
/* For a view that goes on showing what an older answer said. */
export const notUpToDate = () => R.doc && R.failed ? bad(`Not up to date: ${R.failed}.`) : null;
export function heard(doc) {
  R.doc = doc;
  R.failed = null;
  news();
}
/* The server records each `/api/home` call as a visit that showed the Log
   lines; a view that shows them asks with `visit`, the rail's own looks say
   they are polls. */
export async function refresh(visit = false, limit = undefined) {
  if (!S.key || S.out || !S.entry) return;
  const said = await loading("home", read(visit ? "/api/home" : "/api/home?poll=1", undefined, limit));
  if (S.out || !said) return;
  if (said.error) R.failed = said.error;
  else [R.doc, R.failed] = [said, null];
  news();
}
/* app.js draws the rail with it, once nothing would move under a person. */
function news() {
  document.title = tabTitle(R.part);
  isPairedByNow();
  dispatchEvent(new Event("home-changed"));
}
export const followed = {name: "home", held: homeDoc, load: limit => refresh(false, limit), lost() {}};

const rail = () => R.doc?.rail ?? null;
const counts = () => rail()?.counts ?? {};
const isCount = n => Number.isInteger(n) && n >= 0;

/* D18: "(N) Erudition" for N things waiting, "Near limit · " before it while a
   thread is near its limit, then the view's own part. Before `rail` exists
   the waiting count is 0.17's list. Another machine's page is named first. */
export function tabTitle(part) {
  R.part = part ?? "";
  const {waiting, near} = counts();
  const count = isCount(waiting) ? Math.max(0, waiting - held()) : R.doc?.needs_you ? needs(R.doc).length : 0;
  return `${S.elsewhere ? `${S.elsewhere.host} \u00b7 ` : ""}${near > 0 ? "Near limit · " : ""}${count ? `(${count}) ` : ""}Erudition${R.part ? ` · ${R.part}` : ""}`;
}

/* --- the rail --- */

const VERSION = /^\d+(\.\d+)+\S*$/;
const currentPlace = () => S.route.name === "project" ? `project ${S.route.arg}` : S.route.name;

/* Drawn again only when what it shows changed; the focus stays on the same
   control. That this machine's own server was gone said nothing of another
   machine, and goes once it is there. */
export function drawRail() {
  if (O.told?.isGone && !S.gone) O.told = null;
  const data = rail(), appearance = shownAppearance();
  const key = JSON.stringify([data, R.doc?.erudition, currentPlace(), appearance, S.thread, S.elsewhere, O.to, O.told, S.unkept]);
  if (key === R.railKey) return;
  R.railKey = key;
  if (typeof data?.capture === "boolean") $("capture").hidden = !data.capture;
  const version = R.doc?.erudition ?? "";
  $("version").textContent = VERSION.test(version) ? version : "";
  keepFocus($("rail-body"), () => [places(data?.counts ?? {}), data?.projects?.length ? projects(data.projects) : null,
    data?.machines?.length ? machines(data.machines) : null, account(data?.account, appearance)]);
}
function keepFocus(el, build) {
  const had = el.contains(document.activeElement) ? document.activeElement.dataset.k : null;
  redraw(el, build());
  if (had && !el.contains(document.activeElement)) el.querySelector(`[data-k="${CSS.escape(had)}"]`)?.focus({preventScroll: true});
}
const current = place => place === currentPlace() ? "page" : null;
/* A place chosen in the sheet closes it; the new view's drawing takes the
   focus to its title, and the place already shown takes it there now. */
function closeOnNarrow(event) {
  if (!R.open) return;
  sheet(false, null);
  if (event?.currentTarget?.getAttribute?.("href") === location.hash) toView();
}

/* Each place's count, and whether it waits on you: Health's problems do,
   and say so with a red dot after the words (DIRECTION.md: counts and
   "new" are never red). */
function places(given) {
  const said = {
    memories: given.new > 0 ? [`${given.new} new`, false] : isCount(given.memories) ? [String(given.memories), false] : null,
    log: given.log_today > 0 ? [`${given.log_today} today`, false] : null,
    health: given.health_to_fix > 0 ? [`${given.health_to_fix} to fix`, true] : null,
  };
  return h("ul", {class: "places"}, PLACES.map(([name, label]) => h("li", {},
    h("a", {href: address(name), "aria-current": current(name), "data-k": `rail ${name}`, onclick: closeOnNarrow},
      h("span", {class: "name"}, label), said[name] ? h("span", {class: "count mono"}, said[name][0],
        said[name][1] ? h("span", {class: "dot accent", "aria-hidden": "true"}) : null) : null))));
}
function label(name, right) {
  return h("div", {class: "rail-label mono muted"}, h("h2", {}, name), h("span", {"aria-hidden": "true"}, right));
}
function projects(list) {
  return h("section", {class: "projects"}, label("Projects", "Done"), h("ul", {}, list.map(project => {
    const total = isCount(project.total) ? project.total : 0, done = isCount(project.done) ? Math.min(project.done, total) : 0;
    const filled = h("b", {});
    filled.style.width = `${total ? Math.round(done / total * 100) : 0}%`;
    return h("li", {}, h("a", {href: address("project", project.path), "aria-current": current(`project ${project.path}`), "data-k": `rail project ${project.path}`, onclick: closeOnNarrow},
      h("i", {class: "tile", "aria-hidden": "true"}, String(project.letter ?? project.name ?? "?").slice(0, 1).toUpperCase()),
      h("span", {class: "what"}, h("span", {class: "name"}, project.name), project.threads ? h("small", {class: "mono muted"}, project.threads) : null),
      total ? h("span", {class: "done"}, h("span", {class: "mono muted"}, `${done}/${total}`), h("span", {class: "mini", "aria-hidden": "true"}, filled)) : null));
  })));
}

/* --- the machines: each that this one is paired with leads to its page --- */

/* `to` is the machine whose page was asked for by the click with the number
   `turn`: only the last click's answer is followed. `going` once the tab is on
   its way there. `told` is the machine that didn't open, and why. */
const O = {to: null, turn: 0, going: false, told: null}, GOING_MS = 10_000, STAYED_MS = 1_000;
const canOpen = machine => machine.has_page && machine.paired;
/* A thread's tab is its agent's too, so no machine leads anywhere there, and
   on another machine's page the list is that machine's (v22 D20). */
const leadsTo = machine => canOpen(machine) && !S.elsewhere && !S.thread;
/* The machines whose page can be opened from this tab, by name. */
export const opensHere = () => (rail()?.machines ?? []).filter(leadsTo).map(({name}) => name);
function machines(list) {
  const others = list.filter(machine => !machine.this_machine), isOpen = others.some(canOpen);
  const note = S.elsewhere ? others.length ? `Other machines open from ${S.elsewhere.visitor}` : null
    : S.thread && isOpen ? ["Open Erudition with ", h("code", {}, "erudition ui"), " to go to another machine's page."] : null;
  return h("section", {class: "machines"}, label("Machines", "Threads"), h("ul", {}, list.map(machine => {
    const ok = machine.state === "ok", state = ok ? null : `, ${machine.state}`;
    const isShown = machine.this_machine && (S.elsewhere || isOpen), why = O.told?.machine === machine.name ? whyNot(O.told) : null;
    return h("li", {"aria-current": isShown ? "true" : null}, h("span", {class: ok ? "dot ok" : "dot quiet", "aria-hidden": "true"}),
      h("span", {class: "name"}, leadsTo(machine) ? leadTo(machine.name) : machine.name, state),
      isCount(machine.threads) ? h("span", {class: "mono muted"}, String(machine.threads)) : null, why ? h("p", {class: "bad small"}, why) : null);
  })), note ? h("p", {class: "small muted"}, note) : null);
}
/* A link without an address: the one there is opens the page once. */
function leadTo(name) {
  const isOpening = O.to === name;
  return h("button", {type: "button", role: "link", "data-k": `rail machine ${name}`, "aria-label": isOpening ? null : `Open ${name}'s page`, onclick: () => openMachine(name)},
    isOpening ? `Opening ${name}\u2026` : name);
}
/* Why another machine's page didn't open, and what to do about it. */
const WHY = {
  here: () => "Tailscale isn't running on this machine.",
  off: name => `${name}'s page isn't open to other machines. Turn it on in Settings there.`,
  stopped: name => `Erudition isn't running on ${name}. Start a thread there, or run \`erudition ui\`.`,
  away: name => `${name} can't be reached. It may be asleep or off.`,
  account: name => `This account has no access on ${name}.`,
  other: (name, detail) => `${name}'s page couldn't be opened.${detail ? ` ${detail}` : ""}`,
};
export const whyNotOpen = (reason, name, detail) => (WHY[reason] ?? WHY.other)(name, detail);
const whyNot = ({machine, reason: cause, detail, error}) => error ? `${reason(error)}.`
  : cause === "unpaired" ? [`This machine isn't paired with ${machine} any more. `, h("a", {href: address("settings", "machines"), "data-k": "rail pair again", onclick: closeOnNarrow}, "Pair it again in Settings")]
  : whyNotOpen(cause, machine, detail);
async function openMachine(name) {
  if (O.to === name && !O.going) return;
  const turn = ++O.turn;
  Object.assign(O, {to: name, going: false, told: null});
  say(`Opening ${name}\u2026`);
  drawRail();
  const said = await call("/api/machines/open", {machine: name});
  if (turn !== O.turn || S.out) return;
  if (said.link && new URL(said.link).protocol === "https:") return goThere(said.link);
  Object.assign(O, {to: null, told: {machine: name, reason: said.reason, detail: said.detail, error: said.error, isGone: S.gone}});
  say([whyNot(O.told)].flat().map(part => part.textContent ?? part).join(""));
  if (said.reason === "unpaired") refresh();
  drawRail();
}
/* "Not paired any more" ends once this machine is paired with that one again:
   by a code typed in this tab, which says so, or in another one. That is seen
   by the list, which has it unpaired first. When the visitor couldn't write
   its file, the list has it paired all along, and that says nothing. */
export function pairedAgain(name) {
  if (O.told?.reason === "unpaired" && O.told.machine === name) O.told = null;
}
function isPairedByNow() {
  const machine = O.told && (rail()?.machines ?? []).find(({name}) => name === O.told.machine);
  if (!machine) return;
  if (!machine.paired) O.told.wasUnpaired = true;
  else if (O.told.wasUnpaired) pairedAgain(machine.name);
}
/* The link opens the page once, so it is followed and kept nowhere. */
function goThere(link) {
  O.going = true;
  setTimeout(stay, GOING_MS, O.turn);
  location.assign(link);
}
/* Whether the tab is leaving for another machine's page. */
export const isGoing = () => O.going;
export function stay(turn = O.turn) {
  if (turn !== O.turn || !O.to) return;
  Object.assign(O, {to: null, going: false});
  drawRail();
}
/* The browser asks before something is lost, and tells no page that its
   person stayed. */
addEventListener("beforeunload", () => { if (O.going && wouldLose()) setTimeout(stay, STAYED_MS, O.turn); });

/* --- the strip above another machine's page: whose it is, and the way back --- */

export function drawStrip() {
  const from = S.elsewhere, key = JSON.stringify(from);
  if (key === R.stripKey) return;
  R.stripKey = key;
  $("away").hidden = !from;
  $("away").replaceChildren(...(from ? [h("p", {class: "whose"}, from.host), h("a", {href: from.page, "data-k": "back to visitor"}, `Back to ${from.visitor}`)] : []));
}
/* What sticks to the top of the page sticks below it. */
new ResizeObserver(() => document.documentElement.style.setProperty("--strip", `${$("away").offsetHeight}px`)).observe($("away"));

/* Day or night: what the page shows now, also when it follows the system. */
function shownAppearance() {
  const set = S.settings?.appearance;
  return set === "light" || set === "dark" ? set : matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => drawRail());
addEventListener("serverback", () => drawRail());
function account(given, appearance) {
  const kind = given?.name ? (/account$/i.test(given.name) ? given.name : `${given.name} account`) : null;
  const reads = isCount(given?.reads) ? `reads ${plural(given.reads, "folder")}` : null;
  const choose = value => () => look.change({appearance: value}, answer => {
    if (answer.error) say(S.unkept = failure("Not saved", answer, reason(answer.error)));
    drawRail();
    drawSoon();
  });
  return h("section", {class: "account"}, given?.vault ? h("p", {class: "vault"}, given.vault) : null,
    kind || reads ? h("p", {class: "small muted"}, [kind, reads].filter(Boolean).join(" · ")) : null,
    S.unkept ? h("p", {class: "bad small"}, S.unkept) : null,
    h("div", {class: "switch mono", role: "group", "aria-label": "Day or night"},
      [["light", "Day"], ["dark", "Night"]].map(([value, word]) => h("button", {type: "button", "aria-pressed": String(appearance === value),
        "data-k": `rail ${value}`, onclick: choose(value)}, word))));
}

/* --- the header band --- */

/* What a view gives as `band()`: `back`, the links of the way back (from
   the folder path, R2), `place`, where one is, `name`, the view's name when
   the view draws no title of its own, and up to four `counts`. A count's
   `said` is its full name: the tile shows the short label, and assistive
   tech and the hover read the full one. */
const BACK = {
  home: () => S.thread ? {back: [["Back to the thread", address("thread")]]} : {place: "Home"},
  thread: () => ({back: [["Home", address("home")]], place: "Thread"}),
  note: () => ({back: [["Home", address("home")]], place: "Note"}),
  search: () => ({back: [["Home", address("home")]], place: "Search"}),
  memories: () => ({back: [["Home", address("home")]], place: "Memories"}),
};
const HOME_BACK = () => ({back: [["Home", address("home")]]});

export function drawBand(view) {
  const given = {...(BACK[S.route.name] ?? HOME_BACK)(), ...(view.band?.() ?? {})};
  const key = JSON.stringify([given, R.open]);
  if (key === R.bandKey) return;
  R.bandKey = key;
  const menu = h("button", {type: "button", class: "menu", "data-k": "rail menu", "aria-controls": "rail", "aria-expanded": String(R.open),
    onclick: () => sheet(!R.open)}, h("span", {class: "burger", "aria-hidden": "true"}, h("i", {}), h("i", {}), h("i", {})), "Menu");
  const way = given.back?.length || given.place ? h("p", {class: "crumbs mono muted"}, given.back?.length ? "\u2190 " : null,
    (given.back ?? []).flatMap(([word, to], at) => [at ? " / " : null, h("a", {href: to, "data-k": `band ${word}`}, word)]),
    given.place ? [given.back?.length ? " / " : null, h("span", {}, given.place)] : null) : null;
  const shown = (given.counts ?? []).slice(0, 4);
  keepFocus($("bar"), () => [h("div", {class: "where"}, menu, h("div", {}, way, given.name ? h("h1", {tabindex: -1, "data-k": "title"}, given.name) : null)),
    shown.length ? h("dl", {class: "counts"}, shown.map(count => h("div", {title: count.said ?? null},
      h("dt", {class: "mono muted"}, count.said ? [h("span", {"aria-hidden": "true"}, count.label), h("span", {class: "unseen"}, count.said)] : count.label),
      h("dd", {class: count.accent ? "numeral accent" : "numeral"}, String(count.value))))) : null]);
}

/* --- showing the frame, and the sheet under 900 px --- */

export function arrived() {
  if (!R.shown) {
    R.shown = true;
    $("rail").hidden = $("bar").hidden = $("skip").hidden = false;
    refresh();
  }
  drawRail();
}
/* Open, the sheet is modal: the page behind it is inert and Tab goes round
   inside it. Closed by Escape or the scrim, the focus goes back to the menu
   button; `back` null leaves it to whoever closed it. */
export function sheet(open, back = "menu") {
  const was = R.open;
  R.open = open && narrow.matches;
  $("rail").classList.toggle("open", R.open);
  $("scrim").hidden = !R.open;
  $("main").inert = $("skip").inert = R.open;
  R.bandKey = "";
  const button = $("bar").querySelector(".menu");
  button?.setAttribute("aria-expanded", String(R.open));
  if (R.open) $("q").focus();
  else if (was && back === "menu") button?.focus();
}
const TABBABLE = "a[href], button:not([disabled]), input:not([disabled]), select, textarea, summary, [tabindex]:not([tabindex='-1'])";
export function goRound(panel, event) {
  const stops = [...panel.querySelectorAll(TABBABLE)].filter(el => el.offsetParent);
  if (!stops.length) return;
  const at = stops.indexOf(document.activeElement), last = stops.length - 1;
  const to = at < 0 ? (event.shiftKey ? last : 0) : event.shiftKey ? (at === 0 ? last : null) : at === last ? 0 : null;
  if (to === null) return;
  event.preventDefault();
  stops[to].focus();
}
/* Wide, the rail is always shown; narrow, a sheet opened before the change
   arrived stays open. */
narrow.addEventListener("change", () => { if (!narrow.matches && R.open) sheet(false, null); });
$("scrim").addEventListener("click", () => sheet(false));
$("find").addEventListener("submit", closeOnNarrow);
$("to-home").addEventListener("click", closeOnNarrow);
addEventListener("keydown", event => {
  if (event.key === "Escape" && R.open) sheet(false);
  if (event.key === "Tab" && R.open) goRound($("rail"), event);
  /* search.js puts the focus in the field; the field has to be shown first. */
  if (event.key === "/" && narrow.matches && !R.open && R.shown && !S.out && $("peek").hidden && !event.ctrlKey && !event.metaKey && !event.altKey
    && !event.target.closest?.("input:not([type=checkbox]), textarea, select")) sheet(true);
}, true);
/* The skip link, and a place chosen that is already shown: the view's
   title, else the view. */
function toView() {
  const target = $("app").querySelector("[data-k=title]") ?? $("bar").querySelector("[data-k=title]");
  if (target) return target.focus();
  $("app").tabIndex = -1;
  $("app").focus();
}
$("skip").addEventListener("click", event => {
  event.preventDefault();
  toView();
});
