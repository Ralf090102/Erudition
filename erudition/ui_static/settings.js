/* Settings, with its tab in the address (`#/settings/<tab>`). v17/09 builds
   it; until then the look and the one setting are on Home. */

import {h} from "./dom.js";

export function view(el) {
  el.append(h("p", {class: "muted"}, "Not built yet. Appearance and the setting to open this page in new threads are on Home."));
}
export const title = () => "Settings";
