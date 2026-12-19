/* Settings (D12, T11): the look and how the page behaves, kept for this
   account on this machine. Six tabs across the full width, the tab in the
   address (`#/settings/<tab>`), so a tab can be linked and Back works.
   Appearance, Home and Context window change settings; Account and access,
   Machines and About only show what the server gives. */

import {S, address, drawSoon} from "./state.js";
import {h} from "./dom.js";
import {homeDoc, homeFailed, refresh} from "./rail.js";

const TABS = [["appearance", "Appearance"], ["home", "Home"], ["context", "Context window"],
  ["access", "Account and access"], ["machines", "Machines"], ["about", "About"]];
const tabOf = route => TABS.find(([slug]) => slug === route.arg) ?? TABS[0];
const V = {tabbed: null};

/* --- the view --- */

export function load() {
  refresh();
}
/* A tab chosen from the bar keeps the focus on the bar, not on the title. */
export function enter(route) {
  if (V.tabbed && S.restore) S.restore.focus = `tab ${V.tabbed}`;
  V.tabbed = null;
  load(route);
}
export function view(el, route) {
  const [shown, name] = tabOf(route);
  el.append(h("nav", {class: "settings-tabs", "aria-label": "Settings"}, TABS.map(([slug, word]) => h("a", {href: address("settings", slug),
    "aria-current": slug === shown ? "page" : null, "data-k": `tab ${slug}`, onclick: () => { V.tabbed = slug; }}, word))),
  h("section", {class: "settings-tab", "aria-labelledby": "settings-tab"}, h("h2", {id: "settings-tab", class: "unseen"}, name)));
}
export const ready = () => !!(homeDoc() || homeFailed());
export const title = () => "Settings";
export function band() {
  return {back: [["Home", address("home")]], name: "Settings"};
}
addEventListener("home-changed", () => { if (S.route.name === "settings") drawSoon(); });
