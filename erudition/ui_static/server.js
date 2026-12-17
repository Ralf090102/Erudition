/* Asking the server. The login belongs to this tab: the link's token buys a
   key that only this tab's storage holds, with the thread it was made for. */

import {S, $} from "./state.js";
import {time} from "./format.js";

const PING_MS = 30_000;
const PAGE = crypto.randomUUID();

function kept(name) {
  try { return sessionStorage.getItem(name); } catch { return null; }
}
function keep(name, value) {
  try {
    value ? sessionStorage.setItem(name, value) : sessionStorage.removeItem(name);
  } catch { /* Blocked storage: the login lasts until a reload. */ }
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

function setGone(why) {
  S.gone = !!why;
  $("gone").hidden = !why;
  const again = S.thread ? "Ask the agent in this thread to open Erudition again." : "Run `erudition ui` again.";
  $("gone").textContent = why ? `${why} ${again}${S.loadedAt ? ` This page is from ${time(S.loadedAt)}.` : ""}` : "";
}
export function sayOnly(text) {
  S.out = true;
  S.home = null;
  const line = document.createElement("p");
  line.textContent = text;
  $("bar").hidden = true;
  $("app").replaceChildren(line);
  $("app").setAttribute("aria-busy", "false");
  document.title = "Erudition";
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
    setGone("Erudition has stopped.");
    return null;
  }
  if (answer.status === 403 && !login) {
    const {reason} = await answer.clone().json().catch(() => ({}));
    if (reason === "access") return sayOnly("This account no longer has access."), null;
    if (reason === "login") return setGone("This tab's login has ended."), null;
  }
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
export const bye = () => ask("/api/bye", {page: PAGE, thread: S.thread}, true);
export const count = what => ask("/api/count", {what}, true);
export const linkToken = () => new URLSearchParams(location.hash.slice(1)).get("login");
setInterval(ping, PING_MS);
