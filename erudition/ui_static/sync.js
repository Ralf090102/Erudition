/* The sync line. The personal page says what is wrong and can push changed
   access files; an account's page knows synced or failed, no more. */

import {S, reload} from "./state.js";
import {h, btn, doItThere} from "./dom.js";
import {when, stem} from "./format.js";
import {call} from "./server.js";

const AGAIN_MS = 2_000;
let timer = 0;

export const isTrouble = sync => !!sync && ["failed", "conflict", "held"].includes(sync.state);

export function syncLine(sync, key = "sync") {
  if (!sync || sync.state === "off") return h("p", {class: "small muted"}, "This vault isn't synced.");
  if (sync.state === "syncing") return h("p", {class: "small muted"}, "Syncing…");
  const why = (sync.lines ?? []).join(". ");
  /* It sends the files as they are shown: other files, another control. */
  const version = sync.state === "held" ? sync.version : "";
  const now = version && S.elsewhere ? doItThere() : btn("Sync now", () => syncNow(version), version ? `${key} ${version}` : key, isTrouble(sync) ? "" : "text");
  if (!isTrouble(sync)) return h("p", {class: "small muted"}, `Synced ${when(sync.at)} `, now);
  return h("div", {class: "trouble"}, h("p", {class: "bad small"}, sync.state === "held" && sync.files.length
    ? `Not synced: ${sync.files.map(access).join(" and ")} changed ${S.elsewhere ? `on ${S.elsewhere.host}` : "here"} and ${sync.files.length === 1 ? "waits" : "wait"} for your word.`
    : why ? `Not synced: ${why}.` : "Not synced."),
    sync.state === "held" && sync.files.length && /; |\. /.test(why) ? h("p", {class: "small muted"}, `${why}.`) : null,
    sync.state === "held" && sync.files.length && !S.elsewhere ? h("p", {class: "small muted"}, "“Sync now” sends them to your other machines, where they decide what each account may see.") : null, now);
}
/* "the list of machines and accounts (System/machines.toml)" */
const access = path => `${/lock/i.test(stem(path)) ? "the approved access list" : "the list of machines and accounts"} (${path})`;

async function syncNow(version) {
  await call("/api/sync", version ? {push_access: version} : {});
  reload();
}
/* While a sync runs, the view that saw it asks again; a view left before
   then is not the one loaded again. */
export function watch(sync) {
  clearTimeout(timer);
  const entry = S.entry;
  if (sync?.state === "syncing" && !S.gone) timer = setTimeout(() => { if (S.entry === entry) reload(); }, AGAIN_MS);
}
