/* Asking the server. The login belongs to this tab: the link's token buys a
   key that only this tab's storage holds, with the thread it was made for.
   The key goes out only to a server that has just proved it knows its hash:
   once ours is gone, any program can take the address. A tab that closes
   or reloads has no time to ask, so what it sends goes without the key. So does
   what one that nobody uses sends each second, whose answer holds the proof. */

import {S, $, edits, holds, isOnlyForGone, isWaiting} from "./state.js";
import {time, unsure} from "./format.js";

const BEAT_MS = 5_000, AWAY_MS = 1_000, QUIET_BEATS = 6, HELLO_MS = 10_000, CHANGE_MS = 12_000, SAVED_MS = 500, MISSED = 3;
/* As long as `erudition upgrade` waits at most for the page's server to end
   and for the next one to start (upgrade.py), and a little more. */
const INSTALL_MS = 90_000;
const CHANGES = "/api/changes", PAGE = crypto.randomUUID();
/* The version whose page this is. */
export const VERSION = document.querySelector("meta[name=version]").content;

export function kept(name) {
  try { return sessionStorage.getItem(name); } catch { return null; }
}
export function keep(name, value) {
  try {
    value ? sessionStorage.setItem(name, value) : sessionStorage.removeItem(name);
  } catch { /* Blocked storage: it lasts until a reload. */ }
}
/* Out of the storage with the key, and with what is kept for its login: the
   look, whose page it is, the install's window, and what app.js keeps for the
   way back. */
export function dropKey() {
  for (const name of ["key", "look", "elsewhere", "trip", "window", "installing"]) keep(name, null);
}
export function recall() {
  S.key ??= kept("key");
  S.thread ??= kept("thread");
  S.elsewhere ??= JSON.parse(kept("elsewhere"));
}
/* Whose page it is and from where it is seen, as the server says it with a
   login and with the look (state.js). */
export function seenFrom(elsewhere) {
  S.elsewhere = elsewhere ?? null;
  keep("elsewhere", S.elsewhere && JSON.stringify(S.elsewhere));
}
/* False when the server is gone; a link that is used up leaves the tab as it was. */
export async function logIn(token) {
  const answer = await ask("/api/login", {token});
  if (!answer?.ok) return !!answer;
  dropKey();
  const said = await answer.json();
  ({key: S.key, thread: S.thread} = said);
  seenFrom(said.elsewhere);
  keep("key", S.key);
  keep("thread", S.thread);
  count("open");
  return true;
}

/* A page of this machine has this address, and another machine's has a name:
   by that a tab without a login tells, which knows neither machine's. */
const isAway = () => location.hostname !== "127.0.0.1";
const again = () => S.elsewhere ? `Go back to ${S.elsewhere.visitor} and open ${S.elsewhere.host} again.`
  : isAway() ? "Open this page from Erudition on your other machine."
  : S.thread ? "Ask the agent in this thread to open Erudition again." : "Run `erudition ui` again.";
export const loggedOut = () => S.thread || isAway() ? `This tab isn't logged in. ${again()}` : "This tab isn't logged in. Run `erudition ui` again, or go back to the tab that is.";
const OTHER = () => `Another program uses Erudition's address. ${again()}`;
const UNANSWERED = "Erudition doesn't answer";
const BACK = "This page comes back by itself.", SAVED = "This page reloads once your text is saved.";
/* A tab that saw an install begin (installwindow.js keeps the version) knows
   why its server is away, for as long as an install takes that away: counted
   from the last answer. Once the new version's server has answered (`running`)
   the install is no reason any more, however long a typed text holds this page. */
let answered = performance.now(), running = VERSION;
const seenInstall = () => S.key && kept("installing") !== running ? kept("installing") : null;
const installLeft = () => seenInstall() ? answered + INSTALL_MS - performance.now() : 0;
/* What the page says while nobody answers, here alone: the bar has all of it,
   the lines on Home and in Health what is about an install (`installAway`),
   and that one's window what its title doesn't say (`awayLine`). A tab that
   saw no install says only what it sees. Of another machine it can't be told
   whether its server stopped or its page was closed to this one, and only the
   first comes back by itself. */
function away(isBelowTitle = false) {
  const to = seenInstall(), from = S.loadedAt ? `is from ${time(S.loadedAt)}` : "";
  if (installLeft() > 0) return `${isBelowTitle ? "" : `Installing ${to}. `}${BACK}`;
  if (to) return `Erudition hasn't come back since the install${isBelowTitle ? "" : ` of ${to}`} began. ${again()}`;
  if (S.elsewhere) return `Erudition on ${S.elsewhere.host} doesn't answer. ${from && `This page ${from}. `}${again()}`;
  return `${UNANSWERED}. ${S.key ? `This page ${from && `${from} and `}comes back by itself.` : again()}`;
}
export const installAway = () => S.gone && seenInstall() ? away() : "";
export const awayLine = () => installAway() ? away(true) : !S.gone && reloads() ? SAVED : "";
const RELOADS = {version: `Erudition was updated. ${SAVED}`, rights: `This account's access may have changed. ${SAVED}`};
/* The bar at the top. The same words aren't put there twice: a screen reader
   would say them again at each try. Those of an install stand in its window
   while that is open (installwindow.js). */
let gone = null, isInWindow = () => false;
export const onAway = inWindow => { isInWindow = inWindow; };
export function tellAway() {
  const text = !S.gone ? reloads() : gone.isCalm && isInWindow() ? "" : gone.why;
  if ($("gone").textContent !== text) $("gone").textContent = text;
  if ($("gone").hidden !== !text) $("gone").hidden = !text;
  dispatchEvent(new Event("away-told"));
}
function setGone(why, isCalm = !why) {
  const isBack = S.gone && !why;
  S.gone = !!why;
  if (isBack) dispatchEvent(new Event("serverback"));
  gone = {why, isCalm};
  $("gone").classList.toggle("calm", isCalm);
  tellAway();
}
const reloads = () => old && !isOnlyForGone() ? RELOADS[old] : "";
/* The words turn at the moment when the install has had its time, and not
   when the server is asked for next. */
let turning = 0;
function setAway() {
  const left = installLeft();
  clearTimeout(turning);
  if (left > 0) turning = setTimeout(() => { if (S.gone && gone.isCalm) setAway(); }, left);
  setGone(away(), left > 0);
}
export function sayOnly(text) {
  S.out = true;
  const line = document.createElement("p");
  line.textContent = text;
  $("app").replaceChildren(line);
  $("app").setAttribute("aria-busy", "false");
}
/* Another login's words may not stay: what is drawn or typed goes at once,
   unasked, and what the modules hold with the reload. */
export function startOver() {
  S.out = true;
  S.entry = null;
  edits.clear();
  for (const id of ["away", "app", "peek", "toasts", "said", "gone", "steps"]) $(id).replaceChildren();
  $("away").hidden = $("bar").hidden = $("gone").hidden = $("peek").hidden = $("peek-scrim").hidden = $("steps").hidden = true;
  $("q").value = $("capture-text").value = "";
  document.title = "Erudition";
  location.reload();
}
/* The server refuses this tab: `text` is all it says from now on, and whether
   something may be lost by that: what was on its way can have got there.
   Nobody may read here what it was. */
const UNSAVED = "What you approved, discarded or added in the last seconds may not be saved.";
function leave(text) {
  if (S.out) return;
  keep("parting", isWaiting() ? `${text} ${UNSAVED}` : text);
  history.replaceState(null, "", "/");
  startOver();
}
/* What a tab that was just refused has to say, once. */
export function parting() {
  const text = kept("parting");
  keep("parting", null);
  return text;
}

/* --- the proof --- */

/* `farewell` is what a tab that closes or reloads says instead of its key. It
   is made at a right proof, for this address, and the server takes it for the
   goodbye, a line for the inbox and drafts only. `standing` is made with it:
   `word`, which is good for a ping alone, and `proves`, the right answer to a
   nonce. */
let proving = null, asking = 0, farewell = null, standing = null, returned = () => {}, isUnsaved = () => false;
/* `back` runs when the server is there again after it was gone; `unsaved`
   says whether a reload would take something that a person typed or did. */
export const onReturn = (back, unsaved) => { [returned, isUnsaved] = [back, unsaved]; };
const hex = bytes => [...new Uint8Array(bytes)].map(byte => byte.toString(16).padStart(2, "0")).join("");
const newNonce = () => hex(crypto.getRandomValues(new Uint8Array(16)));

/* What is asked at the same time shares one proof: true, false when the page
   already says why there is none, null when nobody answered. */
const isOurs = () => proving ??= hello().finally(() => { proving = null; });
/* For another machine's stopped server its Tailscale answers, and no program
   of ours: that is nobody. */
const isNobody = answer => isAway() && !answer.ok && !answer.headers.get("Content-Type")?.startsWith("application/json");
/* The proof is made for the address it is asked at, so a program that passes
   the question on to our server elsewhere has the wrong one. A tab that got a
   wrong one keeps its key in memory alone: a reload would hand what the
   storage holds to the page of that program. */
async function hello() {
  const key = S.key, text = new TextEncoder(), hash = await crypto.subtle.digest("SHA-256", text.encode(key));
  const id = hex(hash).slice(0, 16), nonce = newNonce();
  let answer;
  try {
    answer = await fetch("/api/hello", {method: "POST", headers: {"Content-Type": "application/json"}, redirect: "manual",
      body: JSON.stringify({id, nonce}), signal: AbortSignal.timeout(HELLO_MS)});
  } catch {
    return null;
  }
  if (isNobody(answer)) return null;
  const said = answer.ok ? await answer.json().catch(() => null) : null;
  const secret = await crypto.subtle.importKey("raw", hash, {name: "HMAC", hash: "SHA-256"}, false, ["sign"]);
  const says = async word => hex(await crypto.subtle.sign("HMAC", secret, text.encode(`${word} ${location.origin}`)));
  const right = await says(nonce), leaving = await says("leaving"), stays = await says("standing");
  if (S.out || S.key !== key) return false;
  if (said?.proof !== right) {
    dropKey();
    if (said && said.proof === null) leave(ENDED());
    else setGone(OTHER());
    return false;
  }
  farewell = `${id} ${leaving}`;
  standing = {word: `${id} ${stays}`, proves: says};
  answered = performance.now();
  running = said.version;
  const wasGone = S.gone;
  if (wasGone) keep("key", key);
  if (said.version !== VERSION) old = "version";
  else if (old === "version") old = isOther ? "rights" : null;
  if (old) renewSoon();
  else if (wasGone) {
    setGone(null);
    returned();
  }
  return true;
}
/* Why this page is an old one: another version runs, or its account may see
   something else by now (a server that began anew can't tell, and says so
   too). It reloads, once nothing typed goes with it. Until
   then the new server saves what the old page sends. A reload that has begun
   leaves this document alive until the next one comes, and asked for again it
   would begin anew: only one that came to nothing, because somebody stopped
   it, is asked for a second time. */
let old = null, isOther = false, renewing = null, reloaded = -HELLO_MS;
function renewSoon() {
  renewing ??= setInterval(renew, SAVED_MS);
  setGone(null);
  renew();
}
export function rightsChanged() {
  isOther = true;
  old ??= "rights";
  renewSoon();
}
/* What is shown may be more than the account may still see. */
export const isOutdated = () => isOther;
function renew() {
  if (!old) renewing = clearInterval(renewing);
  if (!old) return;
  if (S.out || S.gone) return;
  tellAway();
  if (asking || isUnsaved() || performance.now() - reloaded < HELLO_MS) return;
  reloaded = performance.now();
  location.reload();
}
/* Until what was asked is answered and shown, no reload takes it away: the
   answer may bring the only Undo. */
async function shown(answering) {
  asking++;
  try { return await answering; } finally { asking--; }
}
const ENDED = () => `This tab's login has ended. ${again()}`;

/* No answer: the page says why the server is away. A question of
   live.js is one of many, and so is a load it gave up waiting for: only the
   third in a row that nobody answers says so. Those that were `asked` side by
   side are missed as one: a view asks for several slow things at once. What a
   person asked for says it at once, or once it was asked for again. */
let missed = 0, missedAt = -Infinity;
function unanswered(isOneOfMany, asked) {
  if (S.out || isOneOfMany && asked < missedAt) return null;
  missedAt = performance.now();
  if (!isOneOfMany || ++missed >= MISSED) setAway();
  return null;
}
/* The answer, or null when there is none and the page says why. What a page
   that is `leaving` sends goes out at once, with its farewell, unless the
   server is known to be gone or never proved itself. After `limit` ms it is
   waited for no more. A load that `follows` from the server's word that
   something changed says so: what the server found then is new enough. `change`
   is what `body` changes (below); one that `isAskedAgain` when nobody answers
   says nothing yet. */
export async function ask(path, body, {keepalive = false, leaving = keepalive, limit = path === CHANGES ? HELLO_MS : null, isOneOfMany = path === CHANGES, follows = false, change = null, isAskedAgain = false} = {}) {
  const login = path === "/api/login", asked = performance.now();
  const noAnswer = isGivenUp => isAskedAgain ? null : unanswered(isOneOfMany || isGivenUp, asked);
  if ((!S.key || S.out) && !login) return null;
  if (!login && leaving && (S.gone || !farewell)) return null;
  if (!login && !leaving) {
    const isRight = await isOurs();
    if (isRight === null) return noAnswer();
    if (!isRight || !S.key || S.out) return null;
  }
  const headers = login ? {} : leaving ? {"X-Erudition-Leaving": farewell} : {"X-Erudition-Key": S.key};
  if (follows) headers["X-Erudition-Follows"] = "1";
  if (change) {
    headers["X-Erudition-Change"] = change.id;
    change.isOut = true;
  }
  const signal = limit ? AbortSignal.timeout(limit) : null;
  let answer;
  try {
    answer = await fetch(path, body === undefined ? {headers, signal}
      : {method: "POST", headers: {...headers, "Content-Type": "application/json"}, body: JSON.stringify(body), keepalive, signal});
  } catch {
    return noAnswer(!!signal?.aborted);
  }
  if (isNobody(answer)) return noAnswer();
  missed = 0;
  answered = performance.now();
  if (answer.status === 403 && !login) {
    const {reason} = await answer.clone().json().catch(() => ({}));
    if (reason === "access" || reason === "login") {
      dropKey();
      return leave(reason === "access" ? `This account no longer has access${S.elsewhere ? ` on ${S.elsewhere.host}` : ""}.` : ENDED()), null;
    }
  }
  if (S.out && !login) return null;
  setGone(null);
  if (answer.ok && path !== "/api/ping") S.loadedAt = new Date();
  return answer;
}
/* The answer's document; `error` is why there is none, and then `status` what
   the server said, if it did. A document that is only looked at is asked for
   with `read`: it holds no reload back, since the page of the next version
   loads it again. And it is given up after `READ_MS`: whoever shows it asks
   again (live.js). `limit` is live.js's. */
export const READ_MS = 20_000;
export const call = (path, body, leaving) => shown(isChange(path, body) ? changed(path, body, leaving) : read(path, body));
export const read = (path, body, limit) => told(path, body, {limit: limit === undefined ? READ_MS : limit, follows: !!limit});
async function told(path, body, how) {
  const answer = await ask(path, body, how);
  if (!answer) return {error: !S.gone ? "no answer" : installLeft() > 0 ? "Erudition is being updated" : UNANSWERED};
  const given = await answer.json().catch(() => null);
  if (answer.ok ? !given : NOT_YET.includes(given?.reason)) return {error: "no answer", isAtWork: given?.reason === AT_WORK};
  const said = answer.ok && given ? given : {error: (given?.error ?? "no answer").replace(/\.$/, ""), status: answer.status};
  if (answer.headers.has("X-Erudition-Tag")) tags.set(said, answer.headers.get("X-Erudition-Tag"));
  return said;
}

/* --- what a person changes ---
   Each change has an id. By that the server does it once, however often it is
   asked for, and gives the same answer again (`Answers` in ui.py). */

const CHANGING = new Set([
  "/api/drafts", "/api/capture", "/api/objectives", "/api/memories/change", "/api/memories/delete", "/api/memories/undo", "/api/memory-keep", "/api/seen",
  "/api/settings", "/api/fold-group", "/api/context-setting", "/api/context-setting/undo", "/api/compact", "/api/sync", "/api/upgrade", "/api/access/apply",
  "/api/machines/switch", "/api/machines/code", "/api/machines/remove", "/api/machines/pair"]);
const isChange = (path, body) => CHANGING.has(path) && (path !== "/api/objectives" || !!body.request);
/* What a person asked for last, until it has its answer: `asking` is how often
   just now, `at` when that ended, and `isOut` whether one of them may have got
   there. The same asked for again has the same id. It is a new wish once
   anything else was asked for since, whether the first is still out or not
   (after Off and On, Off is another Off), and a minute later, by a clock that
   goes on while the machine sleeps. `out` counts what is on its way. */
const KEPT_MS = 60_000;
let wish = null, out = 0;
holds({asks: () => out > 0});
/* When nobody answers within `CHANGE_MS` it is asked for once more. After that
   nobody knows whether it was done, unless it never left. As long as the
   server says that it is still at it, which it does sooner than that
   (`Limits.answer_wait`), the page asks on. */
const AT_WORK = "working", NOT_YET = ["unanswered", AT_WORK];
async function changed(path, body, leaving = false) {
  const what = `${path} ${JSON.stringify(body)}`;
  if (wish?.what !== what || !wish.asking && Date.now() - wish.at > KEPT_MS) wish = {what, id: crypto.randomUUID(), asking: 0, at: 0, isOut: false};
  const change = wish;
  const isLost = said => !!said.error && !said.status, how = {keepalive: leaving, limit: leaving ? null : CHANGE_MS, change};
  let said, tries = leaving ? 1 : 2;
  out++;
  change.asking++;
  do {
    said = await told(path, body, {...how, isAskedAgain: tries > 1});
    tries = said.isAtWork ? 2 : tries - 1;
  } while (isLost(said) && tries && !leaving && !S.out);
  out--;
  change.asking--;
  change.at = Date.now();
  if (isLost(said)) return change.isOut ? {error: unsure(), isLost: true} : said;
  if (wish === change) wish = null;
  return said;
}

/* The tag a document came with, by which the server is asked whether it is
   still the same. */
const tags = new WeakMap();
export const tagOf = document => tags.get(document);
/* The tags that the documents named in `have` have now; null without an answer. */
export const question = async have => {
  const said = await read(CHANGES, {page: PAGE, thread: S.thread, have});
  return said.error && !said.status ? null : said;
};
export const ping = () => ask("/api/ping", {page: PAGE, thread: S.thread});
/* The ping of a page that nobody uses (live.js): whether its login still
   stands, by one request where any other takes two. Whatever comes that isn't
   this version's right answer says nothing, not even no: the page then asks as
   it does for anything else, one time of many, and hears what is wrong. */
export async function stands() {
  const body = {page: PAGE, thread: S.thread}, nonce = newNonce();
  const said = !standing || !S.key || S.out ? null : await fetch("/api/ping", {method: "POST", redirect: "manual", signal: AbortSignal.timeout(HELLO_MS),
    headers: {"Content-Type": "application/json", "X-Erudition-Standing": standing.word}, body: JSON.stringify({...body, nonce})})
    .then(answer => answer.ok ? answer.json() : null).catch(() => null);
  if (said?.version !== VERSION || said.proof !== await standing.proves(nonce)) return told("/api/ping", body, {limit: HELLO_MS, isOneOfMany: true});
  missed = 0;
  answered = performance.now();
  return said;
}
/* `signOut` ends the key on the server too; a closing or reloading tab keeps it. */
export const bye = (signOut = false) => ask("/api/bye", {page: PAGE, thread: S.thread, ...(signOut ? {sign_out: true} : {})}, {keepalive: true, leaving: !signOut});
export const count = what => ask("/api/count", {what}, {keepalive: true, leaving: false});
export const linkToken = () => new URLSearchParams(location.hash.slice(1)).get("login");
/* Another account's session can start in this tab's thread at any time, and
   its agent sees the tab: a tab beside a thread asks often, in every view. So
   does a visible one that waits for its server to come back, and each second
   while an install has it: that is over in a moment. While a visible tab has
   its server, live.js asks oftener than this. */
let beats = 0;
setInterval(() => {
  const due = ++beats % QUIET_BEATS === 0;
  if (document.visibilityState === "visible" ? S.gone : due || S.thread && !S.gone) ping();
}, BEAT_MS);
setInterval(() => { if (S.gone && installLeft() > 0 && document.visibilityState === "visible") ping(); }, AWAY_MS);
