/* Home: what waits, the story over all projects, and beside it the
   projects, threads, memories and the sync. Health and access fold below. */

import {S, address, draw, drawSoon} from "./state.js";
import {h, btn, title, card, muted, tag, table, fold, noteLink, stateText, showAll, limited, row, bad, failed} from "./dom.js";
import {plain, plural, dayName, longDay, time, moment, ago, percent, tokens} from "./format.js";
import {call} from "./server.js";
import {needsCard, needs} from "./drafts.js";
import {event} from "./story.js";
import {syncLine, watch} from "./sync.js";
import {notify} from "./toasts.js";
import * as memories from "./memories.js";
import * as look from "./look.js";

const MAX_LINES = 12, MAX_ITEMS = 8, MEMORIES = 3, DOCTOR_MS = 5_000;
const H = {asked: 0, drawn: 0, threads: null, threadsAsked: 0, threadsError: null, error: null, timer: 0};

function load(refresh) {
  loadHome(refresh === true);
  memories.load();
  loadThreads();
}
async function loadHome(refresh = false) {
  const turn = ++H.asked;
  const home = await call(refresh ? "/api/refresh" : "/api/home", refresh ? {} : undefined);
  if (turn < H.drawn) return;
  H.drawn = turn;
  H.error = home.error ?? null;
  if (!home.error) {
    S.home = home;
    watch(home.sync);
    clearTimeout(H.timer);
    if (home.doctor_running) H.timer = setTimeout(loadHome, DOCTOR_MS);
  }
  drawSoon();
}
async function loadThreads() {
  const turn = ++H.threadsAsked, said = await call("/api/threads", {});
  if (turn !== H.threadsAsked) return;
  H.threadsError = said.error ?? null;
  H.threads = said.threads ?? H.threads;
  drawSoon();
}

/* --- the story --- */

function storyPart(home) {
  const panel = home.activity, heading = h("h2", {class: "unseen"}, "Story");
  if (panel.state !== "ok") return h("section", {id: "story"}, h("h2", {}, "Story"), stateText(panel, "activity"));
  const today = home.generated_at.slice(0, 10), total = panel.days.flatMap(day => day.projects).reduce((sum, group) => sum + group.lines.length, 0);
  let left = S.all.has("activity") ? Infinity : MAX_LINES;
  const days = [];
  for (const day of panel.days) {
    const rows = [];
    for (const group of day.projects) {
      if (left <= 0) break;
      const lines = group.lines.slice(0, left);
      left -= lines.length;
      rows.push(...(lines.length ? lines : [null]).map((line, at) => entry(line, group, at === 0, at === lines.length - 1 || !line)));
    }
    if (rows.length) days.push(h("h3", {class: "day"}, noteLink(day.note, dayName(day.date, today))), h("ol", {class: day.projects.some(group => group.lines.some(hasTime)) ? "story" : "story untimed"}, rows));
  }
  return h("section", {id: "story"}, heading, panel.new_count ? h("p", {class: "new"}, `${panel.new_count} new since your last visit`) : null,
    panel.message ? bad(panel.message) : null, days.length ? days : h("p", {class: "muted"}, "Nothing in the last 14 days."),
    left <= 0 && total > MAX_LINES ? showAll("activity", total) : null);
}
const hasTime = line => line.at.includes("T");
/* One Log line. The project stands over the first of its lines, its commits under the last. */
function entry(line, group, first, last) {
  return event(line && hasTime(line) ? line.at.slice(11, 16) : "",
    first ? h("p", {class: "small muted"}, noteLink(group.note, group.name || "Other")) : null,
    line ? h("p", {class: "log"}, line.new ? h("span", {class: "new"}, "New ") : null, plain(line.what),
      line.outcome ? h("span", {class: "muted"}, ` → ${plain(line.outcome)}`) : null, tag(line.account)) : null,
    last && group.commits ? muted(plural(group.commits, "commit")) : null);
}

/* --- beside it --- */

function projectsCard(panel) {
  if (panel.state !== "ok") return card("projects", h("h2", {}, "Projects"), stateText(panel, "projects"));
  const [shown, more] = limited("projects", panel.projects, MAX_ITEMS);
  const state = project => project.blocked ? "blocked" : !["active", "building", ""].includes(project.status ?? "") ? project.status : `${project.next_count} next`;
  return card("projects", h("h2", {}, "Projects"), shown.length ? shown.map(project => row(noteLink(project.note, project.name), state(project)))
    : h("p", {class: "muted"}, "No projects yet."), more);
}
function threadsCard() {
  const [shown, more] = limited("threads", H.threads ?? [], MAX_ITEMS);
  return card("threads", h("h2", {}, "Recent threads"), H.threadsError ? bad(`This part couldn't be read: ${H.threadsError}.`) : null,
    shown.map(one => row([one.thread ? h("a", {href: address("thread", one.thread === S.thread ? "" : one.thread), "data-k": `thread ${one.thread}`}, one.title || "Untitled") : one.title || "Untitled", tag(one.account)],
      one.share == null ? `${tokens(one.tokens)} tokens` : `${percent(one.share)} full`)), more,
    H.threads?.length || H.threadsError ? null : muted(H.threads ? "Nothing yet. Threads with Claude Code show here." : "Loading"));
}
function memoriesCard() {
  const newest = memories.newest(MEMORIES);
  return card("memories", h("h2", {}, "What agents remember"), memories.problem() ? bad(`This part couldn't be read: ${memories.problem()}.`) : null,
    newest?.map(memory => h("p", {}, h("a", {href: address("memories", "", {open: memory.id}), "data-k": `memory ${memory.id}`}, memory.title))),
    newest?.length ? h("p", {}, h("a", {href: address("memories"), "data-k": "all memories"}, `See all ${memories.total()}`))
      : memories.problem() ? null : muted(newest ? "Nothing yet." : "Loading"));
}

/* --- below it --- */

const below = (key, name, line, body) => h("section", {id: key}, fold(key, [h("b", {}, name), h("span", {class: "muted"}, ` ${line}`)], h("div", {class: "small"}, body)));
const foldState = panel => panel.state === "error" ? "Couldn't be read" : "Off";

function machineTrouble(machine) {
  const count = Object.values(machine.accounts).reduce((sum, account) => sum + account.failed.length, 0);
  return {failed: `${machine.host}: ${plural(count, "check")} failed`, silent: `${machine.host} is silent`,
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
  if (panel.state !== "ok") return below("health", "Health", foldState(panel), stateText(panel, "health"));
  const problems = panel.problems.map(problem => h("p", {}, h("b", {}, `${problem.name}${problem.status === "fail" ? " failed" : ", warning"}`),
    tag(problem.account), `: ${problem.detail ?? ""}`, problem.fix ? [" → ", h("code", {}, problem.fix)] : null));
  return below("health", "Health", healthLine(panel), [panel.message ? h("p", {class: "bad"}, panel.message) : null,
    table(panel.machines.map(machine => machineRow(machine, panel.pin))), problems,
    h("p", {class: "muted"}, panel.lint ? `Notes: ${plural(panel.lint.errors, "error")}, ${plural(panel.lint.warnings, "warning")}, checked ${ago(panel.lint.age_hours)}.` : "Notes haven't been checked on this machine.")]);
}
function accessPanel(panel) {
  if (panel.state !== "ok") return below("access", "Access", foldState(panel), stateText(panel, "access"));
  const waiting = panel.pending_lines;
  const line = S.home.viewer ? plural(panel.in_force[0].zones.length, "zone")
    : `${plural(panel.in_force.length, "account")}, ${waiting.length ? `${plural(waiting.length, "change")} to approve` : "nothing to approve"}`;
  return below("access", "Access", line, [
    table(panel.in_force.map(account => [h("b", {}, account.account), account.everything ? "everything"
      : account.zones.length ? account.zones.map(zone => h("p", {}, `${zone.zone}: ${zone.allow.join(", ")}`)) : "nothing"])),
    waiting.length ? [h("p", {}, h("b", {}, "Waiting for your approval")), waiting.map(line => h("p", {}, h("code", {}, line)))] : null]);
}
function settings(home) {
  const box = h("input", {type: "checkbox", "data-k": "open in threads", onchange: async event => {
    const said = await call("/api/settings", {open_in_threads: event.target.checked});
    if (said.settings) S.home.settings = said.settings;
    else notify(`Not saved: ${said.error}.`);
    draw();
  }});
  box.checked = home.settings.open_in_threads;
  const {counts} = home;
  return h("footer", {}, h("label", {}, box, " Open this page in every new thread"),
    counts ? muted(`Last 7 days: opened ${counts.open === 0 ? "never" : plural(counts.open, "time")}, ${plural(counts.search, "search").replace(/searchs$/, "searches")}, ${plural(counts.obsidian, "note")} opened in Obsidian.`) : null);
}

/* Theme, light or dark, and accent. A change shows as soon as the server has
   the palette, and is kept for the account. */
function appearance() {
  const shown = S.look, set = S.settings;
  if (!shown) return null;
  const save = changes => look.change(changes, error => {
    if (!error) return drawSoon();
    notify(`Not saved: ${error}.`);
    draw();
  });
  const choice = (group, value, label, checked, onchange, ...before) => h("label", {class: "choice"},
    h("input", {type: "radio", name: group, value, checked, "data-k": `${group} ${value}`, onchange}), ...before, h("span", {}, label));
  const accent = set.accent || shown.default_accent;
  const own = !set.accent;
  return h("section", {id: "appearance", "aria-labelledby": "appearance-title"},
    h("h2", {id: "appearance-title"}, "Appearance"),
    h("fieldset", {}, h("legend", {class: "small muted"}, "Theme"), h("div", {class: "choices themes"},
      shown.themes.map(theme => choice("theme", theme.id, theme.name, shown.theme === theme.id, () => save({theme: theme.id}),
        painted(h("span", {class: "preview", "aria-hidden": "true"}, h("span", {}), h("span", {}), h("i", {})), theme.swatch))))),
    h("fieldset", {}, h("legend", {class: "small muted"}, "Light or dark"), h("div", {class: "choices segmented"},
      [["system", "System"], ["light", "Light"], ["dark", "Dark"]].map(([value, label]) =>
        choice("appearance", value, label, set.appearance === value, () => save({appearance: value}))))),
    h("fieldset", {}, h("legend", {class: "small muted"}, "Accent"), h("div", {class: "choices accents"},
      choice("accent", "", "Theme's own", own, () => save({accent: ""}), painted(h("span", {class: "dot", "aria-hidden": "true"}), [shown.default_accent])),
      Object.entries(shown.accents).map(([name, colour]) => choice("accent", colour, name, !own && set.accent === colour,
        () => save({accent: colour}), painted(h("span", {class: "dot", "aria-hidden": "true"}), [colour]))),
      h("label", {class: "choice"}, h("input", {type: "color", value: accent, "data-k": "accent picker", "aria-label": "Any accent colour",
        oninput: event => save({accent: event.target.value})}), h("span", {}, "Any colour")))),
    shown.notes.length ? muted(`This theme: ${shown.notes.join("; ")}.`) : null,
    shown.refused.length ? muted(`Not used: ${shown.refused.map(r => `${r.id.replace(/^vault\//, "")} (${r.reason})`).join("; ")}.`) : null);
}
/* Colours go in through the style object: the page's policy refuses style attributes. */
function painted(el, colours) {
  const parts = el.children.length ? [...el.children] : [el];
  parts.forEach((part, i) => { part.style.background = colours[Math.min(i, colours.length - 1)]; });
  return el;
}

function view() {
  const home = S.home;
  if (!home) return H.error ? [title("Today"), failed("Home couldn't be loaded.", `${H.error}.`, load)] : [title("Today"), muted("Loading")];
  const today = home.generated_at.slice(0, 10);
  return [h("div", {class: "columns"},
    h("div", {class: "main"}, h("div", {class: "top"}, title("Today"), h("span", {class: "small muted"}, longDay(today)),
      home.viewer ? h("b", {class: "viewer"}, `${home.viewer}'s view`) : null,
      h("span", {class: "small muted asof"}, `As of ${time(home.generated_at)} `, btn("Refresh", () => load(true), "refresh", "text"))),
      H.error ? bad(`Not up to date: ${H.error}.`) : null, needsCard(home), storyPart(home)),
    h("div", {class: "side"}, projectsCard(home.projects), threadsCard(), memoriesCard(), h("section", {id: "sync", "aria-label": "Sync"}, syncLine(home.sync)))),
    healthPanel(home.health), accessPanel(home.access), appearance(), settings(home)];
}
export default {
  load, view, enter: () => load(), ready: () => !!(S.home || H.error),
  title: () => { const count = S.home ? needs(S.home).length : 0; return count ? `(${count}) Erudition` : "Erudition"; },
};
