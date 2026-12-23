/* Health: each machine's doctor report and the notes' lint, folded under
   one line. Home shows it below its columns; the `health` route shows it
   open, under its summary. */

import {S, address, drawSoon} from "./state.js";
import {h, muted, table, fold, stateText, tag, failed, copyButton} from "./dom.js";
import {plural, moment, ago} from "./format.js";
import {homeDoc, homeFailed, refresh} from "./rail.js";

/* `open` is the key the fold's state is kept under: Home's, by default,
   and the route's own, so a visit to one leaves the other as it was. */
export const below = (key, name, line, body, open = key) => h("section", {id: key}, fold(open, [h("b", {}, name), h("span", {class: "muted"}, ` ${line}`)], h("div", {class: "small"}, body)));
export const foldState = panel => panel.state === "error" ? "Couldn't be read" : "Off";

function machineTrouble(machine) {
  const count = Object.values(machine.accounts).reduce((sum, account) => sum + account.failed.length, 0);
  return {failed: `${machine.host}: ${plural(count, "check")} failed`, silent: `${machine.host} is silent`,
    never: `${machine.host} has never reported`, unreadable: `${machine.host}: report can't be read`}[machine.state];
}
/* The notes' errors come first, then their warnings, then the machines,
   so the line never says "fine" over counts that aren't (F5). */
function healthLine(panel, running) {
  const trouble = panel.machines.map(machineTrouble).filter(Boolean), count = panel.machines.length, lint = panel.lint;
  const fine = count === 1 ? "This machine is fine" : count === 2 ? "Both machines fine" : `All ${count} machines fine`;
  const machines = trouble.length > 2 ? `${trouble.length} of ${count} machines need a look` : trouble.join(", ") || fine;
  const notes = lint && (lint.errors || lint.warnings) ? `${[lint.errors ? plural(lint.errors, "error") : null, lint.warnings ? plural(lint.warnings, "warning") : null]
    .filter(Boolean).join(" and ")} in notes` : null;
  const line = notes ? `${notes}; ${machines.charAt(0).toLowerCase()}${machines.slice(1)}` : machines;
  return running ? `${line}, checking now` : line;
}
/* As `pins.older` has it: what isn't `1.2.3`, such as a build of one's own,
   is older than each that is. */
const VERSION = /^(\d+)\.(\d+)\.(\d+)$/;
function isOlder(version, than) {
  const [a, b] = [VERSION.exec(version ?? ""), VERSION.exec(than ?? "")];
  if (!a || !b) return !a && Boolean(b);
  for (const at of [1, 2, 3]) if (Number(a[at]) !== Number(b[at])) return Number(a[at]) < Number(b[at]);
  return false;
}
function versionOf(machine, panel) {
  if (!machine.erudition) return "";
  const pin = isOlder(machine.erudition, panel.pin) ? `, expected ${panel.pin}` : "";
  return isOlder(machine.erudition, panel.installed)
    ? [`${machine.erudition}${pin}`, h("span", {class: "older"}, ` · older than this one (${panel.installed})`)] : `${machine.erudition}${pin}`;
}
function machineRow(machine, panel) {
  const accounts = Object.entries(machine.accounts).map(([name, account]) => h("p", {}, `${name}: `,
    account.failed.length ? h("span", {class: "bad"}, `failed: ${account.failed.join(", ")}`) : "nothing failed",
    account.warned.length ? `; warnings: ${account.warned.join(", ")}` : "", `; reported ${moment(account.checked_at)}`));
  const quiet = {silent: "Silent for over 7 days.", never: "Never reported.", unreadable: "Its report can't be read."}[machine.state];
  return [[h("b", {}, machine.host), machine.this_machine ? h("p", {class: "muted"}, "this machine") : null], [quiet, accounts], versionOf(machine, panel)];
}
/* Text with its `code` drawn as code; a command among it can be copied (F11). */
const COMMAND = /^(erudition|git|brew|uv|uvx|pip|pipx|claude|t3|npm|winget|apt|sudo)\b/;
function withCode(text, key) {
  return text.split(/(`[^`]+`)/).map((part, at) => {
    if (!/^`[^`]+`$/.test(part)) return part;
    const code = part.slice(1, -1);
    return COMMAND.test(code) ? command(code, `${key} ${at}`) : h("code", {}, code);
  });
}
/* Only the personal account runs these: a work account is shown them as
   code, without Copy, so none is pasted into its own sessions. */
const isPersonal = () => homeDoc()?.rail?.account ? homeDoc().rail.account.reads === null : false;
const command = (text, key) => h("span", {class: "run"}, h("code", {class: "command"}, text), isPersonal() ? [" ", copyButton(text, `copy ${key}`)] : null);
/* A fix may say a few words before its command ("install it: brew install git"): only the command is code. */
function fixOf(fix, key) {
  const said = /^([^:`]{1,40}:\s*)(.+)$/.exec(fix);
  return said && COMMAND.test(said[2]) ? [said[1], command(said[2], key)] : command(fix, key);
}
function problemRow(problem, at) {
  const key = `${problem.account ?? ""} ${problem.name} ${at}`;
  return h("p", {class: "problem"}, h("b", {}, `${problem.name}${problem.status === "fail" ? " failed" : ", warning"}`),
    tag(problem.account), problem.detail ? [": ", withCode(problem.detail, key)] : null, problem.fix ? [" → ", fixOf(problem.fix, `fix ${key}`)] : null);
}
const hoursSince = at => (Date.now() - Date.parse(at)) / 3600000;

const lintLine = panel => panel.lint ? `Notes: ${plural(panel.lint.errors, "error")}, ${plural(panel.lint.warnings, "warning")}, checked ${ago(hoursSince(panel.lint.checked_at))}.`
  : "Notes haven't been checked on this machine.";
export function healthPanel(panel, running, open = "health") {
  if (panel.state !== "ok") return below("health", "Health", foldState(panel), stateText(panel, "health"), open);
  return below("health", "Health", healthLine(panel, running), [panel.message ? h("p", {class: "bad"}, panel.message) : null,
    table(panel.machines.map(machine => machineRow(machine, panel))), panel.problems.map(problemRow), h("p", {class: "muted"}, lintLine(panel))], open);
}

/* --- the route: the same report, open, under its summary --- */

export const load = () => refresh();
const checksOf = (panel, key) => panel.machines.reduce((all, machine) => all + Object.values(machine.accounts).reduce((n, account) => n + account[key].length, 0), 0);
/* What failed first, then what warns, then the machines (F5). */
function summary(panel, running) {
  const lint = panel.lint ?? {errors: 0, warnings: 0}, failedChecks = checksOf(panel, "failed"), warned = checksOf(panel, "warned");
  const errors = [failedChecks ? `${plural(failedChecks, "check")} failed` : null, lint.errors ? `${plural(lint.errors, "error")} in notes` : null];
  const warnings = [warned ? plural(warned, "warning") : null, lint.warnings ? `${plural(lint.warnings, "warning")} in notes` : null];
  const trouble = panel.machines.map(machineTrouble).filter(Boolean), count = panel.machines.length;
  const machines = trouble.length ? `${trouble.length} of ${count} machines need a look` : count === 1 ? "this machine is fine" : `all ${count} machines fine`;
  const said = [...errors, ...warnings].filter(Boolean);
  const line = said.length ? `${said.join(", ")}; ${machines}` : `Nothing to fix; ${machines}`;
  return running ? `${line}, checking now` : line;
}
function report(panel, running) {
  if (panel.state !== "ok") return h("section", {id: "health"}, stateText(panel, "health"));
  return h("section", {id: "health", class: "health"}, h("p", {class: "summary"}, summary(panel, running)),
    panel.message ? h("p", {class: "bad"}, panel.message) : null,
    panel.problems.length ? h("section", {}, h("h2", {class: "section-label"}, "To fix"), panel.problems.map(problemRow)) : null,
    h("section", {}, h("h2", {class: "section-label"}, "Machines"), h("div", {class: "machine-table"}, table(panel.machines.map(machine => machineRow(machine, panel))))),
    h("section", {}, h("h2", {class: "section-label"}, "Notes"), h("p", {}, lintLine(panel).replace(/^Notes: (.)/, (_, first) => first.toUpperCase()))));
}
export function view(el) {
  const home = homeDoc();
  el.append(...[home?.health ? report(home.health, home.doctor_running)
    : homeFailed() ? failed("Health couldn't be loaded.", `${homeFailed()}.`, load) : muted("Loading")].flat(Infinity).filter(Boolean));
}
export function band() {
  const panel = homeDoc()?.health;
  if (panel?.state !== "ok") return {back: [["Home", address("home")]], name: "Health"};
  return {back: [["Home", address("home")]], name: "Health", counts: [{label: "Failed", value: checksOf(panel, "failed")}, {label: "Warnings", value: checksOf(panel, "warned")},
    {label: "Notes", said: "Errors in notes", value: panel.lint?.errors ?? 0}, {label: "Machines", value: panel.machines.length}]};
}
export const ready = () => !!(homeDoc() || homeFailed());
export const title = () => "Health";
addEventListener("home-changed", () => { if (S.route.name === "health") drawSoon(); });
