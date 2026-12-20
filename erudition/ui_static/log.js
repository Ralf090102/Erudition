/* The story over all projects: the Log lines of the last 14 days, by day
   and project. Home shows it beside its projects, cut to its newest lines;
   the `log` route shows every line, and with `day` and `find` in its
   address opens at that day with the words marked (a search's Log line). */

import {S, address, drawSoon} from "./state.js";
import {h, noteLink, stateText, showAll, muted, bad, tag, failed} from "./dom.js";
import {plain, plural, dayName} from "./format.js";
import {event} from "./story.js";
import {homeDoc, homeFailed, refresh} from "./rail.js";

const MAX_LINES = 12;

export function storyPart(home) {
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
function entry(line, group, first, last, words = null) {
  return event(line && hasTime(line) ? line.at.slice(11, 16) : "",
    first ? h("p", {class: "small muted"}, noteLink(group.note, group.name || "Other")) : null,
    line ? h("p", {class: "log"}, line.new ? h("span", {class: "new"}, "New ") : null, marked(plain(line.what), words),
      line.outcome ? h("span", {class: "muted"}, " → ", marked(plain(line.outcome), words)) : null, tag(line.account)) : null,
    last && group.commits ? muted(plural(group.commits, "commit")) : null);
}
const escaped = word => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
/* `text` with each of `words` marked where a word starts with it. */
function marked(text, words) {
  if (!words?.length) return text;
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}])(?:${words.map(escaped).join("|")})`, "giu"), parts = [];
  let at = 0;
  for (const hit of text.matchAll(pattern)) {
    parts.push(text.slice(at, hit.index), h("mark", {}, hit[0]));
    at = hit.index + hit[0].length;
  }
  return [...parts, text.slice(at)];
}

/* --- the route: every line of the last 14 days --- */

const L = {landed: null};
const asked = () => S.route.params.get("find")?.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? null;
function wholeLog(home) {
  const panel = home.activity;
  if (panel.state !== "ok") return h("section", {id: "log"}, stateText(panel, "activity"));
  const today = home.generated_at.slice(0, 10), wanted = S.route.params.get("day"), words = asked();
  const days = panel.days.map(day => {
    const rows = day.projects.flatMap(group => (group.lines.length ? group.lines : [null])
      .map((line, at, lines) => entry(line, group, at === 0, at === lines.length - 1 || !line, day.date === wanted ? words : null)));
    const timed = day.projects.some(group => group.lines.some(hasTime));
    return h("section", {class: "log-day", id: `day-${day.date}`}, h("h2", {class: "day mono muted"}, noteLink(day.note, dayName(day.date, today))),
      h("ol", {class: timed ? "story" : "story untimed"}, rows));
  });
  if (wanted && L.landed !== S.entry?.id && panel.days.some(day => day.date === wanted)) {
    L.landed = S.entry?.id;
    setTimeout(() => document.getElementById(`day-${wanted}`)?.scrollIntoView());
  }
  return h("section", {id: "log"}, panel.message ? bad(panel.message) : null, days.length ? days : h("p", {class: "muted"}, "Nothing in the last 14 days."));
}
const lineCount = home => home.activity.state === "ok" ? home.activity.days.flatMap(day => day.projects).reduce((sum, group) => sum + group.lines.length, 0) : null;

export const load = () => refresh(true);
export function view(el) {
  const home = homeDoc();
  el.append(...[home ? wholeLog(home) : homeFailed() ? failed("The log couldn't be loaded.", `${homeFailed()}.`, load) : muted("Loading")].flat(Infinity));
}
export function band() {
  const home = homeDoc(), lines = home && lineCount(home);
  return {back: [["Home", address("home")]], name: "Log", counts: lines === null || lines === undefined ? [] : [
    {label: "Lines, 14 days", value: lines}, {label: "Days", value: home.activity.days.length}]};
}
export const ready = () => !!(homeDoc() || homeFailed());
export const title = () => "Log";
addEventListener("home-changed", () => { if (S.route.name === "log") drawSoon(); });
