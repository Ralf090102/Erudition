/* Health: each machine's doctor report and the notes' lint, under one line
   that sums them up. This machine's row says which version it uses, and its
   button installs another (`updatePart`). */

import {S, address, draw, drawSoon, here, holds, passFocus} from "./state.js";
import {h, btn, muted, table, stateText, tag, failed, copyButton, doItThere} from "./dom.js";
import {plural, moment, ago} from "./format.js";
import {VERSION, call, installAway} from "./server.js";
import {homeDoc, homeFailed, notUpToDate, refresh} from "./rail.js";
import {notify} from "./toasts.js";
import {began, isPersonal, onRetry, showSteps} from "./installwindow.js";

function machineTrouble(machine) {
  const count = Object.values(machine.accounts).reduce((sum, account) => sum + account.failed.length, 0);
  return {failed: `${machine.host}: ${plural(count, "check")} failed`, silent: `${machine.host} is silent`,
    never: `${machine.host} has never reported`, unreadable: `${machine.host}: report can't be read`}[machine.state];
}
/* As `pins.older` has it: what isn't `1.2.3`, such as a build of one's own,
   is older than each that is. */
const NUMBERS = /^(\d+)\.(\d+)\.(\d+)$/;
function isOlder(version, than) {
  const [a, b] = [NUMBERS.exec(version ?? ""), NUMBERS.exec(than ?? "")];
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
const since = at => ago((Date.now() - Date.parse(at)) / 3600000);

/* --- the version this machine uses, and the one its button installs --- */

/* `asking` is the button whose question is open, and at which `place`: once
   the button is for another version, nobody asked that. `told` is such a
   button too, and why pressing it came to nothing; `unanswered` when that was
   because no server was there, which is over once one answers. */
const U = {asking: null, sending: false, told: null};
const isFor = (kept, place, button) => kept?.place === place && kept.ask === button?.ask;
const yesTo = button => button.ask.split("?")[0];

/* `place` tells Health's row from the item among what waits: both can stand
   on one page. On another machine's page nothing is installed: what waits to
   be is said there, and going back to the version before isn't offered. */
export function updatePart(said, place) {
  if (!said?.line) return null;
  const update = asItIs(said), {looked} = update, {button, asks, told} = offer(update, place);
  return h("div", {class: "update"}, withSteps(h("p", {class: "line", tabindex: -1, "data-k": `update ${place}`}, here(update.line))),
    looked && place === "health" ? muted(looked.at ? `Last looked for new versions ${since(looked.at)}.` : "Couldn't look for new versions yet.") : null,
    S.elsewhere && update.button && update.state !== "level" ? doItThere() : button ? h("div", {class: "acts"}, button) : asks, told);
}
/* While the server that an install took is away, the line says what the bar
   says, which the last document can't know. */
const asItIs = update => installAway() ? {...update, state: "installing", line: installAway(), button: null} : update;
let saidAway = "";
addEventListener("away-told", () => {
  if (saidAway === installAway()) return;
  saidAway = installAway();
  drawSoon();
});
/* The `button` of a line at one `place`, or what it `asks` once it is pressed,
   and why the last press came to nothing (`told`). Escape there closes the
   question, and not the window that it stands in. */
function offer(update, place) {
  const button = S.elsewhere ? null : update.button, key = `${button?.to} ${place}`;
  if (!button) return {key: null};
  const isAsked = isFor(U.asking, place, button), told = isFor(U.told, place, button) ? U.told.text : null;
  return {key: `${button.ask} ${isAsked} ${told}`, button: isAsked ? null : btn(button.label, () => askFor(place), `install ${key}`),
    asks: isAsked ? [h("p", {}, button.ask), h("div", {class: "acts", role: "group", "aria-label": button.ask, onkeydown: event => { if (event.key === "Escape") letBe(event); }},
      btn(yesTo(button), install, `install yes ${key}`), btn("Not now", letBe, `install no ${key}`))] : null,
    told: told ? h("p", {class: "bad small", role: "status"}, told) : null};
}
onRetry(() => offer(homeDoc().update, "window"));
const withSteps = line => h("div", {class: "with-steps"}, line, showSteps());
/* That an install runs, beside what waits: nobody has to do anything. */
export const installing = home => home?.update?.state === "installing" ? withSteps(h("p", {class: "installing"}, here(asItIs(home.update).line))) : null;
function askFor(place) {
  const button = homeDoc()?.update?.button;
  if (!button || U.sending) return;
  Object.assign(U, {asking: {...button, place}, told: null});
  S.focus = `install no ${button.to} ${place}`;
  draw();
}
function letBe(event) {
  event.stopPropagation();
  if (!U.asking || U.sending) return;
  S.focus = `install ${U.asking.to} ${U.asking.place}`;
  U.asking = null;
  draw();
}
/* The question stays open until the page has the answer's news, so that no
   button for what is under way is shown in between. The install's window opens
   beside the focus, unless the question stood in it. */
async function install() {
  if (!U.asking || U.sending) return;
  U.sending = true;
  const {to, place, ask} = U.asking, said = await call("/api/upgrade", {to});
  const isBegun = said.update?.state === "installing";
  if (isBegun) began(said.update.to, isOlder(said.update.to, said.update.installed));
  if (!said.error) await refresh();
  Object.assign(U, {asking: null, sending: false, told: said.error ? {place, ask, text: `${said.error}.`, unanswered: !said.status} : null});
  passFocus(said.error ? `install ${to} ${place}` : place === "window" ? "steps title" : `update ${place}`, `${to} ${place}`);
  if (said.update && !isBegun && place !== "health") notify(said.update.line);
  draw();
}
/* That no server was there is over once one answers. */
addEventListener("home-changed", () => { if (U.told?.unanswered && homeDoc()?.update?.line && !homeFailed()) U.told = null; });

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

const lintLine = panel => panel.lint ? `Notes: ${plural(panel.lint.errors, "error")}, ${plural(panel.lint.warnings, "warning")}, checked ${since(panel.lint.checked_at)}.`
  : here("Notes haven't been checked on this machine.");

/* --- the route --- */

export const load = () => refresh();
export const ages = () => [homeDoc()?.update?.looked?.at, homeDoc()?.health?.lint?.checked_at].filter(Boolean).map(since).join();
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
/* A server that has just started takes a while to read the vault: until then
   the page says the one thing that it knows itself. */
const early = () => h("section", {id: "health", class: "health"}, h("p", {class: "summary"}, `This page runs Erudition ${VERSION}.`), muted("Loading"));
export function view(el) {
  const home = homeDoc();
  el.append(...[home?.health ? [notUpToDate(), report(home.health, home.doctor_running)]
    : homeFailed() ? failed("Health couldn't be loaded.", `${homeFailed()}.`, load) : early()].flat(Infinity).filter(Boolean));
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
