/* Home (D5): the header band with the day and four counts; Working now,
   the fullest thread as the panel and the others as cards, those of a T3
   Code group in one (groups.js); Waiting on you under it; Today's Log lines beside them, under them below 820 px of
   room. It reads `/api/home` (its own load records a visit) and
   `/api/active`, and each part that couldn't be read says why in its
   place while the others stand. */

import {S, address, drawSoon, holds} from "./state.js";
import {h, btn, muted, bad, stateText, tag} from "./dom.js";
import {longDay, dayOf, asDay, time, percent, plain, plural, t3Link, tokens as size} from "./format.js";
import {isOutdated, read} from "./server.js";
import {loading} from "./live.js";
import {bar, legend, ridge, whereLine} from "./ridge.js";
import {asOf, foldOthers, loneIn, threadCards} from "./groups.js";
import {compactControl, isWritten, seen, unsent} from "./compact.js";
import {waitingPart, total, asked, openInT3} from "./waiting.js";
import {syncLine, watch} from "./sync.js";
import {heard, homeDoc, homeFailed, refresh as poll} from "./rail.js";

const DOCTOR_MS = 5_000, YESTERDAY_LINES = 3;
const H = {error: null, timer: 0, active: null, activeDoc: null, askedAt: 0, activeError: null, panel: null, isMyDoctor: false};
holds({runs: () => H.isMyDoctor});

function load(refresh) {
  loadHome(refresh === true);
  loadActive();
}
/* When a newer poll was answered before the first load, Home draws from that. */
async function loadHome(refresh = false, limit = undefined) {
  const said = await loading("home", read(refresh ? "/api/refresh" : "/api/home", refresh ? {} : undefined, limit));
  const home = said ?? (S.home ? null : homeDoc());
  if (!home) return;
  H.error = home.error ?? null;
  if (!home.error) {
    S.home = home;
    H.isMyDoctor ||= refresh;
    heard(home);
    watch(home.sync);
    clearTimeout(H.timer);
    if (home.doctor_running) H.timer = setTimeout(loadHome, DOCTOR_MS);
  }
  drawSoon();
}
/* What fails here leaves the rows drawn before, marked as not up to date. */
async function loadActive(limit = undefined) {
  const at = asOf();
  const said = await loading("active", read("/api/active", {}, limit));
  if (!said) return;
  H.activeError = said.error ?? null;
  if (!said.error) {
    [H.active, H.activeDoc, H.askedAt] = [said.threads ?? [], said, at];
    H.active.forEach(row => seen(row.thread, row.compactions));
  }
  drawSoon();
}
/* What changes comes with the rail's poll. That records no visit, so Home
   draws first from its own load, and asks for that again when it failed. */
const follows = () => [
  {name: "home", held: () => S.home, load: limit => S.home ? poll(false, limit) : loadHome(false, limit), lost() {}},
  {name: "active", held: () => H.activeDoc, load: loadActive, lost() {}},
];
addEventListener("home-changed", () => {
  H.isMyDoctor &&= !!homeDoc()?.doctor_running;
  if (S.route.name !== "home" || !S.home) return;
  [S.home, H.error] = [homeDoc(), homeFailed()];
  drawSoon();
});

/* --- Working now --- */

const grouped = () => H.activeDoc?.grouped ?? [];
const STATES = {working: ["ok", () => "Working"], waiting: ["accent", () => "Waiting on your answer"], gone: ["quiet", () => "Not running any more"]};
function stateLine(row) {
  const [dot, words] = STATES[row.state] ?? ["quiet", () => row.since ? `Idle since ${time(row.since)}` : "Idle"];
  return h("p", {class: "state mono muted"}, h("span", {class: `dot ${dot}`, "aria-hidden": "true"}), words());
}
function compactsLine(row) {
  if (!row.compacts_at) return "Where it compacts by itself isn't known yet.";
  const turns = row.turns_left?.turns;
  return `Compacts by itself at ${size(row.compacts_at)}${turns ? `, in about ${plural(turns, "turn")}` : ""}.`;
}
/* The panel shows the fullest thread. What a person types there and the
   button they stand on are for the thread they see, so it keeps that one
   while its text isn't sent or the focus is in it, also when the thread is
   off the list: then as it was last, but without its project and its chart,
   which names notes, once the account may see something else. */
function onPanel() {
  const rows = H.active ?? [], had = H.panel, stays = had && (isWritten(had.thread) || isOnPanel());
  const gone = () => ({...had, state: "gone", ...(isOutdated() ? {project: null, ridge: null} : {})});
  H.panel = stays ? rows.find(row => row.thread === had.thread) ?? gone() : rows[0] ?? null;
  return H.panel;
}
const isOnPanel = () => !!document.activeElement?.closest("#working .feature");
const isFullest = row => row.thread === H.active?.[0]?.thread;
document.addEventListener("focusout", () => setTimeout(() => { if (S.route.name === "home" && H.panel && !isFullest(H.panel) && !isOnPanel()) drawSoon(); }));

/* The view's one panel. When its thread waits on an answer it shows the
   question and its button, and Waiting on you leaves it out. */
function feature(row, question) {
  const of = row.tokens == null ? null : row.compacts_at ? `${size(row.tokens)} of ${size(row.compacts_at)}` : `${size(row.tokens)} tokens`;
  const reserve = row.reserve > 0 ? row.reserve : 0;
  const name = row.title || "Untitled", group = loneIn(grouped(), row.thread), where = whereLine(row, group);
  return h("article", {class: "feature thread-card on-panel", "aria-label": isFullest(row) ? `The fullest thread: ${name}` : name},
    group ? where : null,
    h("div", {class: "top"},
      h("div", {class: "lead"}, group ? null : where,
        h("h3", {class: "card-title"}, h("a", {href: address("thread", row.thread), "data-k": `card ${row.thread}`}, row.title || "Untitled")),
        row.share == null ? h("p", {class: "small muted"}, "Size not known yet")
          : h("p", {class: row.near ? "numeral big accent" : "numeral big"}, percent(row.share)),
        of ? h("p", {class: "mono muted"}, of) : null),
      row.ridge?.points?.length ? ridge(row.ridge.points, row.ridge.marks, row.compacts_at, {ground: "panel", interactive: true}) : null),
    h("div", {class: "filled-by"}, bar(row.groups, row.reserve, {ground: "panel", tokens: row.tokens, total: row.compacts_at ? row.compacts_at + reserve : null}),
      legend("panel")),
    question ? h("div", {class: "asks"}, h("p", {class: "card-title"}, asked(question)), openInT3({...question, link: t3Link(question.link) ?? row.link}, true))
      : row.state === "waiting" ? h("div", {class: "asks"}, h("p", {}, `${row.title || "This thread"} is waiting on your answer`), openInT3({thread: row.thread, link: row.link}, true)) : null,
    h("div", {class: "foot"}, h("div", {class: "compacts"}, h("p", {class: "muted"}, compactsLine(row)), stateLine(row)),
      h("div", {class: "acts"}, row.compact ? compactControl({thread: row.thread, compactions: row.compactions}, row.frees?.tokens ?? null) : unsent(row.thread),
        h("a", {class: "button", href: address("thread", row.thread), "data-k": `open ${row.thread}`}, "Open thread"))));
}
function nothingRunning(hours) {
  return `Nothing is running. Threads show here while they work${hours > 0 ? ` and for ${plural(hours, "hour")} after` : ""}.`;
}
function working(home, panel) {
  const rows = H.active, loading = !rows && !H.activeError, others = threadCards(rows ?? [], grouped(), H.askedAt, panel?.thread);
  const question = panel?.state === "waiting" ? questionOf(home, panel.thread) : null;
  const trouble = H.activeError ? bad(rows ? `Not up to date: ${H.activeError}.` : `Threads couldn't be read: ${H.activeError}.`) : null;
  return h("section", {id: "working", class: "working", "aria-labelledby": "working-title", "aria-busy": loading ? "true" : null},
    h("div", {class: "head"}, h("h2", {id: "working-title", class: "section-label"}, "Working now"), h("span", {class: "mono muted"}, "Fullest first")),
    trouble, loading ? skeletonPanel() : panel ? [feature(panel, question),
      others.length ? h("div", {class: "cards"}, others) : null]
      : rows ? h("p", {class: "muted"}, nothingRunning(home?.settings?.idle_hours ?? 2)) : null);
}
const questionOf = (home, thread) => (home?.waiting?.items ?? []).find(item => item.kind === "question" && item.thread === thread) ?? null;
function skeletonPanel() {
  return h("article", {class: "feature thread-card on-panel loading", "aria-hidden": "true"},
    h("div", {class: "top"}, h("div", {class: "lead"}, h("i", {class: "skeleton short"}), h("i", {class: "skeleton"}), h("i", {class: "skeleton big"}),
      h("i", {class: "skeleton short"})), h("i", {class: "skeleton plot"})),
    h("i", {class: "skeleton"}), h("i", {class: "skeleton half"}));
}

/* --- Today --- */

const hasTime = line => line.at.includes("T");
/* A day's lines, newest first: by their time where they have one, else in
   the order the server gives (each project's newest first). */
function linesOf(activity, date) {
  const day = activity.days.find(one => one.date === date);
  if (!day) return [];
  const all = day.projects.flatMap(group => group.lines.map(line => ({line, group})));
  const at = one => hasTime(one.line) ? one.line.at.slice(11, 16) : "";
  return all.map((one, order) => ({...one, order})).sort((a, b) => at(b).localeCompare(at(a)) || a.order - b.order);
}
function dayBefore(date) {
  const day = asDay(date);
  day.setDate(day.getDate() - 1);
  return dayOf(day);
}
function timeline(lines) {
  return h("ol", {class: lines.some(one => hasTime(one.line)) ? "timeline" : "timeline untimed"}, lines.map(({line, group}) => {
    const path = group.note?.path;
    return h("li", {}, h("span", {class: "at mono muted"}, hasTime(line) ? line.at.slice(11, 16) : ""),
      h("div", {}, h("p", {}, plain(line.what), line.outcome ? h("span", {class: "muted"}, ` \u2192 ${plain(line.outcome)}`) : null, tag(line.account)),
        h("p", {class: "small muted"}, path ? h("a", {href: address("project", path), "data-k": `today project ${path} ${line.key}`}, group.name || "Other") : group.name || "Other")));
  }));
}
function today(home) {
  const head = h("div", {class: "head"}, h("h2", {id: "today-title", class: "section-label"}, "Today"),
    h("a", {class: "mono muted", href: address("log"), "data-k": "whole log"}, "Whole log"));
  const part = (...body) => h("section", {id: "today", class: "today", "aria-labelledby": "today-title", "aria-busy": home || H.error ? null : "true"}, head, body);
  if (!home) return part(H.error ? bad(`This part couldn't be read: ${H.error}.`)
    : h("ol", {class: "timeline untimed", "aria-hidden": "true"}, [1, 2, 3, 4, 5, 6].map(() => h("li", {}, h("div", {}, h("i", {class: "skeleton"}), h("i", {class: "skeleton short"}))))));
  if (home.activity?.state !== "ok") return part(stateText(home.activity ?? {state: "error", message: null}, "activity"));
  const date = home.day, lines = linesOf(home.activity, date);
  if (lines.length) return part(timeline(lines.slice(0, home.settings?.today_lines ?? 12)));
  const before = linesOf(home.activity, dayBefore(date)).slice(0, YESTERDAY_LINES);
  return part(muted("Nothing in the Log today."), before.length ? [h("h3", {class: "day"}, "Yesterday"), timeline(before)] : null);
}

/* --- the foot: how fresh it is, and the sync --- */

function foot(home) {
  return h("footer", {class: "home-foot"},
    home ? h("p", {class: "small muted"}, `As of ${time(home.generated_at)} `, btn("Refresh", () => load(true), "refresh", "text")) : null,
    H.error ? h("div", {class: "acts"}, bad(home ? `Not up to date: ${H.error}.` : `Home couldn't be loaded: ${H.error}.`), btn("Try again", () => load(true), "again")) : null,
    home ? h("section", {id: "sync", "aria-label": "Sync"}, syncLine(home.sync)) : null,
    home?.counts ? h("p", {class: "small muted"}, usage(home.counts)) : null);
}
const usage = counts => `Last 7 days: opened ${counts.open === 0 ? "never" : plural(counts.open, "time")}, `
  + `${plural(counts.search, "search").replace(/searchs$/, "searches")}, ${plural(counts.obsidian, "note")} opened in Obsidian.`;

/* --- the band --- */

const known = value => value == null ? "\u2013" : value;
function band() {
  const home = S.home, rail = home?.rail && home.rail.state !== "error" ? home.rail : null;
  const waiting = total(home);
  const open = Array.isArray(rail?.projects) ? rail.projects.reduce((sum, project) => sum + Math.max(0, (project.total ?? 0) - (project.done ?? 0)), 0) : null;
  return {place: "Home", name: longDay(home?.day ?? dayOf(new Date())), counts: [
    {label: "Working", said: "Threads working", value: known(H.active ? H.active.filter(row => row.state === "working").length : null)},
    {label: "Waiting", said: "Waiting on you", value: known(waiting), accent: waiting > 0},
    {label: "Open", said: "Objectives open", value: known(open)},
    {label: "Logged", said: "Log lines today", value: known(rail?.counts?.log_today)},
  ]};
}

function view() {
  const home = S.home, panel = onPanel();
  const skip = panel?.state === "waiting" ? panel.thread : null;
  const panelFilled = !!skip && !!(t3Link(questionOf(home, skip)?.link) || t3Link(panel.link));
  const loading = !home && !H.error || !H.active && !H.activeError;
  return [loading ? h("p", {class: "unseen", role: "status"}, "Loading") : null,
    h("div", {class: "home"}, h("div", {class: "home-grid"}, working(home, panel), waitingPart(home, H.error, skip, !panelFilled), today(home))), foot(home)];
}
export default {
  load, follows, view, band,
  enter() {
    foldOthers();
    load();
  },
  ready: () => !!(S.home || H.error) && !!(H.active || H.activeError),
  title: () => "",
};
