/* Health: each machine's doctor report and the notes' lint, folded under
   one line. Home shows it below its columns; the `health` route shows it
   open, under its summary. This machine's row says which version it uses, and
   its button installs another (`updatePart`). */

import {S, address, draw, drawSoon, here, passFocus} from "./state.js";
import {h, btn, muted, table, fold, stateText, tag, failed, copyButton, doItThere} from "./dom.js";
import {plural, moment, ago} from "./format.js";
import {call, keep, kept} from "./server.js";
import {homeDoc, homeFailed, refresh} from "./rail.js";
import {notify} from "./toasts.js";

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
  return here(running ? `${line}, checking now` : line);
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
const hoursSince = at => (Date.now() - Date.parse(at)) / 3600000;

/* --- the version this machine uses, and the one its button installs --- */

/* `asking` is the button whose question is open, and at which `place`: once
   the button is for another version, nobody asked that. `told` is such a
   button too, and why pressing it came to nothing. */
const U = {asking: null, sending: false, told: null};
const isFor = (kept, place, button) => kept?.place === place && kept.ask === button?.ask;
const yesTo = button => button.ask.split("?")[0];

/* `place` tells Health's row from the item among what waits: both can stand
   on one page. On another machine's page nothing is installed: what waits to
   be is said there, and going back to the version before isn't offered. */
export function updatePart(update, place) {
  if (!update?.line) return null;
  const {looked} = update, line = here(update.line), button = S.elsewhere ? null : update.button;
  const key = `${button?.to} ${place}`;
  return h("div", {class: "update"}, h("p", {class: "line", tabindex: -1, "data-k": `update ${place}`}, line),
    looked && place === "health" ? muted(looked.at ? `Last looked for new versions ${ago(hoursSince(looked.at))}.` : "Couldn't look for new versions yet.") : null,
    S.elsewhere && update.button && update.state !== "level" ? doItThere() : !button ? null : !isFor(U.asking, place, button) ? h("div", {class: "acts"}, btn(button.label, () => askFor(place), `install ${key}`))
      : [h("p", {}, button.ask), h("div", {class: "acts", role: "group", "aria-label": button.ask, onkeydown: event => { if (event.key === "Escape") letBe(); }},
        btn(yesTo(button), install, `install yes ${key}`), btn("Not now", letBe, `install no ${key}`))],
    isFor(U.told, place, button) ? h("p", {class: "bad small", role: "status"}, U.told.text) : null);
}
function askFor(place) {
  const button = homeDoc()?.update?.button;
  if (!button || U.sending) return;
  Object.assign(U, {asking: {...button, place}, told: null});
  S.focus = `install no ${button.to} ${place}`;
  draw();
}
function letBe() {
  if (!U.asking || U.sending) return;
  S.focus = `install ${U.asking.to} ${U.asking.place}`;
  U.asking = null;
  draw();
}
/* The question stays open until the page has the answer's news, so that no
   button for what is under way is shown in between. */
async function install() {
  if (!U.asking || U.sending) return;
  U.sending = true;
  const {to, place, ask} = U.asking, said = await call("/api/upgrade", {to});
  if (said.update?.state === "installing") keep("installing", said.update.to);
  if (!said.error) await refresh();
  Object.assign(U, {asking: null, sending: false, told: said.error ? {place, ask, text: `${said.error}.`} : null});
  passFocus(said.error ? `install ${to} ${place}` : `update ${place}`, `${to} ${place}`);
  if (said.update && place === "waiting") notify(said.update.line);
  draw();
}
/* What came of it is told once in each tab that saw it begin, by the page of
   the version that is in use then: the one before it is about to reload. A
   look that failed says nothing: what is held is from before the click. */
const VERSION_HERE = () => document.querySelector("meta[name=version]")?.content;
function outcome() {
  const update = homeDoc()?.update, awaited = kept("installing");
  if (!update?.line || homeFailed()) return;
  if (update.state === "installing") return keep("installing", update.to);
  if (!awaited || update.installed === awaited && VERSION_HERE() !== awaited) return;
  keep("installing", null);
  if (update.installed === awaited) notify(`Erudition ${awaited} is in use now${S.elsewhere ? ` on ${S.elsewhere.host}` : ""}.`);
}
addEventListener("home-changed", outcome);

/* This machine's version is the one in use now, whatever its last report
   said. */
function machineRow(machine, panel) {
  const update = machine.this_machine ? homeDoc()?.update : null, inUse = update?.state === "source" ? null : update?.installed;
  const accounts = Object.entries(machine.accounts).map(([name, account]) => h("p", {}, `${name}: `,
    account.failed.length ? h("span", {class: "bad"}, `failed: ${account.failed.join(", ")}`) : "nothing failed",
    account.warned.length ? `; warnings: ${account.warned.join(", ")}` : "", `; reported ${moment(account.checked_at)}`));
  const quiet = {silent: "Silent for over 7 days.", never: "Never reported.", unreadable: "Its report can't be read."}[machine.state];
  return [[h("b", {}, machine.host), machine.this_machine ? h("p", {class: "muted"}, S.elsewhere ? "this page's machine" : "this machine") : null],
    [quiet, accounts, updatePart(update, "health")], versionOf({...machine, erudition: inUse ?? machine.erudition}, panel)];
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
    tag(problem.account), problem.detail ? [": ", withCode(here(problem.detail), key)] : null, problem.fix ? [" → ", fixOf(here(problem.fix), `fix ${key}`)] : null);
}
/* Where no row is this machine's: Health is off or can't be read, or the
   vault doesn't name the machine. */
const apart = panel => panel.state === "ok" && panel.machines.some(machine => machine.this_machine) ? null : updatePart(homeDoc()?.update, "health");

const lintLine = panel => panel.lint ? `Notes: ${plural(panel.lint.errors, "error")}, ${plural(panel.lint.warnings, "warning")}, checked ${ago(hoursSince(panel.lint.checked_at))}.`
  : here("Notes haven't been checked on this machine.");
export function healthPanel(panel, running, open = "health") {
  if (panel.state !== "ok") return below("health", "Health", foldState(panel), [stateText(panel, "health"), apart(panel)], open);
  return below("health", "Health", healthLine(panel, running), [panel.message ? h("p", {class: "bad"}, here(panel.message)) : null,
    table(panel.machines.map(machine => machineRow(machine, panel))), apart(panel), panel.problems.map(problemRow), h("p", {class: "muted"}, lintLine(panel))], open);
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
  const line = here(said.length ? `${said.join(", ")}; ${machines}` : `Nothing to fix; ${machines}`);
  return running ? `${line}, checking now` : line;
}
function report(panel, running) {
  if (panel.state !== "ok") return h("section", {id: "health"}, stateText(panel, "health"), apart(panel));
  return h("section", {id: "health", class: "health"}, h("p", {class: "summary"}, summary(panel, running)),
    panel.message ? h("p", {class: "bad"}, here(panel.message)) : null,
    panel.problems.length ? h("section", {}, h("h2", {class: "section-label"}, "To fix"), panel.problems.map(problemRow)) : null,
    h("section", {}, h("h2", {class: "section-label"}, "Machines"), h("div", {class: "machine-table"}, table(panel.machines.map(machine => machineRow(machine, panel)))), apart(panel)),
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
