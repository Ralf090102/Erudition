/* The sync line. The personal page says what is wrong and can push changed
   access files; an account's page knows synced or failed, no more. */

import {S, holds, reload} from "./state.js";
import {h, btn, doItThere} from "./dom.js";
import {when, stem} from "./format.js";
import {call} from "./server.js";
import {homeDoc} from "./rail.js";

const AGAIN_MS = 2_000;
let timer = 0, isMine = false;
holds({runs: () => isMine});
addEventListener("home-changed", () => { isMine &&= homeDoc()?.sync?.state === "syncing"; });

export const isTrouble = sync => !!sync && ["failed", "conflict", "held"].includes(sync.state);

const whyNot = sync => (sync.lines ?? []).join(". "), isHeld = sync => sync.state === "held" && sync.files.length > 0;
/* What a sync in trouble says of itself. */
export const notSynced = sync => isHeld(sync)
  ? `Not synced: ${sync.files.map(access).join(" and ")} changed ${S.elsewhere ? `on ${S.elsewhere.host}` : "here"} and ${sync.files.length === 1 ? "waits" : "wait"} for your word.`
  : whyNot(sync) ? `Not synced: ${whyNot(sync)}.` : "Not synced.";

export function syncLine(sync, key = "sync") {
  if (!sync || sync.state === "off") return h("p", {class: "small muted"}, "This vault isn't synced.");
  if (sync.state === "syncing") return h("p", {class: "small muted"}, "Syncing…");
  /* It sends the files as they are shown: other files, another control. */
  const version = sync.state === "held" ? sync.version : "";
  const now = version && S.elsewhere ? doItThere() : btn("Sync now", () => syncNow(version), version ? `${key} ${version}` : key, isTrouble(sync) ? "" : "text");
  if (!isTrouble(sync)) return h("p", {class: "small muted"}, `Synced ${when(sync.at)} `, now);
  return h("div", {class: "trouble"}, h("p", {class: "bad small"}, notSynced(sync)),
    isHeld(sync) && /; |\. /.test(whyNot(sync)) ? h("p", {class: "small muted"}, `${whyNot(sync)}.`) : null,
    isHeld(sync) && !S.elsewhere ? h("p", {class: "small muted"}, "“Sync now” sends them to your other machines, where they decide what each account may see.") : null, now);
}
/* "the list of machines and accounts (System/machines.toml)" */
const access = path => `${/lock/i.test(stem(path)) ? "the approved access list" : "the list of machines and accounts"} (${path})`;

async function syncNow(version) {
  const said = await call("/api/sync", version ? {push_access: version} : {});
  isMine = !said.error;
  reload();
}
/* While a sync runs, the view that saw it asks again; a view left before
   then is not the one loaded again. */
export function watch(sync) {
  clearTimeout(timer);
  const entry = S.entry;
  if (sync?.state === "syncing" && !S.gone) timer = setTimeout(() => { if (S.entry === entry) reload(); }, AGAIN_MS);
}
