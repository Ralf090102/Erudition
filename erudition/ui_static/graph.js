/* A project's links as a graph, drawn inside the project view's Links band.
   v17/12 builds it; until then the band has no picture. */

import {h} from "./dom.js";

export function view(el) {
  el.append(h("p", {class: "muted"}, "Not built yet."));
}
