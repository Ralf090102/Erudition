/* Compacting a thread now (D7): a plain button, what it would free beside
   it, and what the compaction should keep. One request at a time; after
   T3 Code took it, the thread's compactions say whether it came. */

import {draw, drawSoon, say} from "./state.js";
import {h, reason} from "./dom.js";
import {tokens} from "./format.js";
import {call} from "./server.js";

const WAIT_MS = 5 * 60_000, WATCHING = ["asked", "unsure"];
const SAYS = {sending: "Asking T3 Code\u2026", asked: "Compaction asked", done: "Compacted", none: "No compaction seen",
  unsure: "T3 Code took long to answer; the compaction may still come"};
const kept = new Map();
const of = id => {
  if (!kept.has(id)) kept.set(id, {state: "idle", text: ""});
  return kept.get(id);
};

/* `thread` is `{thread, compactions}`: its id and how often it compacted so
   far. `frees` is the tokens compacting would free, when known. */
export function compactControl(thread, frees) {
  const asked = of(thread.thread), busy = ["sending", ...WATCHING].includes(asked.state);
  const text = h("input", {type: "text", maxlength: 500, "data-k": "compact text", "aria-label": "What the compaction should keep, if anything",
    placeholder: "What to keep, if anything", oninput: event => { asked.text = event.target.value; }});
  text.value = asked.text;
  return h("form", {class: "compact", onsubmit: event => { event.preventDefault(); compactNow(thread); }}, text,
    h("button", {"data-k": "compact", "aria-disabled": busy ? "true" : null}, "Compact"),
    frees ? h("span", {class: "frees mono muted"}, `Frees ${tokens(frees)}`) : null,
    asked.state === "idle" ? null : h("p", {class: asked.state === "refused" ? "bad small" : "small muted"}, asked.state === "refused" ? asked.reason : SAYS[asked.state]));
}

async function compactNow({thread, compactions}) {
  const asked = of(thread);
  if (asked.state === "sending" || WATCHING.includes(asked.state)) return;
  const from = asked.latest ?? compactions ?? 0;
  Object.assign(asked, {state: "sending", from});
  draw();
  const said = await call("/api/compact", {thread, instructions: asked.text.trim()});
  if (said.asked) {
    Object.assign(asked, {state: said.unsure ? "unsure" : "asked", from, text: "", timer: setTimeout(() => {
      if (!WATCHING.includes(asked.state)) return;
      asked.state = "none";
      say("No compaction seen.");
      drawSoon();
    }, WAIT_MS)});
    say(said.unsure ? "T3 Code took long to answer; the compaction may still come." : "Compaction asked.");
  } else {
    Object.assign(asked, {state: "refused", reason: `${reason(said.refused ?? said.error)}.`});
  }
  draw();
}

/* Each answer about the thread: the count a press starts from, since the
   drawn form may be older while redraws wait for typing; and a compaction
   since the one asked for ends the wait. */
export function seen(thread, compactions) {
  const asked = of(thread);
  asked.latest = compactions ?? 0;
  if (!WATCHING.includes(asked.state) || asked.latest <= asked.from) return;
  clearTimeout(asked.timer);
  asked.state = "done";
  say("Compacted.");
}
