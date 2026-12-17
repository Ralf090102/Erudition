/* What the whole page shares. A view keeps its own answers in its own file;
   what a person opened, typed or waits for is here, so a redraw keeps it. */

export const S = {
  key: null, thread: null, out: false, gone: false, loadedAt: null,
  route: {name: "home", arg: "", params: new URLSearchParams()}, entry: null, restore: null,
  home: null, all: new Set(), open: new Set(), focus: null,
  changes: 0,
};
export const UNDO_MS = 6_000;
export const $ = id => document.getElementById(id);

let drawer = () => {}, loader = () => {};
export const onDraw = (draw, load) => { drawer = draw; loader = load; };
export const draw = () => drawer();
export const reload = refresh => loader(refresh);
export const say = text => { if (!S.out) $("said").textContent = text; };

/* --- addresses: the view and what it shows, in the address's hash --- */

const encoded = path => path.split("/").map(encodeURIComponent).join("/");
const decoded = text => { try { return decodeURIComponent(text); } catch { return text; } };
const VIEWS = ["thread", "note", "search", "memories"];

export function address(name, arg = "", params = {}) {
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value)).toString();
  return `#/${name === "home" ? "" : name}${arg ? `/${encoded(arg)}` : ""}${query ? `?${query}` : ""}`;
}
export function routeOf(hash) {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?", 2);
  const [name, ...rest] = path.split("/");
  return {name: VIEWS.includes(name) ? name : "home", arg: rest.map(decoded).join("/"), params: new URLSearchParams(query)};
}
