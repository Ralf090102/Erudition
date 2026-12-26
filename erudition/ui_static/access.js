/* Who may do what (v21/20), below the owner's own account in Settings: a
   table of boxes for each other account, what waits for an approval, what the
   ticks would change, and what became of it. Boxes are ticked, "See what
   changes" asks the server for a plan in words, "Apply" sends that plan's id
   and the numbers of the linked files that were ticked in it. Nothing else
   does any of it: no address, no key.

   The table is `/api/access`, which only the owner's page gets, on a server
   the owner started. What is ticked and not applied is an open edit, so the
   page doesn't reload over it. A plan is good for the ticks it was asked for:
   another tick, or news of the table, ends it. On another machine's page
   nothing is ticked: what is in force there is Home's word on it. */

import {S, draw, drawSoon, edits, passFocus, say} from "./state.js";
import {h, btn, muted, bad, limited, failed, reason, stateText, doItThere} from "./dom.js";
import {plural} from "./format.js";
import {call, read} from "./server.js";
import {beside, loading} from "./live.js";
import {homeDoc, refresh} from "./rail.js";
import {syncLine, watch} from "./sync.js";

const EDIT = "access", ACTIONS = [["read", "Read"], ["write", "Write"], ["log", "Log"]], ZONES = 10, NAMES = 20, HOLDS = 3;
const NOT_KNOWN = "No answer came, so it isn't known whether this was done.";
/* `turn` counts the ticks: a plan that comes for an older turn isn't shown.
   `told` is why something came to nothing, `unsure` whether an apply had no
   answer, `done` what the last apply did. */
const A = {doc: null, error: null, seen: null, turn: 0, sending: null, plan: null, taken: new Set(), told: null, unsure: false, done: null};
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/* --- the table, and what is ticked in it --- */

const isHere = () => homeDoc()?.access_here === true && !S.elsewhere;
export async function load(limit = undefined) {
  if (!isHere()) return;
  A.seen = inHome();
  const said = await loading("access", read("/api/access", {}, limit));
  if (!said) return;
  beside("access", said, load, () => S.route.name === "settings");
  A.error = said.error ?? null;
  if (!said.error) {
    if (A.plan && A.sending !== "apply" && A.doc && !same(said, A.doc)) {
      A.plan = null;
      tell("Access changed since you looked. Look again.");
    }
    A.doc = said;
    prune();
  }
  drawSoon();
}
/* Home names the access of every account, and has a mark that is another one
   when anything else of the table is. */
const inHome = () => JSON.stringify([homeDoc().access, homeDoc().access_mark]);
export function news() {
  if (isHere() && inHome() !== A.seen) load();
}
export function arrive() {
  if (!A.sending) Object.assign(A, {done: null, told: null, unsure: false});
}

const row = (account, zone) => JSON.stringify([account, zone]);
const given = (account, zone) => A.doc.accounts.find(one => one.account === account)?.allow[zone] ?? [];
const ticked = (account, zone) => edits.get(EDIT)?.now[row(account, zone)] ?? given(account, zone);
const isTicked = () => edits.has(EDIT);
/* A row that is ticked as it is already is no change, and neither is one of
   an account or a zone that has gone. */
function prune() {
  const edit = edits.get(EDIT);
  if (!edit || A.doc?.state !== "ok") return;
  const all = A.doc.accounts.flatMap(({account}) => A.doc.zones.map(({zone}) => [account, zone]));
  edit.now = Object.fromEntries(all.map(([account, zone]) => [row(account, zone), edit.now[row(account, zone)], given(account, zone)])
    .filter(([, now, was]) => now && !same(now, was)));
  if (!Object.keys(edit.now).length) edits.delete(EDIT);
}
function tick(account, zone, action, isOn) {
  const held = ticked(account, zone), edit = edits.get(EDIT) ?? {key: EDIT, kind: EDIT, from: {}, now: {}};
  edit.now[row(account, zone)] = ACTIONS.map(([one]) => one).filter(one => one === action ? isOn : held.includes(one));
  edits.set(EDIT, edit);
  prune();
  A.turn++;
  Object.assign(A, {plan: null, told: null, unsure: false, done: null});
  draw();
}
function putBack() {
  edits.delete(EDIT);
  A.turn++;
  Object.assign(A, {plan: null, told: null});
  S.focus = "title";
  draw();
}

/* --- looking and applying --- */

function tell(why) {
  A.told = why;
  say(why);
}
async function look() {
  if (A.sending) return;
  const turn = A.turn, rows = Object.entries(edits.get(EDIT)?.now ?? {}).map(([key, allow]) => {
    const [account, zone] = JSON.parse(key);
    return {account, zone, allow};
  });
  Object.assign(A, {sending: "look", told: null, unsure: false, done: null});
  draw();
  const said = await call("/api/access/plan", {grants: rows});
  A.sending = null;
  if (turn !== A.turn) return draw();
  if (said.error) {
    tell(said.status ? `${reason(said.error)}.` : "No answer came. Try again.");
    load();
  } else {
    Object.assign(A, {plan: said, taken: new Set()});
    passFocus("access plan", "access look");
    say(said.nothing ? "Nothing changes" : "What changes is shown");
  }
  draw();
}
function notNow() {
  A.plan = null;
  S.focus = "access look";
  draw();
}
async function apply() {
  if (A.sending || !A.plan) return;
  A.sending = "apply";
  draw();
  const said = await call("/api/access/apply", {plan: A.plan.plan, offers: [...A.taken]});
  Object.assign(A, {sending: null, plan: null, taken: new Set()});
  if (said.error && !said.status) A.unsure = true;
  else if (said.error) tell(`${said.status < 500 ? "" : "Nothing was approved. "}${reason(said.error)}.`);
  else {
    edits.delete(EDIT);
    A.done = said;
  }
  passFocus(said.error ? "access look" : "access done", "access apply");
  if (A.unsure) say(NOT_KNOWN);
  else if (!said.error) say(said.failed.length ? "Applied, but not all of it was done" : "Applied");
  draw();
  await Promise.all([load(), refresh()]);
  draw();
}

/* --- what is drawn --- */

const part = (name, key, ...kids) => h("section", {class: "access-part"}, h("h3", {class: "section-label", tabindex: -1, "data-k": key}, name), kids);
/* More than `NAMES` lines are counted, and open to all that the server sent. */
function lines(key, list, cls = "") {
  const [shown, more] = limited(key, list, NAMES);
  return [h("ul", {class: `bare ${cls}`}, shown.map(one => h("li", {}, one))), more];
}
function counted(one, key, says = "", names = "small muted") {
  return h("div", {class: "counted"}, h("p", {class: says}, one.says), one.names.length ? lines(key, one.names, names) : null,
    one.names.length && one.count > one.names.length && (one.names.length <= NAMES || S.all.has(key))
      ? muted(`And ${one.count - one.names.length} more, which aren't named here.`) : null);
}

/* Log is about a zone's projects. Where there is none its box does nothing,
   and stands only for a right that is there already, to take it back. */
const isOffered = (action, hasProject, ...held) => action !== "log" || hasProject || held.some(actions => actions.includes(action));
function zoneRow(account, {zone, holds, has_project}) {
  const now = given(account.account, zone), inForce = account.in_force[zone] ?? [], isChanged = !same(ticked(account.account, zone), now);
  const state = isChanged ? "Changed here, not applied yet" : same(now, inForce) ? null
    : `Waits for your approval. In force now: ${inForce.join(", ") || "nothing"}`;
  return h("tr", {}, h("th", {scope: "row"}, h("span", {}, zone),
    h("small", {class: "muted"}, holds.slice(0, HOLDS).join(", "), holds.length > HOLDS ? ` and ${holds.length - HOLDS} more` : ""),
    state ? h("small", {}, state) : null),
    ACTIONS.map(([action]) => {
      if (!isOffered(action, has_project, now, inForce, ticked(account.account, zone))) return h("td", {}, h("span", {class: "unseen"}, "No project to log about"));
      const box = h("input", {type: "checkbox", "data-k": `tick ${account.account} ${zone} ${action}`, "aria-label": `${account.account}: ${action} ${zone}`,
        disabled: A.sending === "apply", onchange: event => tick(account.account, zone, action, event.target.checked)});
      box.checked = ticked(account.account, zone).includes(action);
      return h("td", {}, h("label", {class: "pick"}, box));
    }));
}
/* The zones an account has something in come first; the order follows the
   server's table, so that no row moves under a tick. */
function accountTable(account, at) {
  const has = ({zone}) => zone in account.allow || zone in account.in_force, key = `zones ${account.account}`;
  const zones = [...A.doc.zones.filter(has), ...A.doc.zones.filter(zone => !has(zone))];
  const [shown, more] = limited(key, zones, ZONES, ({zone}) => row(account.account, zone) in (edits.get(EDIT)?.now ?? {}));
  return h("section", {class: "access-of", "aria-labelledby": `access-of-${at}`}, h("h4", {id: `access-of-${at}`}, account.account),
    zones.length ? h("table", {}, h("thead", {}, h("tr", {}, h("th", {scope: "col"}, "Zone"), ACTIONS.map(([, word]) => h("th", {scope: "col"}, word)))),
      h("tbody", {}, shown.map(zone => zoneRow(account, zone)))) : muted("There are no zones yet."), more);
}

function lookPart() {
  const waits = A.doc.waiting.length > 0;
  const told = [A.told ? bad(A.told) : null,
    A.unsure ? bad(NOT_KNOWN, A.error ? "" : " The table shows access as it is now.") : null].filter(Boolean);
  if (!isTicked() && !waits) return [told, muted("Tick or clear a box to change what an account may do. Nothing changes until you have seen what it opens and pressed Apply.")];
  return [told, muted(isTicked() && waits ? "“See what changes” shows your change together with what waits. Both are applied together."
    : waits ? "“See what changes” shows what waits. Nothing is approved before you have seen it and pressed Apply." : "Nothing changes until you have seen what it opens and pressed Apply."),
  h("div", {class: "acts"}, btn(A.sending === "look" ? "Looking…" : "See what changes", look, "access look", "main"),
    isTicked() ? btn("Undo the ticks", putBack, "access back") : null)];
}

/* What approving does, first; then what that opens, what it closes, and what
   could join. What is approved and what opens are never folded away. */
function planPart() {
  const {plan} = A, key = word => `${word} ${plan.plan}`;
  const headed = (name, list) => h("h4", {}, list.length > NAMES ? `${name}, ${list.length}` : name);
  const listed = (name, list) => list.length ? h("div", {class: "counted"}, headed(name, list), h("ul", {class: "bare"}, list.map(one => h("li", {}, one)))) : null;
  const [offers, more] = limited(key("offers"), plan.offers, NAMES, offer => A.taken.has(offer.number));
  const all = (list, word, says, names) => list.map((one, at) => counted(one, key(`${word} ${at}`), says, names));
  if (plan.nothing) return part("What changes", "access plan", h("p", {}, "Nothing: access is this way already."), h("div", {class: "acts"}, btn("Close", notNow, "access not now")));
  return part("What changes", "access plan",
    listed("This waited for your approval already", plan.waiting),
    listed(plan.waiting.length ? "And this is your change" : "Your change", plan.yours),
    listed("This waited too, and your change takes its place", plan.dropped),
    all(plan.found, "found", "accent", "small accent"),
    plan.opens.map(line => h("p", {class: "accent"}, line)),
    all(plan.gains, "gains", "accent"),
    all(plan.losses, "losses"),
    plan.gains.length || plan.opens.length || plan.found.length ? null : h("p", {}, "It opens nothing on this machine that is closed now."),
    plan.closed.length ? h("div", {class: "counted"}, lines(key("closed"), plan.closed, "small muted")) : null,
    offers.length ? h("div", {class: "offers"}, headed("Linked from what becomes readable, and closed", plan.offers),
      muted("Tick what is to be opened too. What isn't ticked stays closed."), offers.map(offer => offered(offer, key)), more) : null,
    all(plan.others, "others", "small muted"),
    h("div", {class: "acts"}, btn(A.sending === "apply" ? "Applying…" : "Apply", apply, "access apply", "main"),
      A.sending ? null : [btn("Not now", notNow, "access not now"), muted("Nothing has changed yet.")]));
}
function offered(offer, key) {
  const box = h("input", {type: "checkbox", "data-k": `offer ${offer.number}`, disabled: A.sending === "apply",
    onchange: event => { event.target.checked ? A.taken.add(offer.number) : A.taken.delete(offer.number); }});
  box.checked = A.taken.has(offer.number);
  const all = (list, word, says, names) => list.map((one, at) => counted(one, key(`offer ${offer.number} ${word} ${at}`), says, names));
  return h("div", {class: "offer"}, h("label", {class: "pick"}, box, h("span", {}, offer.says)),
    h("div", {class: "about"}, all(offer.found, "found", "accent", "small accent"), all(offer.gains, "gains", "accent"),
      offer.holds ? all([offer.holds], "holds", "small muted") : null, all([offer.from], "from", "small muted")));
}

function donePart() {
  const {failed: missing, lines: did, approved} = A.done, sync = homeDoc()?.sync;
  watch(sync);
  return part("Applied", "access done",
    missing.length ? [missing.map(line => h("p", {class: "bad"}, line)),
      h("p", {}, approved ? "The new access is in force, but this part of it wasn't done." : "Access stays as it was approved, but this wasn't done.",
        " Once that is put right, run ", h("code", {}, "erudition access approve"), " in your own terminal.")]
      : h("p", {}, approved ? "The new access is in force." : "What waited is taken back. Access stays as it was approved."),
    lines("access done", did, "small muted"), syncLine(sync, "access sync"));
}

export const takeOver = what => [`${what} can't be changed here: this page was started by a work session. Run `, h("code", {}, "erudition ui"), " in your own terminal, and this page takes over."];
function seenFromElsewhere() {
  const panel = homeDoc()?.access;
  if (panel?.state !== "ok") return stateText(panel ?? {state: "error", message: null}, "access");
  const others = panel.in_force.filter(account => !account.everything), told = homeDoc().waiting?.items?.find(item => item.kind === "access")?.detail;
  const waiting = panel.pending_lines.length && told ? told.split("\n") : panel.pending_lines;
  return [
    part("Other accounts", "access of", muted(`Access is changed at ${S.elsewhere.host} only.`), others.length ? others.map(({account, zones}, at) => h("section", {class: "access-of", "aria-labelledby": `access-of-${at}`},
      h("h4", {id: `access-of-${at}`}, account), zones.length ? h("table", {}, h("thead", {}, h("tr", {}, h("th", {scope: "col"}, "Zone"), ACTIONS.map(([, word]) => h("th", {scope: "col"}, word)))),
        h("tbody", {}, zones.map(({zone, allow}) => h("tr", {}, h("th", {scope: "row"}, zone), ACTIONS.map(([action]) => h("td", {}, allow.includes(action) ? "Yes" : "No")))))) : muted("Nothing.")))
      : h("p", {}, "There's no other account yet, so nobody else reads anything here.")),
    waiting.length ? part("Waiting for your approval", "access waiting", lines("access waiting", waiting), doItThere()) : null,
  ];
}
/* What Settings shows below the owner's own row. */
export function accessPart() {
  if (S.elsewhere) return seenFromElsewhere();
  if (!isHere()) return h("p", {}, takeOver("Access"));
  if (A.error) return [failed("Who may do what couldn't be loaded.", `${reason(A.error)}.`, () => load()), A.unsure ? bad(NOT_KNOWN) : null];
  if (!A.doc) return muted("Loading");
  if (A.doc.state === "error") return failed("Access can't be changed here until the vault's list of accounts (System/machines.toml) is put right.", A.doc.message, () => load());
  const {accounts, waiting} = A.doc;
  return [
    part("Other accounts", "access of", accounts.length ? [
      muted("Read opens a zone's notes and repos, Write changes them, Log adds Log lines about its projects. A zone without a project has no box for Log."), accounts.map(accountTable)]
      : h("p", {}, "There's no other account yet, so nobody else reads anything here. ", h("code", {}, "erudition scope add <name>"), " in your own terminal adds one.")),
    waiting.length && !A.plan ? part("Waiting for your approval", "access waiting", waiting.length > NAMES ? h("p", {}, plural(waiting.length, "change")) : null, lines("access waiting", waiting)) : null,
    A.plan ? planPart() : A.done ? [donePart(), accounts.length ? lookPart() : null] : accounts.length || waiting.length ? h("section", {class: "access-part"}, lookPart()) : null,
  ];
}
export const isReady = () => !isHere() || !!(A.doc || A.error);
