/* Asking the server. The login belongs to this tab: the link's token buys a
   key that only this tab's storage holds, with the thread it was made for.
   The key goes out only to a server that has just proved it knows its hash:
   once ours has stopped, any program can take the address. A tab that closes
   or reloads has no time to ask, so what it sends goes without the key. */

import {S, $, edits} from "./state.js";
import {time} from "./format.js";

const BEAT_MS = 5_000, QUIET_BEATS = 6, HELLO_MS = 10_000, SAVED_MS = 500;
const PAGE = crypto.randomUUID(), VERSION = document.querySelector("meta[name=version]").content;

export function kept(name) {
  try { return sessionStorage.getItem(name); } catch { return null; }
}
export function keep(name, value) {
  try {
    value ? sessionStorage.setItem(name, value) : sessionStorage.removeItem(name);
  } catch { /* Blocked storage: it lasts until a reload. */ }
}
/* Out of the storage with the key, and with what is named by it: look.js
   keeps a login's look so. */
function dropKey() {
  try {
    for (const name of Array.from(sessionStorage, (_, at) => sessionStorage.key(at)))
      if (name === "key" || name.includes(S.key)) sessionStorage.removeItem(name);
  } catch { /* Blocked storage holds nothing. */ }
}
export function recall() {
  S.key ??= kept("key");
  S.thread ??= kept("thread");
}
/* False when the server is gone; a link that is used up leaves the tab as it was. */
export async function logIn(token) {
  const answer = await ask("/api/login", {token});
  if (!answer?.ok) return !!answer;
  ({key: S.key, thread: S.thread} = await answer.json());
  keep("key", S.key);
  keep("thread", S.thread);
  count("open");
  return true;
}

const again = () => S.thread ? "Ask the agent in this thread to open Erudition again." : "Run `erudition ui` again.";
export const loggedOut = () => S.thread ? `This tab isn't logged in. ${again()}` : "This tab isn't logged in. Run `erudition ui` again, or go back to the tab that is.";
const OTHER = () => `Another program uses Erudition's address. ${again()}`;
const STOPPED = () => !S.key ? `Erudition has stopped. ${again()}`
  : `Erudition has stopped. This page ${S.loadedAt ? `is from ${time(S.loadedAt)} and ` : ""}comes back by itself.`;
const UPDATED = "Erudition was updated. This page reloads once your text is saved.";
/* The bar at the top. The same words aren't put there twice: a screen reader
   would say them again at each try. */
function tell(text) {
  if ($("gone").textContent !== text) $("gone").textContent = text;
  $("gone").hidden = !text;
}
function setGone(why) {
  S.gone = !!why;
  $("gone").classList.toggle("calm", !why);
  tell(why || (updated ? UPDATED : ""));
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
  for (const id of ["app", "peek", "toasts", "said", "gone"]) $(id).replaceChildren();
  $("bar").hidden = $("gone").hidden = $("peek").hidden = $("peek-scrim").hidden = true;
  $("q").value = $("capture-text").value = "";
  document.title = "Erudition";
  location.reload();
}
/* The server refuses this tab: `text` is all it says from now on. */
function leave(text) {
  if (S.out) return;
  keep("parting", text);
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
   goodbye, a line for the inbox and drafts only. */
let proving = null, updated = null, asking = 0, farewell = null, returned = () => {}, isUnsaved = () => false;
/* `back` runs when the server is there again after it was gone; `unsaved`
   says whether a reload would take something that a person typed or did. */
export const onReturn = (back, unsaved) => { [returned, isUnsaved] = [back, unsaved]; };
const hex = bytes => [...new Uint8Array(bytes)].map(byte => byte.toString(16).padStart(2, "0")).join("");

/* What is asked at the same time shares one proof. */
const isOurs = () => proving ??= hello().finally(() => { proving = null; });
/* The proof is made for the address it is asked at, so a program that passes
   the question on to our server elsewhere has the wrong one. A tab that got a
   wrong one keeps its key in memory alone: a reload would hand what the
   storage holds to the page of that program. */
async function hello() {
  const key = S.key, text = new TextEncoder(), hash = await crypto.subtle.digest("SHA-256", text.encode(key));
  const id = hex(hash).slice(0, 16), nonce = hex(crypto.getRandomValues(new Uint8Array(16)));
  let answer;
  try {
    answer = await fetch("/api/hello", {method: "POST", headers: {"Content-Type": "application/json"}, redirect: "manual",
      body: JSON.stringify({id, nonce}), signal: AbortSignal.timeout(HELLO_MS)});
  } catch {
    if (!S.out) setGone(STOPPED());
    return false;
  }
  const said = answer.ok ? await answer.json().catch(() => null) : null;
  const secret = await crypto.subtle.importKey("raw", hash, {name: "HMAC", hash: "SHA-256"}, false, ["sign"]);
  const says = async word => hex(await crypto.subtle.sign("HMAC", secret, text.encode(`${word} ${location.origin}`)));
  const right = await says(nonce), leaving = await says("leaving");
  if (S.out || S.key !== key) return false;
  if (said?.proof !== right) {
    dropKey();
    if (said && said.proof === null) leave(ENDED());
    else setGone(OTHER());
    return false;
  }
  farewell = `${id} ${leaving}`;
  const wasGone = S.gone;
  if (wasGone) keep("key", key);
  if (said.version !== VERSION) updated ??= setInterval(renew, SAVED_MS);
  else updated = clearInterval(updated);
  if (wasGone || updated) setGone(null);
  if (updated) renew();
  else if (wasGone) returned();
  return true;
}
/* Another version runs, and this page is the old one's: it reloads, once
   nothing typed goes with it. Until then the new server saves what the old
   page sends. */
function renew() {
  if (!S.out && !S.gone && !asking && !isUnsaved()) location.reload();
}
/* Until what was asked is answered and shown, no reload takes it away: the
   answer may bring the only Undo. */
async function shown(answering) {
  asking++;
  try { return await answering; } finally { asking--; }
}
const ENDED = () => `This tab's login has ended. ${again()}`;

/* The answer, or null when there is none and the page says why. What a page
   that is `leaving` sends goes out at once, with its farewell, unless the
   server is known to be gone or never proved itself. */
export async function ask(path, body, keepalive = false, leaving = keepalive) {
  const login = path === "/api/login";
  if ((!S.key || S.out) && !login) return null;
  if (!login && (leaving ? S.gone || !farewell : !await isOurs() || !S.key || S.out)) return null;
  const headers = login ? {} : leaving ? {"X-Erudition-Leaving": farewell} : {"X-Erudition-Key": S.key};
  let answer;
  try {
    answer = await fetch(path, body === undefined ? {headers}
      : {method: "POST", headers: {...headers, "Content-Type": "application/json"}, body: JSON.stringify(body), keepalive});
  } catch {
    if (!S.out) setGone(STOPPED());
    return null;
  }
  if (answer.status === 403 && !login) {
    const {reason} = await answer.clone().json().catch(() => ({}));
    if (reason === "access") return leave("This account no longer has access."), null;
    if (reason === "login") {
      dropKey();
      return leave(ENDED()), null;
    }
  }
  if (S.out && !login) return null;
  setGone(null);
  if (answer.ok && path !== "/api/ping") S.loadedAt = new Date();
  return answer;
}
/* The answer's document; `error` is why there is none. */
export const call = (path, body, keepalive) => shown(said(path, body, keepalive));
async function said(path, body, keepalive) {
  const answer = await ask(path, body, keepalive);
  if (!answer) return {error: S.gone ? "Erudition has stopped" : "no answer"};
  const said = await answer.json().catch(() => null);
  if (answer.ok && said) return said;
  return {error: (said?.error ?? "no answer").replace(/\.$/, ""), status: answer.status};
}
export const ping = () => ask("/api/ping", {page: PAGE, thread: S.thread});
/* `signOut` ends the key on the server too; a closing or reloading tab keeps it. */
export const bye = (signOut = false) => ask("/api/bye", {page: PAGE, thread: S.thread, ...(signOut ? {sign_out: true} : {})}, true, !signOut);
export const count = what => ask("/api/count", {what}, true, false);
export const linkToken = () => new URLSearchParams(location.hash.slice(1)).get("login");
/* Another account's session can start in this tab's thread at any time, and
   its agent sees the tab: a tab beside a thread asks often, in every view. So
   does a visible one that waits for its server to come back. */
let beats = 0;
setInterval(() => {
  const often = S.gone ? document.visibilityState === "visible" : S.thread;
  if (++beats % QUIET_BEATS === 0 || often) ping();
}, BEAT_MS);
