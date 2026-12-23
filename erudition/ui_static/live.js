/* A page that is left open shows what changes (v21/25). Once a second, while
   the tab is seen and logged in, one question names every document that is
   shown with its tag, and each that has another tag by now is loaded. This is
   the one place that asks whether anything changed: a view says what it
   follows, and a document it loads by itself goes through `loading` too. */

import {S} from "./state.js";
import {question, tagOf} from "./server.js";

const EVERY_MS = 1_000, LOAD_MS = 2_000, STUCK_MS = 30_000;
const loads = new Map();
let shown = () => [], timer = 0, asking = false, atOnce = false;

/* `topics()` gives what the page shows now, each `{name, held(), load(),
   lost()}`: the document it has, how to load it, and what to do when there is
   none any more. */
export const follow = topics => { shown = topics; };

const loadOf = name => {
  if (!loads.has(name)) loads.set(name, {under: 0, at: -Infinity, failed: false, tried: undefined});
  return loads.get(name);
};
/* The answer to a load of the topic `name`, which every load of it goes
   through. `tried` is the tag that asked for a load which failed: only
   another tag asks for the next. A load that nobody answered tried nothing. */
export async function loading(name, answer) {
  const load = loadOf(name);
  load.under++;
  load.at = performance.now();
  try {
    const said = await answer;
    load.failed = !!said.error;
    if (tagOf(said) !== undefined) load.tried = load.failed ? tagOf(said) : undefined;
    else if (load.failed && !said.status) load.tried = undefined;
    return said;
  } finally {
    load.under--;
  }
}

const seen = () => document.visibilityState === "visible" && S.key && S.entry && !S.out && !S.gone;
const tag = topic => tagOf(topic.held()) ?? "";
/* Asked now, or as soon as the question that is under way is answered. */
export function askNow() {
  if (asking) atOnce = true;
  else next(0);
}
function next(wait) {
  clearTimeout(timer);
  timer = setTimeout(ask, wait);
}
async function ask() {
  let wait = EVERY_MS;
  asking = true;
  try {
    if (seen()) wait = await compare();
  } finally {
    asking = false;
    next(atOnce ? 0 : wait);
    atOnce = false;
  }
}
/* Loads what changed, and says when to ask again. A question that the server
   can't answer is a tag of its own: each document is loaded once, and its
   view says what is wrong. */
async function compare() {
  const had = new Map(shown().map(topic => [topic.name, tag(topic)]));
  const said = await question(Object.fromEntries(had));
  if (!said || !seen()) return EVERY_MS;
  const waits = shown().filter(topic => had.has(topic.name))
    .map(topic => changed(topic, had.get(topic.name), said.error ?? said.tags[topic.name]));
  return Math.min(EVERY_MS, ...waits);
}
/* What the answer means for one topic, and in how long it may be loaded. An
   answer is about the document that was named: one loaded or asked for since
   is newer. */
function changed(topic, had, now) {
  const load = loadOf(topic.name), since = performance.now() - load.at;
  if (tag(topic) !== had || load.under && since < STUCK_MS) return EVERY_MS;
  if (now === "") {
    if (had) topic.lost();
    return EVERY_MS;
  }
  if (now === load.tried || now === had && !load.failed) return EVERY_MS;
  if (since < LOAD_MS) return LOAD_MS - since;
  load.tried = now;
  topic.load();
  return EVERY_MS;
}
next(EVERY_MS);
