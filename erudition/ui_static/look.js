/* The page's look: the account's theme in light and dark, its accent, and
   whether it follows the system. The server derives every colour; this only
   puts them on the page, as `light-dark()` pairs the browser picks between. */

import {S} from "./state.js";
import {call} from "./server.js";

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
  /* 0.17's bar roles, answered by contextSystem and contextMemory until v17/13. */
  contextSetup: "ctx-setup", contextNotes: "ctx-notes",
};
const SAVE_WAIT_MS = 150;
/* Only colours are kept, and only for this tab's login: another account
   logging in here gets none of them. */
const kept = () => `look ${S.key}`;
let waiting = null, queued = {}, sending = Promise.resolve();

export function apply(answer) {
  if (!answer?.look) return;
  S.look = answer.look;
  S.settings = {...S.settings, ...answer.settings};
  paint(answer.look.palettes, S.settings.appearance);
  document.documentElement.dataset.motion = S.settings.motion ?? "system";
  try { sessionStorage.setItem(kept(), JSON.stringify([answer.look.palettes, S.settings.appearance])); } catch { /* Blocked storage. */ }
}
function paint({light, dark}, appearance) {
  const root = document.documentElement;
  for (const [role, name] of Object.entries(ROLE_VARS)) root.style.setProperty(`--${name}`, `light-dark(${light[role]}, ${dark[role]})`);
  root.style.colorScheme = appearance === "light" || appearance === "dark" ? appearance : "light dark";
}
export const shown = () => { document.documentElement.dataset.ready = ""; };
/* This tab's last look at once, then the server's. The page shows when the
   server has answered or can't: a missing answer keeps the last look. */
export async function load() {
  try { paint(...JSON.parse(sessionStorage.getItem(kept()))); } catch { /* None kept, or blocked. */ }
  try {
    apply(await call("/api/look", {}));
  } finally {
    shown();
  }
}
/* Many changes in a row (dragging the colour picker) are sent as one, and
   one save at a time, so the last answer to arrive is the newest. */
export function change(changes, told) {
  queued = {...queued, ...changes};
  clearTimeout(waiting);
  waiting = setTimeout(() => {
    const sent = queued;
    queued = {};
    sending = sending.then(async () => {
      const answer = await call("/api/settings", sent);
      if (!answer.error) apply(answer);
      told(answer.error ?? null);
    });
  }, SAVE_WAIT_MS);
}
/* Reduced in Settings, or asked for by the system: "On" never outranks the
   system, so with reduced motion asked for nothing moves (DIRECTION.md). */
export const reduced = () => S.settings?.motion === "reduced" || matchMedia("(prefers-reduced-motion: reduce)").matches;
