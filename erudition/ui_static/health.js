/* Health: each machine's doctor report and the notes' lint, folded under
   one line. Home shows it below its columns; the `health` route shows it
   alone. v17/10 redraws it (F5, F11). */

import {S, drawSoon} from "./state.js";
import {h, muted, table, fold, stateText, tag, failed} from "./dom.js";
import {plural, moment, ago} from "./format.js";
import {homeDoc, homeFailed, refresh} from "./rail.js";

export const below = (key, name, line, body) => h("section", {id: key}, fold(key, [h("b", {}, name), h("span", {class: "muted"}, ` ${line}`)], h("div", {class: "small"}, body)));
export const foldState = panel => panel.state === "error" ? "Couldn't be read" : "Off";

function machineTrouble(machine) {
  const count = Object.values(machine.accounts).reduce((sum, account) => sum + account.failed.length, 0);
  return {failed: `${machine.host}: ${plural(count, "check")} failed`, silent: `${machine.host} is silent`,
    never: `${machine.host} has never reported`, unreadable: `${machine.host}: report can't be read`}[machine.state];
}
function healthLine(panel, running) {
  const trouble = panel.machines.map(machineTrouble).filter(Boolean), count = panel.machines.length;
  const fine = count === 1 ? "This machine is fine" : count === 2 ? "Both machines fine" : `All ${count} machines fine`;
  const line = trouble.length > 2 ? `${trouble.length} of ${count} machines need a look` : trouble.join(", ") || fine;
  return running ? `${line}, checking now` : line;
}
function machineRow(machine, pin) {
  const accounts = Object.entries(machine.accounts).map(([name, account]) => h("p", {}, `${name}: `,
    account.failed.length ? h("span", {class: "bad"}, `failed: ${account.failed.join(", ")}`) : "nothing failed",
    account.warned.length ? `; warnings: ${account.warned.join(", ")}` : "", `; reported ${moment(account.checked_at)}`));
  const version = machine.erudition && pin && machine.erudition !== pin ? `${machine.erudition}, expected ${pin}` : machine.erudition ?? "";
  const quiet = {silent: "Silent for over 7 days.", never: "Never reported.", unreadable: "Its report can't be read."}[machine.state];
  return [[h("b", {}, machine.host), machine.this_machine ? h("p", {class: "muted"}, "this machine") : null], [quiet, accounts], version];
}
export function healthPanel(panel, running) {
  if (panel.state !== "ok") return below("health", "Health", foldState(panel), stateText(panel, "health"));
  const problems = panel.problems.map(problem => h("p", {}, h("b", {}, `${problem.name}${problem.status === "fail" ? " failed" : ", warning"}`),
    tag(problem.account), `: ${problem.detail ?? ""}`, problem.fix ? [" → ", h("code", {}, problem.fix)] : null));
  return below("health", "Health", healthLine(panel, running), [panel.message ? h("p", {class: "bad"}, panel.message) : null,
    table(panel.machines.map(machine => machineRow(machine, panel.pin))), problems,
    h("p", {class: "muted"}, panel.lint ? `Notes: ${plural(panel.lint.errors, "error")}, ${plural(panel.lint.warnings, "warning")}, checked ${ago(panel.lint.age_hours)}.` : "Notes haven't been checked on this machine.")]);
}

/* --- the route --- */

export async function load() {
  S.open.add("health");
  await refresh();
}
export function view(el) {
  const home = homeDoc();
  el.append(...[home?.health ? healthPanel(home.health, home.doctor_running)
    : homeFailed() ? failed("Health couldn't be loaded.", `${homeFailed()}.`, load) : muted("Loading")].flat(Infinity).filter(Boolean));
}
export const ready = () => !!(homeDoc() || homeFailed());
export const title = () => "Health";
addEventListener("home-changed", () => { if (S.route.name === "health") drawSoon(); });
