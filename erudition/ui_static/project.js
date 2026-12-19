/* A project's view, its note's path in the address. v17/11 builds it; until
   then it is the note reader on the project's note. */

import note from "./note.js";

export const load = (_, refresh) => note.load(refresh);
export const enter = () => note.enter();
export function view(el) {
  el.append(...[note.view()].flat(Infinity).filter(Boolean));
}
export const ready = () => note.ready();
export const title = () => `${note.title()}, project`;
export const band = () => ({});
