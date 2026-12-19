/* Everything that waits on you, grouped by kind, maybe for one project
   (the address's `project`). v17/06 builds it; until then it says so. */

import {h} from "./dom.js";

export function view(el) {
  el.append(h("p", {class: "muted"}, "Not built yet. Home lists what waits on you."));
}
export const title = () => "Waiting on you";
