/* What waits for the owner: drafts of Log lines, and on Home and the
   `waiting` route the checks, changes and machines too (waiting.js lays
   them out). An action on a draft leaves the list at once and is sent when
   its undo time is over, or when the page is left. The server moves only a
   draft whose line is still the one shown here. */

import {S, $, UNDO_MS, draw, drawSoon, reload, edits, here, holds, open, isChanged, say} from "./state.js";
import {h, btn, muted, tag, cut, limited, noteLink, copyButton, card, field, editForm, failure, GONE} from "./dom.js";
import {plain, few, unlinked, shortDay, moment} from "./format.js";
import {call} from "./server.js";
import {notify, toasts, alsoShow} from "./toasts.js";

const MAX_BESIDE = 3, ANSWER_MS = 5_000;
const D = {waiting: [], done: new Set(), ticked: new Set(), told: new Map(), listed: [], closed: false, parting: false};

holds({typed: () => D.waiting.some(action => Object.keys(action.edits).length), waits: () => D.waiting.length > 0});
const hidden = id => D.done.has(id) || D.waiting.some(action => action.items.some(item => item.id === id));
const editOf = id => edits.get(`draft ${id}`);
export const isEdited = id => !!editOf(id);
/* Approved or discarded here: it leaves every list at once. */
export const isHandled = hidden;
export const needs = home => (home.needs_you.items ?? []).filter(item => item.kind !== "draft" || !hidden(item.id));
/* The drafts shown now, in order: an action moves the focus to the next. */
export const listing = drafts => { D.listed = drafts; };

/* --- the items --- */

/* Beside a thread its project's drafts come first. */
export function draftsCard(found, project, known) {
  const own = item => item.project === project ? 0 : 1;
  const drafts = found.filter(item => item.kind === "draft" && !hidden(item.id)).sort((a, b) => own(a) - own(b));
  const unread = found.filter(item => item.kind !== "draft");
  const [shown, more] = limited("drafts", drafts, MAX_BESIDE, item => !!editOf(item.id)), gone = editsWithout(drafts, known && !unread.length);
  D.listed = shown;
  return drafts.length || gone.length || unread.length ? card("needs", h("h2", {}, drafts.length > 1 ? `Waiting for you, ${drafts.length}` : "Waiting for you"),
    gone, bulkBar(shown), shown.map(item => draftItem(item, shown.length > 1)), more, unread.map(item => needItem(item, {}))) : null;
}

/* The open edits whose draft isn't in the list; `known` says the list could be read. */
export const editsWithout = (drafts, known) => [...edits.values()].filter(edit => edit.kind === "draft" && !drafts.some(item => item.id === edit.id))
  .map(edit => h("div", {class: "item"}, editForm(edit, {back: "title", told: known ? GONE : null}, fields(edit))));

/* `label` is the item's kind as waiting.js names it, `last` what stands under
   the rest. What a check or a
   source says is Erudition's own text, which may speak of "this machine". */
export function needItem(item, home, label = null, last = null) {
  const key = [item.kind, item.title, item.account].join(" ");
  const bad = item.kind === "check" || item.kind === "error", blocked = item.kind === "blocked", says = bad ? here : text => text;
  const more = [
    item.kind === "check" ? `Checked ${moment(item.checked_at)}.` : null,
    item.kind === "machine" && item.checked_at ? `Last report ${moment(item.checked_at)}.` : null,
    item.fix && !item.command ? `Fix: ${says(item.fix)}` : null,
  ].filter(Boolean).join(" ");
  return h("div", {class: bad ? "item failed" : "item"}, label,
    h("p", {class: "title"}, item.note ? noteLink(item.note, item.title) : says(item.title), tag(item.account)),
    item.detail ? cut(key, "small muted lines", blocked ? plain(item.detail) : says(item.detail)) : null,
    more ? muted(more) : null,
    item.command ? h("p", {class: "command"}, h("code", {}, item.command), " ",
      S.elsewhere || !item.host || item.host === home.host ? copyButton(item.command, `copy ${key}`, item.host) : null) : null, last);
}
export function draftItem(item, several, label = null) {
  const box = several && h("input", {type: "checkbox", "data-k": `tick ${item.id}`, "aria-label": `Select the draft: ${plain(item.what).slice(0, 60)}`,
    onchange: event => { event.target.checked ? D.ticked.add(item.id) : D.ticked.delete(item.id); draw(); }});
  const edit = editOf(item.id);
  if (box) box.checked = D.ticked.has(item.id);
  return h("div", {class: "item"}, label,
    h("p", {class: "small muted"}, h("label", {class: "pick"}, box, item.project || "Draft"), tag(item.account), ", ", noteLink(item.note, shortDay(item.date))),
    edit ? editor(item, edit) : [cut(`draft ${item.id}`, "", plain(item.what), item.outcome ? h("span", {class: "muted"}, ` → ${plain(item.outcome)}`) : null),
      h("div", {class: "acts"},
        btn("Approve", () => act("approve", [item]), `approve ${item.id}`),
        btn("Edit", () => open(`draft ${item.id}`, textOf(item), {kind: "draft", id: item.id, line: item.line, changed: false}), `edit ${item.id}`),
        btn("Discard", () => act("discard", [item]), `discard ${item.id}`))],
    D.told.has(item.id) ? h("p", {class: "bad small", role: "status"}, D.told.get(item.id)) : null);
}
const textOf = item => ({what: unlinked(item.what), outcome: unlinked(item.outcome)});
const fields = edit => [["what", "What happened"], ["outcome", "Outcome"]].map(([name, label]) => h("label", {class: "small"}, label, field(edit, name, label)));
function editor(item, edit) {
  return editForm(edit, {save: () => act("approve", [item]), word: "Save and approve", back: `edit ${item.id}`},
    edit.changed ? [muted("It now reads:"), h("p", {class: "small quote"}, [item.what, item.outcome].filter(Boolean).map(plain).join(" → "))] : null, fields(edit));
}
export function bulkBar(drafts) {
  const ticked = drafts.filter(item => D.ticked.has(item.id));
  const own = ticked.map(item => item.id).join(" ");
  return ticked.length ? h("div", {class: "bulk"}, `${ticked.length} selected:`, btn("Approve", () => act("approve", ticked), `bulk approve ${own}`),
    btn("Discard", () => act("discard", ticked), `bulk discard ${own}`)) : null;
}

/* --- acting --- */

/* An open edit shows the words that it was opened with, until it says how the
   draft reads now. */
function lineShown(item) {
  const edit = editOf(item.id);
  return edit && !edit.changed ? edit.line : item.line;
}
/* What is typed goes out with an approval. The edit comes back with the draft. */
function act(verb, items) {
  if (D.closed) return notify("Signing out: this draft waits here.");
  const ids = items.map(item => item.id), next = D.listed[D.listed.findIndex(item => item.id === ids.at(-1)) + 1];
  const texts = verb === "approve" ? items.map(item => editOf(item.id)).filter(Boolean) : [], empty = texts.find(edit => !edit.now.what.trim());
  if (empty) {
    D.told.set(empty.id, "Say what happened.");
    S.focus = `what ${empty.key}`;
    return draw();
  }
  const typed = texts.filter(edit => { const own = textOf(items.find(item => item.id === edit.id)); return edit.now.what !== own.what || edit.now.outcome !== own.outcome; });
  const action = {verb, items, sent: false, edited: ids.map(editOf).filter(Boolean),
    edits: Object.fromEntries(typed.map(edit => [edit.id, [edit.now.what, edit.now.outcome].map(part => part.replaceAll("→", "->").trim()).filter(Boolean).join(" → ")])),
    expected: Object.fromEntries(items.map(item => [item.id, lineShown(item)]))};
  action.timer = setTimeout(() => send(action), UNDO_MS);
  D.waiting.push(action);
  ids.forEach(id => { D.ticked.delete(id); D.told.delete(id); edits.delete(`draft ${id}`); });
  S.focus = next ? `${verb} ${next.id}` : `undo ${ids[0]}`;
  draw();
}
function putBack(action, ids) {
  action.edited.filter(edit => isChanged(edit) && ids.includes(edit.id) && !edits.has(edit.key)).forEach(edit => edits.set(edit.key, edit));
}
function undo(action) {
  const [{id}] = action.items;
  clearTimeout(action.timer);
  D.waiting = D.waiting.filter(other => other !== action);
  putBack(action, action.items.map(item => item.id));
  S.focus = editOf(id) ? `what draft ${id}` : `${action.verb} ${id}`;
  draw();
}
function send(action, leaving = false) {
  clearTimeout(action.timer);
  action.sent = true;
  action.arrived = deliver(action, leaving);
}
function asked({verb, items, edits, expected}, leaving) {
  const ids = items.map(item => item.id);
  return call("/api/drafts", {approve: verb === "approve" ? ids : [], discard: verb === "discard" ? ids : [], edits, expected}, leaving);
}
/* What became of a draft stands beside it. In a view that doesn't show it, it
   is said at the foot, by some of its words. */
const isDrawn = id => [`approve ${id}`, `what draft ${id}`].some(key => $("app").querySelector(`[data-k="${CSS.escape(key)}"]`));
const named = items => items.length > 2 ? `${few(items[0].what)} and ${items.length - 1} more` : items.map(item => few(item.what)).join(" and ");
function tellElsewhere(action) {
  const away = action.items.filter(({id}) => D.told.has(id) && !isDrawn(id));
  for (const why of new Set(away.map(({id}) => D.told.get(id)))) {
    const items = away.filter(({id}) => D.told.get(id) === why);
    notify(why === MAYBE ? `${named(items)}: ${why}` : `${named(items)} still ${items.length > 1 ? "wait" : "waits"}. ${why}`);
  }
}
const MAYBE = failure("Not saved", {isLost: true});
/* The words typed for one that is gone stand in the views that show drafts. */
function tellGone(action, ids) {
  const items = action.items.filter(({id}) => ids.includes(id)), typed = ids.filter(id => action.edits[id] && !isDrawn(id)).map(id => action.edits[id]);
  const text = `${items.length > 1 ? `${items.length} already` : "Already"} handled elsewhere: ${named(items)}.`;
  typed.length ? notify(text, "Copy your text", () => copy(typed.join("\n"))) : notify(text);
}
async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    say("Copied.");
  } catch {
    notify("Couldn't copy. Your text is on Home.");
  }
}
/* Whether every draft of the action is handled now, here or elsewhere. */
async function deliver(action, leaving) {
  toasts();
  const ids = action.items.map(item => item.id);
  const said = await asked(action, leaving);
  D.waiting = D.waiting.filter(other => other !== action);
  if (said.error) {
    putBack(action, ids);
    ids.forEach(id => D.told.set(id, failure("Not saved", said)));
  } else {
    [...said.approved, ...said.discarded, ...said.gone].forEach(id => D.done.add(id));
    putBack(action, [...said.changed, ...said.failed.map(({id}) => id), ...said.gone]);
    said.gone.map(editOf).filter(Boolean).forEach(edit => { edit.isGone = true; });
    said.changed.forEach(id => {
      D.told.set(id, "This draft changed. Read it again.");
      if (editOf(id)) editOf(id).changed = true;
    });
    said.failed.forEach(({id, reason}) => D.told.set(id, `Not saved: ${reason}.`));
    said.warnings.forEach(text => notify(text));
  }
  drawSoon();
  if (said.gone?.length) tellGone(action, said.gone);
  tellElsewhere(action);
  if (!S.gone && !D.parting) reload();
  return !said.error && !said.changed.length && !said.failed.length;
}
/* Drafts approved or discarded here that the server hasn't counted yet:
   the tab's title leaves them out, as Waiting on you does. */
export const held = () => D.waiting.reduce((sum, action) => sum + action.items.length, 0);
/* For signing out: sends what is held and waits for the answers. `kept` is ""
   once everything arrived, and then nothing more is approved or discarded, as
   the key it would go out with is about to end (`reopen` when it isn't). Else
   it says why the page should stay. A draft said to be without an answer isn't
   waited for again; `late` is what `kept` becomes once its answer is there.
   Until it is known that the page stays nothing is read again: that would
   be refused when the key ends first. */
export async function allArrived() {
  D.parting = true;
  const {kept, late} = await arrival();
  if (kept) stay();
  else D.closed = true;
  return {kept, late};
}
function stay() {
  D.closed = D.parting = false;
  if (!S.gone) reload();
}
async function arrival() {
  let arrived = true;
  for (let on; (on = D.waiting.filter(action => !action.givenUp)).length;) {
    on.filter(action => !action.sent).forEach(action => send(action));
    const late = new Promise(done => setTimeout(done, ANSWER_MS, null));
    const answers = await Promise.race([Promise.all(on.map(action => action.arrived)), late]);
    if (!answers) {
      const silent = on.filter(action => D.waiting.includes(action));
      silent.forEach(action => { action.givenUp = true; });
      const answered = await Promise.all(on.filter(action => !silent.includes(action)).map(action => action.arrived));
      const refused = arrived && answered.every(Boolean) ? "" : UNSAVED;
      return {kept: `${drafts(silent)} sent: no answer within ${ANSWER_MS / 1000} seconds. ${refused}`.trim(),
        late: Promise.all(silent.map(action => action.arrived)).then(all => all.every(Boolean) ? refused : UNSAVED)};
    }
    arrived &&= answers.every(Boolean);
  }
  return {kept: arrived ? "" : UNSAVED};
}
const UNSAVED = "A draft wasn't saved. It is back on Home, with the reason.";
const drafts = actions => {
  const count = actions.reduce((sum, action) => sum + action.items.length, 0);
  return count > 1 ? `${count} drafts weren't` : "A draft wasn't";
};
export const reopen = stay;
/* The page is closing or its login is replaced. What was sent and has no
   answer goes out once more, in a request that outlives the page: the first
   may never have left, and a draft that was handled stays as it is. */
export const sendWaiting = () => D.waiting.forEach(action => action.sent ? asked(action, true) : send(action, true));

alsoShow(() => D.waiting.map(action => {
  const word = action.verb === "approve" ? "Approved" : "Discarded", count = action.items.length;
  return action.sent ? {text: "Saving…", key: `saving ${action.items[0].id}`} : {text: count > 1 ? `${word} ${count} drafts.` : `${word}.`, label: "Undo",
    run: () => undo(action), key: `undo ${action.items[0].id}`};
}));
