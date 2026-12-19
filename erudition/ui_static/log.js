/* The story over all projects: the Log lines of the last 14 days, by day
   and project. Home shows it beside its projects; the `log` route shows it
   alone. v17/10 makes it the whole log. */

import {S, drawSoon} from "./state.js";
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
function entry(line, group, first, last) {
  return event(line && hasTime(line) ? line.at.slice(11, 16) : "",
    first ? h("p", {class: "small muted"}, noteLink(group.note, group.name || "Other")) : null,
    line ? h("p", {class: "log"}, line.new ? h("span", {class: "new"}, "New ") : null, plain(line.what),
      line.outcome ? h("span", {class: "muted"}, ` → ${plain(line.outcome)}`) : null, tag(line.account)) : null,
    last && group.commits ? muted(plural(group.commits, "commit")) : null);
}

/* --- the route --- */

export const load = () => refresh(true);
export function view(el) {
  const home = homeDoc();
  el.append(...[home ? storyPart(home) : homeFailed() ? failed("The log couldn't be loaded.", `${homeFailed()}.`, load) : muted("Loading")].flat(Infinity));
}
export const ready = () => !!(homeDoc() || homeFailed());
export const title = () => "Log";
addEventListener("home-changed", () => { if (S.route.name === "log") drawSoon(); });
