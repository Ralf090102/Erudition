/* The page's look: the account's theme in light and dark, its accent, and
   whether it follows the system. The server derives every colour; this only
   puts them on the page, as `light-dark()` pairs the browser picks between. */

import {S} from "./state.js";
import {call, read, seenFrom} from "./server.js";

const ROLE_VARS = {
  canvas: "canvas", surface: "surface", text: "text", textMuted: "text-muted", border: "border", input: "input",
  accent: "accent", accentForeground: "accent-fg", accentSurface: "accent-surface", accentFill: "accent-fill",
  accentFillForeground: "accent-fill-fg", focus: "focus", error: "error",
  codeBackground: "code-bg", changeBackground: "change-bg", searchMatchBackground: "match-bg",
  panel: "panel", panelText: "panel-text", panelMuted: "panel-muted", panelAccent: "panel-accent", rule: "rule", ok: "ok",
  contextConversation: "ctx-conversation", contextToolResults: "ctx-tools", contextServers: "ctx-servers",
  contextMemory: "ctx-memory", contextSystem: "ctx-system",
  panelContextConversation: "panel-ctx-conversation", panelContextToolResults: "panel-ctx-tools",
  panelContextServers: "panel-ctx-servers", panelContextMemory: "panel-ctx-memory", panelContextSystem: "panel-ctx-system",
};
const SAVE_WAIT_MS = 150;
/* Only colours are kept, and only for this tab's login: server.js drops them
   with its key, so another account logging in here gets none of them. */
let waiting = null, queued = {}, askers = [], sending = Promise.resolve();

export function apply(answer) {
  if (!answer?.look) return;
  if (answer.elsewhere !== undefined) seenFrom(answer.elsewhere);
  S.look = answer.look;
  S.settings = {...S.settings, ...answer.settings};
  paint(answer.look.palettes, S.settings.appearance, S.settings.motion);
  try { sessionStorage.setItem("look", JSON.stringify([answer.look.palettes, S.settings.appearance, S.settings.motion])); } catch { /* Blocked storage. */ }
}
function paint({light, dark}, appearance, motion) {
  const root = document.documentElement;
  for (const [role, name] of Object.entries(ROLE_VARS)) root.style.setProperty(`--${name}`, `light-dark(${light[role]}, ${dark[role]})`);
  root.style.colorScheme = appearance === "light" || appearance === "dark" ? appearance : "light dark";
  root.dataset.motion = motion ?? "system";
}
export const shown = () => { document.documentElement.dataset.ready = ""; };
/* This tab's last look at once, Motion with the colours, then the server's.
   The page shows when the server has answered or can't: a missing answer
   keeps the last look. */
export async function load() {
  try {
    const [palettes, appearance, motion] = JSON.parse(sessionStorage.getItem("look"));
    paint(palettes, appearance, motion);
    S.settings = {...S.settings, motion};
  } catch { /* None kept, or blocked. */ }
  try {
    apply(await read("/api/look", {}));
  } finally {
    shown();
  }
}
/* Many changes in a row (dragging the colour picker) are sent as one, and
   one save at a time, so the last answer to arrive is the newest. Everyone
   who asked is `told` what came of it. A day or night that is saved ends what
   the rail says of one that wasn't (`S.unkept`), wherever it was chosen. */
export function change(changes, told) {
  queued = {...queued, ...changes};
  askers.push(told);
  clearTimeout(waiting);
  waiting = setTimeout(() => {
    const sent = queued, asked = askers;
    [queued, askers] = [{}, []];
    sending = sending.then(async () => {
      const answer = await call("/api/settings", sent);
      if (!answer.error) apply(answer);
      if (!answer.error && "appearance" in sent) S.unkept = null;
      asked.forEach(tell => tell(answer));
    });
  }, SAVE_WAIT_MS);
}
/* Reduced in Settings, or asked for by the system: "On" never outranks the
   system, so with reduced motion asked for nothing moves (DIRECTION.md). */
export const reduced = () => S.settings?.motion === "reduced" || matchMedia("(prefers-reduced-motion: reduce)").matches;
