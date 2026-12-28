/* Waiting on you, in `/api/home`'s order (R7): a thread that stopped to
   ask, a source that couldn't be read, failed checks, the access change, a
   version to install, blocked projects, quiet machines, drafts. Home shows at most five of a
   kind in two columns (`waitingPart`); the `waiting` route shows every
   item, grouped by kind, and only one project's when the address names it
   (`#/waiting?project=Bakery`, the project's name as the items give it).

   A thread that waits is opened in T3 Code by its `link`; Erudition never
   answers for the user. The first such button is the view's one filled
   button, unless Home's panel already holds it. Drafts act as drafts.js
   says. */

import {S, address, drawSoon} from "./state.js";
import {h, muted, bad, stateText, failed, doItThere} from "./dom.js";
import {needs, needItem, draftItem, bulkBar, editsWithout, isEdited, isHandled, listing, held} from "./drafts.js";
import {homeDoc, homeFailed, notUpToDate, refresh} from "./rail.js";
import {installing, updatePart} from "./health.js";
import {t3Link} from "./format.js";

const KINDS = {
  question: ["A thread stopped to ask", "Threads that stopped to ask"],
  error: ["Couldn't read", "Sources that couldn't be read"],
  check: ["Check failed", "Checks that failed"],
  access: ["Access change", "Access changes"],
  update: ["Update", "Updates"],
  blocked: ["Blocked", "Blocked projects"],
  machine: ["Machine quiet", "Quiet machines"],
  draft: ["Draft Log line", "Draft Log lines"],
};
const ORDER = Object.keys(KINDS), SHOWN = 5;
const ASKING = / is waiting on your answer$/;

const ok = panel => !!panel && panel.state !== "error" && panel.state !== "off" && Array.isArray(panel.items);
/* What waits, less the drafts acted on here. */
const visible = panel => panel.items.filter(item => item.kind !== "draft" || !isHandled(item.id));
export const total = home => ok(home?.waiting) && Number.isInteger(home.waiting.total) ? Math.max(0, home.waiting.total - held()) : null;
/* What is typed for a draft that is gone; with a note that can't be read, whether it is gone isn't known. */
const ownerless = home => editsWithout(needs(home).filter(item => item.kind === "draft"), !needs(home).some(item => item.kind === "error"));
const kindLabel = (kind, number) => h("p", {class: kind === "question" ? "kind mono accent" : "kind mono muted"},
  h("span", {class: "n muted", "aria-hidden": "true"}, String(number).padStart(2, "0")), KINDS[kind]?.[0] ?? kind);

/* The waiting thread's question in its words, or the sentence that stands
   for it when T3 Code doesn't give them. */
export const asked = item => item.question ? `\u201c${item.question}\u201d` : item.title;
export function openInT3(item, filled) {
  const link = t3Link(item.link);
  return link ? h("a", {class: filled ? "button filled" : "button", href: link, target: "_blank", rel: "noreferrer",
    "data-k": `open in t3 ${item.thread}`}, "Open in T3 Code") : h("p", {class: "small"}, "Answer it in T3 Code");
}
function questionItem(item, number, filled) {
  const thread = item.title.replace(ASKING, "");
  return h("div", {class: "item question"}, kindLabel("question", number),
    h("p", {class: "title"}, h("a", {href: address("thread", item.thread), "data-k": `asked ${item.thread}`}, asked(item))),
    h("p", {class: "small muted"}, [item.project, item.question ? thread : null].filter(Boolean).join(" \u00b7 ") || null),
    openInT3(item, filled));
}

/* Each item as an `li`, numbered from `start`; `filled` says whether the
   first question takes the view's one filled button. */
function items(list, home, filled, start = 1) {
  const drafts = list.filter(item => item.kind === "draft");
  let first = filled;
  return list.map((item, at) => {
    const number = start + at;
    if (item.kind === "question") {
      const one = questionItem(item, number, first && !!t3Link(item.link));
      if (t3Link(item.link)) first = false;
      return h("li", {}, one);
    }
    if (item.kind === "update") return h("li", {}, h("div", {class: "item"}, kindLabel("update", number), updatePart(home.update, "waiting")));
    if (item.kind === "access") return h("li", {}, needItem(item, home, kindLabel("access", number), S.elsewhere ? doItThere() : null),
      S.elsewhere ? null : h("a", {class: "button", href: address("settings", "access"), "data-k": "access waits"}, "Look at it"));
    return h("li", {}, item.kind === "draft" ? draftItem(item, drafts.length > 1, kindLabel("draft", number))
      : needItem(item, home, kindLabel(item.kind, number)));
  });
}

/* --- Home's part --- */

/* `skip` is the thread Home's panel shows waiting; `error` why `/api/home`
   couldn't be read at all; `filled` whether the list may take the view's
   one filled button, which the panel holds when it can open T3 Code. */
export function waitingPart(home, error, skip = null, filled = !skip) {
  const panel = home?.waiting, count = total(home);
  const head = h("div", {class: "head"}, h("h2", {id: "needs-title", class: "section-label"}, "Waiting on you"),
    count ? h("a", {class: "mono muted", href: address("waiting"), "data-k": "all waiting"}, `All ${count}`) : null);
  const part = (...body) => h("section", {id: "needs", class: "waiting rt", "aria-labelledby": "needs-title", "aria-busy": home || error ? null : "true"}, head, body);
  if (!home) return part(error ? bad(`This part couldn't be read: ${error}.`) : skeleton());
  if (!ok(panel)) return part(stateText(panel ?? {state: "error", message: null}, "needs"));
  const shown = visible(panel).filter(item => !(item.kind === "question" && item.thread === skip));
  const kept = ORDER.flatMap(kind => shown.filter(item => item.kind === kind)
    .filter((item, at) => at < SHOWN || item.kind === "draft" && isEdited(item.id)));
  const drafts = kept.filter(item => item.kind === "draft");
  listing(drafts);
  const gone = ownerless(home);
  const onlyAbove = shown.length < visible(panel).length;
  return part(installing(home), gone, bulkBar(drafts), kept.length ? h("ol", {class: "items"}, items(kept, home, filled))
    : gone.length ? null : h("p", {class: "muted"}, onlyAbove ? "Only the thread above waits on you." : "Nothing waits on you."));
}
function skeleton() {
  return h("ol", {class: "items", "aria-hidden": "true"}, [1, 2, 3, 4].map(() => h("li", {}, h("div", {class: "slot"},
    h("i", {class: "skeleton short"}), h("i", {class: "skeleton"}), h("i", {class: "skeleton half"})))));
}

/* --- the route --- */

/* Every item: the questions from `waiting`, which never cuts them, and the
   rest from `needs_you`, which holds every item uncut. */
function every(home) {
  const questions = ok(home.waiting) ? home.waiting.items.filter(item => item.kind === "question") : [];
  return [...questions, ...needs(home)].sort((a, b) => ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind));
}
const projectOf = item => item.project?.name ?? item.project ?? null;
const ofProject = (item, project) => projectOf(item) === project || item.note?.path === project;

export const load = () => refresh();
export function view(el, route) {
  const home = homeDoc();
  if (!home) {
    el.append(...[homeFailed() ? failed("Waiting on you couldn't be loaded.", `${homeFailed()}.`, load) : muted("Loading")].flat());
    return;
  }
  const project = route.params.get("project");
  if (!ok(home.needs_you)) {
    el.append(...[stateText(home.needs_you ?? {state: "error", message: null}, "waiting")].flat().filter(Boolean));
    return;
  }
  const list = every(home).filter(item => !project || ofProject(item, project));
  const drafts = list.filter(item => item.kind === "draft");
  listing(drafts);
  let start = 1;
  const groups = ORDER.map(kind => [kind, list.filter(item => item.kind === kind)]).filter(([, found]) => found.length).map(([kind, found]) => {
    const drawn = items(found, home, kind === "question", start);
    start += found.length;
    return h("section", {class: "kind-group", "aria-labelledby": `kind-${kind}`},
      h("h2", {id: `kind-${kind}`, class: "section-label"}, `${KINDS[kind][1]}, ${found.length}`), h("ol", {class: "items"}, drawn));
  });
  el.append(...[
    notUpToDate(), project ? h("p", {class: "small muted only"}, `Only ${project}. `, h("a", {href: address("waiting"), "data-k": "every project"}, "Show every project")) : null,
    installing(home), ownerless(home), bulkBar(drafts),
    groups.length ? h("div", {class: "waiting-all"}, groups) : h("p", {class: "muted"}, project ? `Nothing waits on you for ${project}.` : "Nothing waits on you."),
  ].flat(Infinity).filter(Boolean));
}
export const ready = () => !!(homeDoc() || homeFailed());
export const title = route => route.params.get("project") ? `Waiting on you, ${route.params.get("project")}` : "Waiting on you";
export const band = () => ({back: [["Home", address("home")]], name: "Waiting on you"});
addEventListener("home-changed", () => { if (S.route.name === "waiting") drawSoon(); });
