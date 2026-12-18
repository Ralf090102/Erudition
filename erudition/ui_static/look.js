/* The page's look: the account's theme in light and dark, its accent, and
   whether it follows the system. The server derives every colour; this only
   puts them on the page, as `light-dark()` pairs the browser picks between. */

import {S} from "./state.js";
import {call} from "./server.js";

const ROLE_VARS = {
  canvas: "canvas", surface: "surface", text: "text", textMuted: "text-muted", border: "border", input: "input",
  accent: "accent", accentForeground: "accent-fg", accentSurface: "accent-surface", focus: "focus", error: "error",
  codeBackground: "code-bg", changeBackground: "change-bg", searchMatchBackground: "match-bg",
  contextSetup: "ctx-setup", contextConversation: "ctx-conversation", contextNotes: "ctx-notes",
};
const SAVE_WAIT_MS = 150;
let saving = null, queued = {};

export function apply(answer) {
  if (!answer?.look) return;
  S.look = answer.look;
  S.settings = {...S.settings, ...answer.settings};
  const root = document.documentElement, {light, dark} = answer.look.palettes;
  for (const [role, name] of Object.entries(ROLE_VARS)) root.style.setProperty(`--${name}`, `light-dark(${light[role]}, ${dark[role]})`);
  const appearance = S.settings.appearance;
  root.style.colorScheme = appearance === "light" || appearance === "dark" ? appearance : "light dark";
  root.dataset.ready = "";
}
/* The first look comes before the first view, so the page never shows the
   default one first. A missing answer keeps the default. */
export async function load() {
  apply(await call("/api/look", {}));
}
/* Many changes in a row (dragging the colour picker) are sent as one. */
export function change(changes, told) {
  queued = {...queued, ...changes};
  clearTimeout(saving);
  saving = setTimeout(async () => {
    const sent = queued;
    queued = {};
    const answer = await call("/api/settings", sent);
    if (!answer.error) apply(answer);
    told(answer.error ?? null);
  }, SAVE_WAIT_MS);
}
export const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
