"use strict";

const MAX_ITEMS = 8, MAX_LINES = 12;
const PING_MS = 30_000, DOCTOR_MS = 5_000, UNDO_MS = 6_000;
const PAGE = crypto.randomUUID();
const S = {key: null, home: null, gone: false, all: new Set(), open: new Set(), focus: null, asked: 0, drawn: 0, doctorTimer: 0,
  waiting: [], done: new Set(), ticked: new Set(), edit: null, told: new Map(), notices: []};
const $ = id => document.getElementById(id);

/* --- elements. Text only ever goes in as text: nothing here parses HTML. --- */

function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name.startsWith("on")) el.addEventListener(name.slice(2), value);
    else if (value !== false && value != null) el.setAttribute(name, value === true ? "" : value);
  }
  el.append(...kids.flat(Infinity).filter(kid => kid != null && kid !== false && kid !== ""));
  return el;
}
const btn = (label, onclick, key, cls) => h("button", {type: "button", class: cls, "data-k": key, onclick}, label);
const muted = (...kids) => h("p", {class: "small muted"}, ...kids);
const tag = account => account && account !== "personal" ? [" ", h("span", {class: "tag"}, account)] : null;
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const plain = text => unlinked(text).replace(/\*\*(.+?)\*\*/g, "$1").replaceAll("`", "");
const unlinked = text => text.replace(/\[\[(?:[^\]|]*\|)?([^\]]*)\]\]/g, "$1");
const noteLink = (path, ...kids) => path ? h("a", {href: `obsidian://open?path=${encodeURIComponent(path)}`}, ...kids) : kids;

/* Text cut after three lines. `fit` shows the button only where text is cut. */
function cut(key, cls, ...kids) {
  const open = S.open.has(key);
  const flip = () => { open ? S.open.delete(key) : S.open.add(key); draw(); };
  return [h("p", {class: open ? cls : `${cls} clamp`}, ...kids),
    h("button", {type: "button", class: "text small", "data-k": `more ${key}`, hidden: !open, onclick: flip}, open ? "Less" : "More")];
}
function fit() {
  for (const el of document.querySelectorAll(".clamp")) el.nextElementSibling.hidden = el.scrollHeight <= el.clientHeight + 1;
}
function limited(key, list, max) {
  if (S.all.has(key) || list.length <= max) return [list, null];
  return [list.slice(0, max), showAll(key, list.length)];
}
const showAll = (key, count) => btn(`Show all (${count})`, () => { S.all.add(key); draw(); }, `all ${key}`, "text");

/* --- dates. A day is written 2026-03-10 and is this machine's local day. --- */

const DAY = new Intl.DateTimeFormat("en-GB", {weekday: "long", day: "numeric", month: "long"});
const SHORT = new Intl.DateTimeFormat("en-GB", {day: "numeric", month: "short"});
const TIME = new Intl.DateTimeFormat("en-GB", {hour: "2-digit", minute: "2-digit"});
const asDay = day => new Date(...day.split("-").map((part, at) => Number(part) - (at === 1 ? 1 : 0)));
const today = () => S.home.generated_at.slice(0, 10);
function dayName(day) {
  const back = Math.round((asDay(today()) - asDay(day)) / 86_400_000);
  return back === 0 ? "Today" : back === 1 ? "Yesterday" : DAY.format(asDay(day));
}
const moment = stamp => `${SHORT.format(new Date(stamp))}, ${TIME.format(new Date(stamp))}`;
const ago = hours => hours < 1 ? "under an hour ago" : hours < 48 ? `${plural(Math.round(hours), "hour")} ago` : `${plural(Math.round(hours / 24), "day")} ago`;

/* --- panels --- */

function copyButton(command, key) {
  return btn("Copy command", async event => {
    const button = event.currentTarget;
    try {
      await navigator.clipboard.writeText(command);
      button.textContent = "Copied";
    } catch {
      button.textContent = "Couldn't copy";
    }
    setTimeout(() => { button.textContent = "Copy command"; }, 2000);
  }, key);
}
function stateText(panel, key) {
  return [h("p", {class: panel.state === "error" ? "bad" : "muted"}, panel.state === "error" ? "This part couldn't be read." : "Off."),
    muted(panel.message), panel.fix ? h("p", {}, h("code", {}, panel.fix), " ", copyButton(panel.fix, `fix ${key}`)) : null];
}

const itemKey = item => item.kind === "draft" ? `draft ${item.id}` : [item.kind, item.title, item.account].join(" ");
function needItem(item) {
  const key = itemKey(item);
  if (item.kind === "draft") return draftItem(item, key);
  const bad = item.kind === "check" || item.kind === "error";
  const more = [
    item.kind === "check" ? `Checked ${moment(item.checked_at)}.` : null,
    item.kind === "machine" && item.checked_at ? `Last report ${moment(item.checked_at)}.` : null,
    item.fix && !item.command ? `Fix: ${item.fix}` : null,
  ].filter(Boolean).join(" ");
  return h("div", {class: "item"}, h("span", {class: "slot"}),
    h("div", {class: "body"}, h("p", {class: bad ? "bad" : ""}, h("b", {}, item.title), tag(item.account)),
      item.detail ? cut(key, "small muted lines", item.kind === "blocked" ? plain(item.detail) : item.detail) : null,
      more ? muted(more) : null, item.command ? h("p", {}, h("code", {}, item.command)) : null),
    h("div", {class: "acts"}, item.command && (!item.host || item.host === S.home.host) ? copyButton(item.command, `copy ${key}`) : null,
      item.note ? noteLink(item.note, "Open note") : null));
}
function draftItem(item, key) {
  const editing = S.edit?.id === item.id;
  const box = h("input", {type: "checkbox", "data-k": `tick ${item.id}`, "aria-label": `Select the draft: ${plain(item.what).slice(0, 60)}`,
    onchange: event => { event.target.checked ? S.ticked.add(item.id) : S.ticked.delete(item.id); draw(); }});
  box.checked = S.ticked.has(item.id);
  return h("div", {class: "item"}, box, h("div", {class: "body"},
    h("p", {class: "small muted"}, "Draft, ", noteLink(item.note, SHORT.format(asDay(item.date))), ", ", h("b", {}, item.project), tag(item.account)),
    editing ? editor(item) : cut(key, "", plain(item.what), item.outcome ? h("span", {class: "muted"}, ` → ${plain(item.outcome)}`) : null),
    S.told.has(item.id) ? h("p", {class: "bad small", role: "status"}, S.told.get(item.id)) : null),
    editing ? null : h("div", {class: "acts"},
      btn("Approve", () => act("approve", [item]), `approve ${item.id}`, "main"),
      btn("Edit", () => { S.edit = {id: item.id, what: unlinked(item.what), outcome: unlinked(item.outcome)}; S.focus = `what ${item.id}`; draw(); }, `edit ${item.id}`),
      btn("Discard", () => act("discard", [item]), `discard ${item.id}`)));
}
function editor(item) {
  const field = (name, label) => {
    const input = h("input", {type: "text", "data-k": `${name} ${item.id}`, "aria-label": label, oninput: event => { S.edit[name] = event.target.value; }});
    input.value = S.edit[name];
    return input;
  };
  const what = field("what", "What happened"), close = () => { S.edit = null; S.focus = `edit ${item.id}`; draw(); };
  const save = event => {
    event.preventDefault();
    if (!S.edit.what.trim()) {
      S.told.set(item.id, "Say what happened.");
      S.focus = `what ${item.id}`;
      return draw();
    }
    const same = S.edit.what === unlinked(item.what) && S.edit.outcome === unlinked(item.outcome);
    const text = [S.edit.what, S.edit.outcome].map(part => part.replaceAll("→", "->").trim()).filter(Boolean).join(" → ");
    act("approve", [item], same ? {} : {[item.id]: text});
  };
  return h("form", {class: "edit", onsubmit: save, onkeydown: event => { if (event.key === "Escape") close(); }}, what, field("outcome", "Outcome"),
    h("div", {class: "acts"}, h("button", {class: "main", "data-k": `save ${item.id}`}, "Save and approve"), btn("Cancel", close, `cancel ${item.id}`)));
}
function bulkBar(items) {
  const ticked = items.filter(item => item.kind === "draft" && S.ticked.has(item.id));
  return ticked.length ? h("div", {class: "bulk"}, `${ticked.length} selected:`, btn("Approve", () => act("approve", ticked), "bulk approve", "main"),
    btn("Discard", () => act("discard", ticked), "bulk discard")) : null;
}

/* --- acting on drafts. An action leaves the list at once and is sent when its
   undo time is over, or when the page is left. The server moves only a draft
   whose line is still the one shown here. --- */

const hidden = id => S.done.has(id) || S.waiting.some(action => action.items.some(item => item.id === id));
const needs = () => (S.home.needs_you.items ?? []).filter(item => item.kind !== "draft" || !hidden(item.id));

function act(verb, items, edits = {}) {
  const ids = items.map(item => item.id), drafts = needs().filter(item => item.kind === "draft");
  const next = drafts[drafts.findIndex(item => item.id === ids.at(-1)) + 1];
  const action = {verb, items, edits, sent: false};
  action.timer = setTimeout(() => send(action), UNDO_MS);
  S.waiting.push(action);
  ids.forEach(id => { S.ticked.delete(id); S.told.delete(id); });
  S.edit = null;
  S.focus = next ? `${verb} ${next.id}` : `undo ${ids[0]}`;
  draw();
}
function undo(action) {
  clearTimeout(action.timer);
  S.waiting = S.waiting.filter(other => other !== action);
  S.focus = `${action.verb} ${action.items[0].id}`;
  draw();
}
async function send(action, leaving = false) {
  clearTimeout(action.timer);
  action.sent = true;
  toasts();
  const ids = action.items.map(item => item.id);
  const answer = await ask("/api/drafts", {approve: action.verb === "approve" ? ids : [], discard: action.verb === "discard" ? ids : [],
    edits: action.edits, expected: Object.fromEntries(action.items.map(item => [item.id, item.line]))}, leaving);
  const said = answer ? await answer.json().catch(() => ({error: "no answer"})) : {error: "Erudition has stopped"};
  S.waiting = S.waiting.filter(other => other !== action);
  if (said.error) {
    ids.forEach(id => S.told.set(id, `Not saved: ${said.error}.`));
  } else {
    [...said.approved, ...said.discarded, ...said.gone].forEach(id => S.done.add(id));
    said.changed.forEach(id => S.told.set(id, "This draft changed. Read it again."));
    said.failed.forEach(({id, reason}) => S.told.set(id, `Not saved: ${reason}.`));
    if (said.gone.length) notify(said.gone.length === 1 ? "Already handled elsewhere." : `${said.gone.length} already handled elsewhere.`);
    said.warnings.forEach(notify);
  }
  draw();
  if (answer) load();
}
function notify(text) {
  S.notices.push(text);
  setTimeout(() => { S.notices.splice(S.notices.indexOf(text), 1); toasts(); }, UNDO_MS);
}
function toasts() {
  $("toasts").replaceChildren(...S.waiting.map(action => {
    const word = action.verb === "approve" ? "Approved" : "Discarded", count = action.items.length;
    return h("div", {class: "toast"}, action.sent ? "Saving…" : count > 1 ? `${word} ${count} drafts.` : `${word}.`,
      action.sent ? null : btn("Undo", () => undo(action), `undo ${action.items[0].id}`, "text"));
  }), ...S.notices.map(text => h("div", {class: "toast"}, text)));
}

function needsPanel(panel) {
  const items = needs(), drafts = items.filter(item => item.kind === "draft");
  const [shown, more] = limited("needs", items.filter(item => item.kind !== "draft"), MAX_ITEMS);
  return h("section", {id: "needs"}, h("h2", {}, items.length ? `Needs you (${items.length})` : "Needs you"),
    panel.state !== "ok" ? stateText(panel, "needs") : items.length ? [shown.map(needItem), more,
      drafts.length ? [h("h3", {}, `Drafts (${drafts.length})`), bulkBar(drafts), drafts.map(needItem)] : null] : h("p", {class: "muted"}, "Nothing needs you."));
}

function logLine(line, day) {
  return h("div", {class: "log"}, cut(`line ${day.date} ${line.key}`, "", line.new ? h("span", {class: "new"}, "New ") : null,
    noteLink(day.note, plain(line.what)), line.outcome ? h("span", {class: "muted"}, ` → ${plain(line.outcome)}`) : null, tag(line.account)));
}
function activityPanel(panel) {
  const heading = h("h2", {}, "Activity", panel.new_count ? h("span", {class: "new"}, ` ${panel.new_count} new since your last visit`) : null);
  if (panel.state !== "ok") return h("section", {id: "activity"}, heading, stateText(panel, "activity"));
  const total = panel.days.flatMap(day => day.projects).reduce((sum, group) => sum + group.lines.length, 0);
  const all = S.all.has("activity");
  let left = all ? Infinity : MAX_LINES;
  const days = [];
  for (const day of panel.days) {
    const groups = [];
    for (const group of day.projects) {
      if (left <= 0) break;
      const lines = group.lines.slice(0, left);
      left -= lines.length;
      groups.push(h("h3", {}, noteLink(group.note, group.name || "Other"),
        group.commits ? h("span", {class: "small muted"}, `, ${plural(group.commits, "commit")}`) : null), lines.map(line => logLine(line, day)));
    }
    if (groups.length) days.push(h("p", {class: "small muted day"}, dayName(day.date)), groups);
  }
  return h("section", {id: "activity"}, heading, panel.message ? h("p", {class: "bad"}, panel.message) : null,
    days.length ? days : h("p", {class: "muted"}, "No activity in the last 14 days."), !all && total > MAX_LINES ? showAll("activity", total) : null);
}

function fold(key, title, line, body) {
  return h("section", {id: key}, h("details", {open: S.open.has(key), ontoggle: event => { event.target.open ? S.open.add(key) : S.open.delete(key); fit(); }},
    h("summary", {"data-k": `fold ${key}`}, h("b", {}, title), h("span", {class: "muted"}, `  ${line}`)), h("div", {class: "small"}, body)));
}
const table = rows => h("table", {}, h("tbody", {}, rows.map(row => h("tr", {}, row.map(cell => h("td", {}, cell))))));
const foldState = panel => panel.state === "error" ? "Couldn't be read" : "Off";

function machineTrouble(machine) {
  const failed = Object.values(machine.accounts).reduce((sum, account) => sum + account.failed.length, 0);
  return {failed: `${machine.host}: ${plural(failed, "check")} failed`, silent: `${machine.host} is silent`,
    never: `${machine.host} has never reported`, unreadable: `${machine.host}: report can't be read`}[machine.state];
}
function healthLine(panel) {
  const trouble = panel.machines.map(machineTrouble).filter(Boolean), count = panel.machines.length;
  const fine = count === 1 ? "This machine is fine" : count === 2 ? "Both machines fine" : `All ${count} machines fine`;
  const line = trouble.length > 2 ? `${trouble.length} of ${count} machines need a look` : trouble.join(", ") || fine;
  return S.home.doctor_running ? `${line}, checking now` : line;
}
function machineRow(machine, pin) {
  const accounts = Object.entries(machine.accounts).map(([name, account]) => h("p", {}, `${name}: `,
    account.failed.length ? h("span", {class: "bad"}, `failed: ${account.failed.join(", ")}`) : "nothing failed",
    account.warned.length ? `; warnings: ${account.warned.join(", ")}` : "", `; reported ${moment(account.checked_at)}`));
  const version = machine.erudition && pin && machine.erudition !== pin ? `${machine.erudition}, expected ${pin}` : machine.erudition ?? "";
  const quiet = {silent: "Silent for over 7 days.", never: "Never reported.", unreadable: "Its report can't be read."}[machine.state];
  return [[h("b", {}, machine.host), machine.this_machine ? h("p", {class: "muted"}, "this machine") : null], [quiet, accounts], version];
}
function healthPanel(panel) {
  if (panel.state !== "ok") return fold("health", "Health", foldState(panel), stateText(panel, "health"));
  const problems = panel.problems.map(problem => h("p", {}, h("b", {}, `${problem.name}${problem.status === "fail" ? " failed" : ", warning"}`),
    tag(problem.account), `: ${problem.detail ?? ""}`, problem.fix ? [" → ", h("code", {}, problem.fix)] : null));
  return fold("health", "Health", healthLine(panel), [panel.message ? h("p", {class: "bad"}, panel.message) : null,
    table(panel.machines.map(machine => machineRow(machine, panel.pin))), problems,
    h("p", {class: "muted"}, panel.lint ? `Notes: ${plural(panel.lint.errors, "error")}, ${plural(panel.lint.warnings, "warning")}, checked ${ago(panel.lint.age_hours)}.` : "Notes haven't been checked on this machine.")]);
}
function accessPanel(panel) {
  if (panel.state !== "ok") return fold("access", "Access", foldState(panel), stateText(panel, "access"));
  const waiting = panel.pending_lines;
  const line = S.home.viewer ? plural(panel.in_force[0].zones.length, "zone")
    : `${plural(panel.in_force.length, "account")}, ${waiting.length ? `${plural(waiting.length, "change")} to approve` : "nothing to approve"}`;
  return fold("access", "Access", line, [
    table(panel.in_force.map(account => [h("b", {}, account.account), account.everything ? "everything"
      : account.zones.length ? account.zones.map(zone => h("p", {}, `${zone.zone}: ${zone.allow.join(", ")}`)) : "nothing"])),
    waiting.length ? [h("p", {}, h("b", {}, "Waiting for your approval")), waiting.map(line => h("p", {}, h("code", {}, line)))] : null]);
}
function projectsPanel(panel) {
  if (panel.state !== "ok") return h("section", {id: "projects"}, h("h2", {}, "Projects"), stateText(panel, "projects"));
  const [shown, more] = limited("projects", panel.projects, MAX_ITEMS);
  return h("section", {id: "projects"}, h("h2", {}, "Projects"), h("div", {class: "small"},
    shown.length ? table(shown.map(project => [h("b", {}, noteLink(project.note, project.name)), project.blocked ? "blocked" : project.status || "no status",
      project.next.length ? h("ul", {}, project.next.map(text => h("li", {}, plain(text)))) : "", `${project.open_count} open`])) : h("p", {class: "muted"}, "No projects yet.")), more);
}

/* --- drawing. What is opened, focused and scrolled to survives a redraw. --- */

function draw() {
  if (!S.home) return;
  const at = document.activeElement, key = S.focus ?? at?.dataset?.k, top = scrollY, home = S.home;
  const caret = S.focus ? null : [at?.selectionStart, at?.selectionEnd], count = needs().length;
  S.focus = null;
  $("app").replaceChildren(
    h("div", {class: "top"}, h("h1", {}, DAY.format(asDay(today()))), home.viewer ? h("b", {class: "viewer"}, `${home.viewer}'s view`) : null, h("span", {class: "small muted"}, `As of ${TIME.format(new Date(home.generated_at))}`),
      btn("Refresh", () => load(true), "refresh")),
    needsPanel(home.needs_you), activityPanel(home.activity), healthPanel(home.health), accessPanel(home.access), projectsPanel(home.projects));
  $("app").setAttribute("aria-busy", "false");
  document.title = count ? `(${count}) Erudition` : "Erudition";
  fit();
  toasts();
  const back = key && [...document.querySelectorAll("[data-k]")].find(el => el.dataset.k === key);
  if (back && back !== document.activeElement) {
    back.focus({preventScroll: true});
    if (back.type === "text" && caret?.[0] != null) back.setSelectionRange(...caret);
  }
  if (scrollY !== top) scrollTo(scrollX, top);
}
function setGone(gone) {
  S.gone = gone;
  $("gone").hidden = !gone;
  $("gone").textContent = "Erudition has stopped. Run `erudition ui` again."
    + (S.home ? ` This page is from ${TIME.format(new Date(S.home.generated_at))}.` : "");
}

/* --- the login. It belongs to this tab: the link's token buys a key that
   only this tab's storage holds. --- */

const linkToken = () => new URLSearchParams(location.hash.slice(1)).get("login");
function keptKey() {
  try { return sessionStorage.getItem("key"); } catch { return null; }
}
function keepKey(key) {
  S.key = key;
  try { sessionStorage.setItem("key", key); } catch { /* Blocked storage: the login lasts until a reload. */ }
}
async function start() {
  const token = linkToken();
  S.key ??= keptKey();
  if (token) {
    history.replaceState(null, "", "/");
    const answer = await ask("/api/login", {token});
    if (answer?.ok) keepKey((await answer.json()).key);
    else if (!answer) return;
  }
  if (!S.key) return loggedOut();
  ping();
  load();
}
const loggedOut = () => sayOnly("This tab isn't logged in. Run `erudition ui` again, or go back to the tab that is.");
function sayOnly(text) {
  S.home = null;
  $("app").replaceChildren(h("p", {}, text));
  $("app").setAttribute("aria-busy", "false");
  document.title = "Erudition";
}

/* --- the server --- */

async function ask(path, body, keepalive = false) {
  const login = path === "/api/login";
  if (!S.key && !login) return null;
  let answer;
  try {
    const headers = login ? {} : {"X-Erudition-Key": S.key};
    answer = await fetch(path, body === undefined ? {headers}
      : {method: "POST", headers: {...headers, "Content-Type": "application/json"}, body: JSON.stringify(body), keepalive});
  } catch {
    setGone(true);
    return null;
  }
  if (answer.status === 403 && !login) {
    const {reason} = await answer.json().catch(() => ({}));
    if (reason === "access") sayOnly("This account no longer has access.");
    else setGone(true);
    return null;
  }
  setGone(false);
  return answer;
}
async function load(refresh = false) {
  const turn = ++S.asked;
  const answer = await (refresh ? ask("/api/refresh", {}) : ask("/api/home"));
  if (!answer?.ok || turn < S.drawn) return;
  const home = await answer.json();
  if (turn < S.drawn) return;
  S.drawn = turn;
  S.home = home;
  draw();
  clearTimeout(S.doctorTimer);
  if (home.doctor_running) S.doctorTimer = setTimeout(load, DOCTOR_MS);
}
const ping = () => ask("/api/ping", {page: PAGE});

addEventListener("pageshow", event => { if (event.persisted) { ping(); load(); } });
addEventListener("hashchange", () => { if (linkToken()) start(); });
addEventListener("pagehide", () => { S.waiting.filter(action => !action.sent).forEach(action => send(action, true)); ask("/api/bye", {page: PAGE}, true); });
addEventListener("resize", fit);
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") load(); });
setInterval(ping, PING_MS);
start();
