/* Settings' tab "Machines", under the list of the machines (v22/06): the
   switch that opens this machine's page to its owner's other machines, the
   code that pairs one of them, the paired ones, and the field for a code that
   another machine shows.

   `/api/changes` knows of none of these, since it is asked from another
   machine too. So the tab asks `/api/machines/state` itself: when it is loaded,
   after what a person did, when Home's document has another mark for them, which
   says to the owner that they changed and nothing else, and every other second
   while a code can still be used or the switch is turning. That is the one
   timer beside live.js. */

import {S, draw, drawSoon, edits, isChanged, passFocus, say} from "./state.js";
import {h, btn, bad, failed, field, muted, reason} from "./dom.js";
import {shortDay, unique} from "./format.js";
import {call, keep, kept, read} from "./server.js";
import {homeDoc, pairedAgain, refresh, whyNotOpen} from "./rail.js";
import {beside} from "./live.js";
import {takeOver} from "./access.js";
import {isTrouble, notSynced} from "./sync.js";

/* `state` is the server's last word, and `turn` counts the questions, so that
   an answer older than another one doesn't count. `turning` is what the
   switch was set to and when, until the server has said how it went; `unheard`
   when a reload lost that answer. `code` is the one this tab was told, with the
   time it ends by this clock; `ended` what became of it while one looked.
   `asking` and `removing` hold the pairing whose Remove was pressed, `typed`
   what came of a code by the machine it was typed for, `looked` what Look
   again came to, `seen` Home's mark at the last question. `tried` is what the
   switch was last set to here: "Try again" sets it to that once more. */
const FRESH = {began: false, why: null, tried: true, codeWhy: null, ended: null, asking: null, told: null, paired: null, looked: null};
const M = {...FRESH, state: null, error: null, seen: undefined, turn: 0, turning: null, code: null, showing: false, removing: null, pairing: null, typed: new Map(), looking: false, looks: 0, timer: 0};
const TICK_MS = 1_000, BEGINS_MS = 1_000, TURNS_AT_MOST = 45_000, ANOTHER_S = 5;

const others = () => (homeDoc()?.rail?.machines ?? []).filter(machine => !machine.this_machine);
const isOffered = () => !S.elsewhere && !!homeDoc()?.rail?.opens_pages && others().length > 0;
const isShown = () => S.route.name === "settings" && S.route.arg === "machines" && !S.out;

/* --- what the server says --- */

/* Settings was entered, or another of its tabs left for this one. */
export function arrive() {
  Object.assign(M, FRESH);
  M.typed.clear();
}
/* The tab is loaded, also once it is shown again. */
export function load() {
  if (M.began && isShown()) look();
  else begin();
}
/* The Home document says whether there is anything to ask for; it can come
   after the tab is drawn. */
function begin() {
  if (M.began || !isShown() || !isOffered()) return;
  M.began = true;
  if (!M.turning && kept("turning")) M.turning = {...JSON.parse(kept("turning")), unheard: true};
  look().then(() => { if (M.state?.may_change) askToSync(); });
}
addEventListener("home-changed", () => {
  if (!M.began) begin();
  else if (isShown() && isOffered() && homeDoc().machines_mark !== M.seen) look();
});

async function look(limit = undefined) {
  M.seen = homeDoc()?.machines_mark;
  M.looks++;
  const turn = ++M.turn, said = await read("/api/machines/state", {}, limit);
  M.looks--;
  if (turn === M.turn) {
    beside("machines", said, look, isShown);
    took(said);
  }
  follow();
}
function took(said) {
  const before = drawn();
  M.error = said.error ?? null;
  if (!said.error) {
    codeOf(M.state?.code, said.code);
    M.state = known(said);
  }
  if (M.turning?.unheard) isTurned();
  if (drawn() !== before) drawSoon();
}
/* All that is drawn of the state: the seconds left are written into their
   place each second instead. */
const drawn = () => JSON.stringify([M.state, M.error, M.turning, M.why, M.ended, isOurs()], (key, value) => key === "left" ? undefined : value);
/* What became of a code is told to who was looking, and not days later. */
function codeOf(before, now) {
  if (now?.state === "open") {
    if (M.code && isOurs(now)) M.code.ends = Date.now() + now.left * 1000;
    M.ended = null;
  } else if (before?.state === "open") {
    M.code = null;
    M.ended = now;
    if (now) say(endOf(now));
  }
}
/* A code can be open that this tab wasn't told, or that a newer one of
   another tab took the place of. */
const isOurs = (code = M.state?.code) => !!M.code && code?.state === "open" && code.left < (M.code.ends - Date.now()) / 1000 + ANOTHER_S;
/* While the switch's file is held nobody can tell who is paired: the last list stays. */
const known = said => said.is_held ? {...said, paired: M.state?.paired ?? []} : said;
/* The server says for how long the switch is turning. One asked right after
   the press may not have begun yet. */
function isTurned() {
  const {on, at} = M.turning, since = Date.now() - at;
  if (M.error || !M.state ? since < TURNS_AT_MOST : M.state.turning != null || M.state.on !== on && since < BEGINS_MS) return;
  if (M.state?.on !== on) Object.assign(M, {tried: on, why: `The page wasn't turned ${on ? "on" : "off"}. Try again.`});
  M.turning = null;
  keep("turning", null);
}

function follow() {
  clearTimeout(M.timer);
  if (isShown() && isOffered() && (M.state?.code?.state === "open" || M.turning?.unheard)) M.timer = setTimeout(tick, TICK_MS, 1);
}
function tick(seconds) {
  if (!isShown()) return;
  const left = document.getElementById("code-left");
  if (left) left.textContent = leftOf(M.code);
  M.timer = setTimeout(tick, TICK_MS, seconds + 1);
  if (seconds % 2 === 0 && !M.looks && document.visibilityState === "visible" && !S.gone) look();
}
const leftOf = code => {
  const seconds = Math.max(0, Math.ceil((code.ends - Date.now()) / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
};

/* What was asked for is done all the same when only its answer was lost, so
   the page looks at how it stands before it says anything. */
const isLost = said => !!said.error && !said.status;
const AGAIN = "No answer came. Try again.";
const whyFailed = said => isLost(said) ? AGAIN : `${reason(said.error)}.`;

/* --- the switch --- */

/* It can be set back while it is turning: the last word is the one kept. */
async function turnTo(on) {
  const turning = M.turning = {on, at: Date.now()};
  Object.assign(M, {why: null, tried: on, codeWhy: null, ended: null});
  keep("turning", JSON.stringify(turning));
  say(TURNING[on]);
  draw();
  M.turn++;
  const said = await call("/api/machines/switch", {on});
  if (M.turning !== turning) return;
  if (isLost(said)) return isUnheard();
  M.turning = null;
  keep("turning", null);
  M.turn++;
  if (said.error) M.why = `${reason(said.error)}.`;
  else Object.assign(M, {state: known(said), why: said.why, error: null, code: said.on ? M.code : null});
  say(against()[0] ?? (M.state?.on ? "On." : "Off."));
  draw();
  follow();
}
/* No answer: the server goes on turning it all the same, also when it was the
   tab that hung up, by a reload. What came of it is in its state then. */
function isUnheard() {
  M.turning.unheard = true;
  follow();
}
const TURNING = {true: "Turning on\u2026", false: "Turning off\u2026"};
/* What stands against it, each sentence once. */
const against = () => [...new Set([M.why, M.state.trouble, M.state.on ? null : M.state.cannot].filter(Boolean))];
const NAME = "Open this machine's page from your other machines";
const ABOUT = "It goes through Tailscale, to you and nobody else. Each machine is paired once, with a code. Changing access, installing versions and pairing machines stay here.";
/* Off, with something left to do for that. */
const isLeftOver = () => !M.state.on && !!M.state.trouble;
const triesOn = () => !isLeftOver() && (M.why ? M.tried : true);
function switchRow(row) {
  const {on, address} = M.state, box = h("input", {type: "checkbox", role: "switch", "data-k": "machine pages", "aria-labelledby": "pages-name", "aria-describedby": "pages-about",
    onchange: event => turnTo(event.target.checked)});
  box.checked = M.turning?.on ?? on;
  const said = M.turning ? [h("small", {role: "status"}, TURNING[M.turning.on])]
    : [on ? h("small", {}, "On, at ", h("code", {}, address)) : null, against().map(why => h("small", {class: "bad"}, why)),
      M.why || M.state.trouble ? h("div", {class: "acts"}, btn(isLeftOver() ? "Turn it off again" : "Try again", () => turnTo(triesOn()), "machine pages again")) : null];
  return row("pages", NAME, ABOUT, box, said);
}

/* --- the code that pairs another machine --- */

async function showCode() {
  if (M.showing) return;
  Object.assign(M, {showing: true, codeWhy: null});
  draw();
  const said = await call("/api/machines/code", {});
  M.showing = false;
  if (said.code) {
    Object.assign(M, {code: {text: said.code, ends: Date.now() + said.seconds * 1000}, ended: null});
    say(`The code is ${spelled(said.code)}.`);
  } else M.codeWhy = said.error ? whyFailed(said) : said.why;
  passFocus("code", "code show");
  await look();
  draw();
}
/* Told before the code: the machine keeps its pairing in a file, which any
   program of the same person can read. */
const WHO_ELSE = "Pair only a machine that you trust with your personal page. Every program that runs there under your login, a work session's script included, can then use it as you do: read every note, approve drafts, change memories.";
const spelled = text => [...text].join(" ");
const endOf = ({state, by}) => state === "used" ? `${by} is paired now.` : state === "late" ? "The code has run out." : "The code was typed wrong too often, so it is good no longer.";
function codePart() {
  const isOpen = M.state.code?.state === "open", mine = isOpen && isOurs();
  return part("Pair another machine", "code", h("p", {}, WHO_ELSE),
    mine ? [h("p", {class: "code"}, h("span", {"aria-hidden": "true"}, h("span", {}, M.code.text.slice(0, 4)), " ", h("span", {}, M.code.text.slice(4))), h("span", {class: "unseen"}, spelled(M.code.text))),
      h("p", {}, "On your other machine: Settings, Machines, Enter a code."),
      h("p", {class: "small muted"}, h("span", {id: "code-left"}, leftOf(M.code)), " left. It is good for one machine.")]
      : [M.ended ? h("p", {class: M.ended.state === "used" ? null : "bad"}, endOf(M.ended)) : null,
        isOpen ? h("p", {}, "A code can still be used that isn't shown here. A new one takes its place.")
          : M.ended ? null : muted("A code is good for one machine and for ten minutes."),
        M.codeWhy ? h("p", {class: "bad"}, M.codeWhy) : null,
        h("div", {class: "acts"}, btn(M.showing ? "Getting a code\u2026" : isOpen || M.ended ? "Show a new code" : "Show a code", showCode, "code show"))]);
}

/* --- the paired machines --- */

function pairedPart() {
  const {paired} = M.state, names = unique(paired.map(one => one.name));
  if (!paired.length && !M.told) return null;
  return part("Paired machines", "paired", M.told ? h("p", {class: M.told.bad ? "bad" : null}, M.told.text) : null, h("ul", {class: "bare paired"}, paired.map((one, at) => pairedRow(one, names[at]))));
}
function pairedRow(one, name) {
  const question = `Remove ${one.name}? It can't open this page until it is paired again.`;
  return h("li", {}, h("div", {class: "what"}, h("b", {}, one.name),
    h("small", {class: "muted"}, `Paired ${shortDay(one.since)}, last used ${shortDay(one.used)}. Ends ${shortDay(one.ends)} if it isn't used.`)),
    M.asking !== one.id ? btn("Remove", () => askFor(one, name), `remove ${name}`)
      : h("div", {class: "question"}, h("p", {}, question), h("div", {class: "acts", role: "group", "aria-label": question, onkeydown: event => { if (event.key === "Escape") letBe(name); }},
        btn(M.removing ? "Removing\u2026" : "Remove", () => remove(one, name), `remove yes ${name}`), M.removing ? null : btn("Not now", () => letBe(name), `remove no ${name}`))));
}
function askFor(one, name) {
  if (M.removing) return;
  Object.assign(M, {asking: one.id, told: null});
  S.focus = `remove no ${name}`;
  draw();
}
function letBe(name) {
  if (M.removing) return;
  M.asking = null;
  S.focus = `remove ${name}`;
  draw();
}
async function remove(one, name) {
  if (M.removing) return;
  M.removing = one.id;
  draw();
  const said = await call("/api/machines/remove", {id: one.id}), now = isLost(said) ? await read("/api/machines/state", {}) : said;
  const isGone = !now.error && !now.why && !now.is_held && !now.paired.some(({id}) => id === one.id);
  const why = isLost(now) || isLost(said) && now.is_held ? `No answer came, so it isn't known whether ${one.name} was removed.`
    : now.error ? `${one.name} wasn't removed: ${reason(now.error)}.` : `${one.name} wasn't removed. ${now.why ?? "Try again."}`;
  Object.assign(M, {asking: null, removing: null, told: isGone ? {text: `${one.name} is removed.`} : {text: why, bad: true}});
  M.turn++;
  if (!now.error) M.state = known(now);
  say(M.told.text);
  passFocus(isGone ? "paired" : `remove ${name}`, name);
  draw();
  follow();
}

/* --- a code of another machine, typed here --- */

const lacksPage = machine => !machine.has_page;
/* The text is an open edit from its first letter on. */
const editOf = machine => edits.get(`code ${machine}`) ?? {key: `code ${machine}`, from: {typed: ""}, now: {typed: ""}, sent: null, told: null};
const TYPED = {
  wrong: name => `That isn't the code that ${name} shows. Look again, and try once more.`,
  none: name => `${name} shows no code. Press "Show a code" there first.`,
  used: name => `That code was used already. Show a new one on ${name}.`,
  late: name => `That code has run out. Show a new one on ${name}.`,
  tries: name => `That code was typed wrong too often. Show a new one on ${name}.`,
};
const whyNotPaired = (said, name) => said.error ? whyFailed(said) : TYPED[said.reason]?.(name) ?? whyNotOpen(said.reason, name, said.detail);
/* A form that is drawn again around its focused button keeps this press and
   gets a new field, so the text is looked up here. */
async function pair({name}) {
  const edit = editOf(name);
  if (M.pairing || !edit.now.typed.trim()) return;
  M.pairing = name;
  M.typed.delete(name);
  M.paired = null;
  draw();
  const said = await call("/api/machines/pair", {machine: name, code: edit.now.typed});
  if (isLost(said)) await refresh();
  M.pairing = null;
  if (isLost(said) ? !others().some(machine => machine.name === name && machine.paired) : said.error || said.reason) {
    M.typed.set(name, whyNotPaired(said, name));
    say(M.typed.get(name));
    passFocus(`typed code ${name}`, `code ${name}`);
    return draw();
  }
  edits.delete(edit.key);
  M.paired = name;
  pairedAgain(name);
  say(pairedWith(name));
  passFocus("enter", `code ${name}`);
  await refresh();
  draw();
}
const pairedWith = name => S.thread ? `Paired. Open Erudition with \`erudition ui\` to go to ${name}'s page.` : `Paired. ${name} is in the sidebar now.`;
function codeForm(machine, at) {
  const {name} = machine, edit = editOf(name), isBusy = M.pairing === name, told = M.typed.get(name), id = `enter-${at}`;
  const input = field(edit, "typed", `Code that ${name} shows`, {class: "mono", id, autocomplete: "off", autocapitalize: "characters", spellcheck: "false", maxlength: 40,
    "aria-invalid": told ? "true" : null, "aria-describedby": told ? `${id}-why` : null});
  input.addEventListener("input", () => isChanged(edit) ? edits.set(edit.key, edit) : edits.delete(edit.key));
  return h("li", {}, h("form", {onsubmit: event => { event.preventDefault(); pair(machine); }}, h("label", {for: id}, h("b", {}, name)), input,
    h("button", {"data-k": `pair code ${name}`}, isBusy ? "Pairing\u2026" : "Pair")), told ? h("p", {id: `${id}-why`, class: "bad small"}, told) : lacksPage(machine) ? noPage() : null);
}
const isSynced = () => homeDoc()?.sync?.state !== "off";
/* The address of another machine's page comes with a sync. */
const askToSync = () => isSynced() ? read("/api/sync", {}) : null;
let lacked = 0;
async function lookAgain() {
  if (M.looking) return;
  Object.assign(M, {looking: true, looked: null});
  lacked = others().filter(lacksPage).length;
  draw();
  const said = await askToSync();
  if (said?.error) return lookedAt(whyFailed(said), true);
  await refresh();
  isLookedAt();
}
/* A sync goes on after its answer: its end comes with the Home document. */
function isLookedAt() {
  const sync = homeDoc()?.sync;
  if (!M.looking || sync?.state === "syncing") return;
  if (isTrouble(sync)) lookedAt(notSynced(sync), true, true);
  else lookedAt(others().filter(lacksPage).length === lacked ? "Nothing new." : null);
}
function lookedAt(text, isBad = false, isOfSync = false) {
  Object.assign(M, {looking: false, looked: text && {text, isBad, isOfSync}});
  if (text) say(text);
  drawSoon();
}
/* That it couldn't sync is said only as long as that is so. */
const looked = () => M.looked?.isOfSync && !isTrouble(homeDoc()?.sync) ? null : M.looked;
addEventListener("home-changed", isLookedAt);
const NO_PAGE = "Its page isn't open to other machines, or that hasn't reached this machine yet.", noPage = () => h("p", {class: "small muted"}, NO_PAGE);
/* A form stays as long as something is typed in it. */
function enterPart() {
  const isTyped = ({name}) => edits.has(`code ${name}`), list = others().map((machine, at) => ({machine, at})).filter(({machine}) => !machine.has_page || !machine.paired || isTyped(machine));
  if (!list.length && !M.paired) return null;
  return part("Enter a code", "enter", M.paired ? h("p", {}, pairedWith(M.paired).split("`").map((text, at) => at % 2 ? h("code", {}, text) : text)) : null,
    h("ul", {class: "bare enter"}, list.map(({machine, at}) => machine.has_page || isTyped(machine) ? codeForm(machine, at) : h("li", {}, h("b", {}, machine.name), noPage()))),
    list.some(({machine}) => lacksPage(machine)) && isSynced() ? h("div", {class: "acts"}, btn(M.looking ? "Looking\u2026" : "Look again", lookAgain, "look for pages"),
      looked() ? h("span", {class: looked().isBad ? "small bad" : "small muted"}, looked().text) : null) : null);
}

/* --- the part --- */

const part = (name, key, ...kids) => h("section", {class: "access-part"}, h("h3", {class: "section-label", tabindex: -1, "data-k": key}, name), kids);

/* What a login sees that can't change it: whether it is on, and with which
   machines it is paired. */
function onlyTold(row, isPersonal) {
  const {on, paired} = M.state;
  return row("pages", NAME, `${on ? "On" : "Off"}. ${paired.length ? `Paired with ${paired.map(one => one.name).join(", ")}.` : ""}`,
    null, h("small", {class: "muted"}, isPersonal ? takeOver("This") : "Only the personal account can change this."));
}
/* `row` is how Settings draws a row. Without another machine, and in a
   release that shuts the door, there is nothing under the list. */
export function machinesPart(row, isPersonal) {
  if (S.elsewhere) return homeDoc().rail.opens_pages ? muted(`Which machines may open this page is set at ${S.elsewhere.host}.`) : null;
  if (!isOffered()) return null;
  if (!M.state) return M.error ? failed("Which machines may open this page couldn't be loaded.", `${reason(M.error)}.`, () => look()) : muted("Loading");
  if (!M.state.may_change) return onlyTold(row, isPersonal);
  return [switchRow(row), M.state.on && !M.turning ? codePart() : null, pairedPart(), enterPart()];
}
/* A tab of this machine that is loading its state isn't drawn yet. */
export const isReady = () => !isOffered() || !!(M.state || M.error);
