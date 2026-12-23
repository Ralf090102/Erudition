/* The rail's "Add to inbox". Enter holds the line for its undo time, then it
   is sent; a second line, signing out or the page closing sends it sooner,
   and its undo goes with it. A line keeps its id until it is changed, and the
   server writes an id once, so asking again is safe. */

import {S, $, UNDO_MS} from "./state.js";
import {call} from "./server.js";
import {reason} from "./dom.js";
import {notify, withdraw} from "./toasts.js";
import {sheet} from "./rail.js";
import {close as closePeek} from "./peek.js";

const LONGEST = 500, COUNTED_FROM = 400;
const field = $("capture-text"), left = $("capture-left");
const sending = new Map();
let held = null, returned = null, failures = 0, closed = false;

function count() {
  const room = LONGEST - field.value.length;
  left.hidden = field.value.length <= COUNTED_FROM;
  left.textContent = left.hidden ? "" : room < 0 ? `${-room} too many` : `${room} left`;
}
field.addEventListener("input", () => {
  if (field.value.trim() !== returned?.text) returned = null;
  count();
});

$("capture").addEventListener("submit", event => {
  event.preventDefault();
  const text = field.value.trim();
  if (closed || S.out || !text || field.value.length > LONGEST) return;
  if (held) send(held);
  const line = held = {id: returned?.id ?? crypto.randomUUID(), text};
  returned = null;
  line.toast = notify("Added to inbox", "Undo", () => undo(line));
  line.timer = setTimeout(() => send(line), UNDO_MS);
  field.value = "";
  count();
  sheet(false);
});

function undo(line) {
  clearTimeout(line.timer);
  held = null;
  putBack(line);
  closePeek();
  sheet(true);
  field.focus();
}
/* At the start, before what was typed since; the caret stays where it was. */
function putBack(line) {
  const typed = field.value.trimStart();
  field.setRangeText(typed ? `${line.text} ` : line.text, 0, field.value.length - typed.length, "preserve");
  returned = typed ? null : line;
  count();
}

function send(line, leaving = false) {
  clearTimeout(line.timer);
  held = null;
  withdraw(line.toast);
  sending.set(line, answered(line, leaving).then(said => {
    sending.delete(line);
    if (S.out) return;
    if (said.error) {
      failures++;
      putBack(line);
      notify(`Not added to the inbox: ${reason(said.error)}.`);
    } else {
      said.warnings.forEach(text => notify(text));
    }
  }));
}
/* Without an answer the line may have been written, so it is asked for once
   more before that counts as a failure. */
async function answered(line, leaving) {
  const said = await ask(line, leaving);
  return said.error && !(said.status >= 400) ? ask(line, leaving) : said;
}
const ask = ({id, text}, leaving) => call("/api/capture", {id, text}, leaving);

/* The page is closing or its login is replaced: every line not known to have
   arrived goes out in a request that outlives the page. */
export function sendLeaving() {
  for (const line of sending.keys()) ask(line, true);
  if (held) send(held, true);
}
/* For signing out: sends what is held and waits for every answer, those of
   lines entered meanwhile too. When all arrived the field takes no more, as
   the key they would go out with is about to end. */
export async function allArrived() {
  const before = failures;
  while (held || sending.size) {
    if (held) send(held);
    await Promise.all(sending.values());
  }
  closed = failures === before && !S.out;
  return closed;
}
export const reopen = () => { closed = false; };
