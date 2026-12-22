/* Asking the server. The login belongs to this tab: the link's token buys a
   key that only this tab's storage holds, with the thread it was made for. */

import {S, $, edits} from "./state.js";
import {time} from "./format.js";

const BEAT_MS = 5_000, QUIET_BEATS = 6;
const PAGE = crypto.randomUUID();

export function kept(name) {
  try { return sessionStorage.getItem(name); } catch { return null; }
}
export function keep(name, value) {
  try {
    value ? sessionStorage.setItem(name, value) : sessionStorage.removeItem(name);
  } catch { /* Blocked storage: it lasts until a reload. */ }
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
function setGone(why) {
  S.gone = !!why;
  $("gone").hidden = !why;
  $("gone").textContent = why ? `${why} ${again()}${S.loadedAt ? ` This page is from ${time(S.loadedAt)}.` : ""}` : "";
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

/* The answer, or null when there is none and the page says why. */
export async function ask(path, body, keepalive = false) {
  const login = path === "/api/login";
  if ((!S.key || S.out) && !login) return null;
  let answer;
  try {
    const headers = login ? {} : {"X-Erudition-Key": S.key};
    answer = await fetch(path, body === undefined ? {headers}
      : {method: "POST", headers: {...headers, "Content-Type": "application/json"}, body: JSON.stringify(body), keepalive});
  } catch {
    if (!S.out) setGone("Erudition has stopped.");
    return null;
  }
  if (answer.status === 403 && !login) {
    const {reason} = await answer.clone().json().catch(() => ({}));
    if (reason === "access") return leave("This account no longer has access."), null;
    if (reason === "login") {
      keep("key", null);
      return leave(`This tab's login has ended. ${again()}`), null;
    }
  }
  if (S.out && !login) return null;
  setGone(null);
  if (answer.ok && path !== "/api/ping") S.loadedAt = new Date();
  return answer;
}
/* The answer's document; `error` is why there is none. */
export async function call(path, body, keepalive) {
  const answer = await ask(path, body, keepalive);
  if (!answer) return {error: S.gone ? "Erudition has stopped" : "no answer"};
  const said = await answer.json().catch(() => null);
  if (answer.ok && said) return said;
  return {error: (said?.error ?? "no answer").replace(/\.$/, ""), status: answer.status};
}
export const ping = () => ask("/api/ping", {page: PAGE, thread: S.thread});
/* `signOut` ends the key on the server too; a closing or reloading tab keeps it. */
export const bye = (signOut = false) => ask("/api/bye", {page: PAGE, thread: S.thread, ...(signOut ? {sign_out: true} : {})}, true);
export const count = what => ask("/api/count", {what}, true);
export const linkToken = () => new URLSearchParams(location.hash.slice(1)).get("login");
/* Another account's session can start in this tab's thread at any time, and
   its agent sees the tab: a tab beside a thread asks often, in every view. */
let beats = 0;
setInterval(() => { if (S.thread || ++beats % QUIET_BEATS === 0) ping(); }, BEAT_MS);
