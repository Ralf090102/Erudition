/* What waits for the owner: drafts of Log lines, and on the home screen the
   checks, changes and machines too. An action on a draft leaves the list at
   once and is sent when its undo time is over, or when the page is left. The
   server moves only a draft whose line is still the one shown here. */

import {S, UNDO_MS, draw, drawSoon, reload, edits, open, isChanged} from "./state.js";
import {h, btn, muted, tag, cut, limited, noteLink, copyButton, stateText, card, field, editForm, GONE} from "./dom.js";
import {plain, unlinked, shortDay, moment} from "./format.js";
import {call} from "./server.js";
import {notify, toasts, alsoShow} from "./toasts.js";

const MAX_ITEMS = 8, MAX_BESIDE = 3;
const D = {waiting: [], done: new Set(), ticked: new Set(), told: new Map(), listed: []};

const hidden = id => D.done.has(id) || D.waiting.some(action => action.items.some(item => item.id === id));
const editOf = id => edits.get(`draft ${id}`);
export const needs = home => (home.needs_you.items ?? []).filter(item => item.kind !== "draft" || !hidden(item.id));

/* --- the cards --- */

export function needsCard(home) {
  const panel = home.needs_you, items = needs(home), drafts = items.filter(item => item.kind === "draft");
  const [shown, more] = limited("needs", items.filter(item => item.kind !== "draft"), MAX_ITEMS);
  const gone = editsWithout(drafts, panel.state === "ok");
  D.listed = drafts;
  return card("needs", h("h2", {}, items.length ? `Waiting for you, ${items.length}` : "Waiting for you"),
    gone,
    panel.state !== "ok" ? stateText(panel, "needs") : items.length ? [bulkBar(drafts), drafts.map(item => draftItem(item, drafts.length > 1)),
      shown.map(item => needItem(item, home)), more] : gone.length ? null : h("p", {class: "muted"}, "Nothing is waiting for you."));
}
/* Beside a thread its project's drafts come first. */
export function draftsCard(found, project, known) {
  const own = item => item.project === project ? 0 : 1;
  const drafts = found.filter(item => !hidden(item.id)).sort((a, b) => own(a) - own(b));
  const [shown, more] = limited("drafts", drafts, MAX_BESIDE, item => !!editOf(item.id)), gone = editsWithout(drafts, known);
  D.listed = shown;
  return drafts.length || gone.length ? card("needs", h("h2", {}, drafts.length > 1 ? `Waiting for you, ${drafts.length}` : "Waiting for you"),
    gone, bulkBar(shown), shown.map(item => draftItem(item, shown.length > 1)), more) : null;
}

/* The open edits whose draft isn't in the list; `known` says the list could be read. */
const editsWithout = (drafts, known) => [...edits.values()].filter(edit => edit.kind === "draft" && !drafts.some(item => item.id === edit.id))
  .map(edit => h("div", {class: "item"}, editForm(edit, {back: "title", told: known ? GONE : null}, fields(edit))));

function needItem(item, home) {
  const key = [item.kind, item.title, item.account].join(" ");
  const bad = item.kind === "check" || item.kind === "error", blocked = item.kind === "blocked";
  const more = [
    item.kind === "check" ? `Checked ${moment(item.checked_at)}.` : null,
    item.kind === "machine" && item.checked_at ? `Last report ${moment(item.checked_at)}.` : null,
    item.fix && !item.command ? `Fix: ${item.fix}` : null,
  ].filter(Boolean).join(" ");
  return h("div", {class: "item"},
    h("p", {class: bad ? "bad" : ""}, item.note ? noteLink(item.note, item.title) : item.title, tag(item.account)),
    item.detail ? cut(key, "small muted lines", blocked ? plain(item.detail) : item.detail) : null,
    more ? muted(more) : null,
    item.command ? h("p", {class: "command"}, h("code", {}, item.command), " ",
      !item.host || item.host === home.host ? copyButton(item.command, `copy ${key}`) : null) : null);
}
function draftItem(item, several) {
  const box = several && h("input", {type: "checkbox", "data-k": `tick ${item.id}`, "aria-label": `Select the draft: ${plain(item.what).slice(0, 60)}`,
    onchange: event => { event.target.checked ? D.ticked.add(item.id) : D.ticked.delete(item.id); draw(); }});
  const edit = editOf(item.id);
  if (box) box.checked = D.ticked.has(item.id);
  return h("div", {class: "item"},
    h("p", {class: "small muted"}, h("label", {class: "pick"}, box, item.project || "Draft"), tag(item.account), ", ", noteLink(item.note, shortDay(item.date))),
    edit ? editor(item, edit) : [cut(`draft ${item.id}`, "", plain(item.what), item.outcome ? h("span", {class: "muted"}, ` → ${plain(item.outcome)}`) : null),
      h("div", {class: "acts"},
        btn("Approve", () => act("approve", [item]), `approve ${item.id}`, "main"),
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
function bulkBar(drafts) {
  const ticked = drafts.filter(item => D.ticked.has(item.id));
  return ticked.length ? h("div", {class: "bulk"}, `${ticked.length} selected:`, btn("Approve", () => act("approve", ticked), "bulk approve", "main"),
    btn("Discard", () => act("discard", ticked), "bulk discard")) : null;
}

/* --- acting --- */

/* What is typed goes out with an approval, for the draft as it was when the
   typing began or as it was shown since. The edit comes back with the draft. */
function act(verb, items) {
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
    expected: Object.fromEntries(items.map(item => [item.id, texts.find(edit => edit.id === item.id && !edit.changed)?.line ?? item.line]))};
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
async function send(action, leaving = false) {
  clearTimeout(action.timer);
  action.sent = true;
  toasts();
  const ids = action.items.map(item => item.id);
  const said = await call("/api/drafts", {approve: action.verb === "approve" ? ids : [], discard: action.verb === "discard" ? ids : [],
    edits: action.edits, expected: action.expected}, leaving);
  D.waiting = D.waiting.filter(other => other !== action);
  if (said.error) {
    putBack(action, ids);
    ids.forEach(id => D.told.set(id, `Not saved: ${said.error}.`));
  } else {
    [...said.approved, ...said.discarded, ...said.gone].forEach(id => D.done.add(id));
    putBack(action, [...said.changed, ...said.failed.map(({id}) => id), ...said.gone]);
    said.changed.forEach(id => {
      D.told.set(id, "This draft changed. Read it again.");
      if (editOf(id)) editOf(id).changed = true;
    });
    said.failed.forEach(({id, reason}) => D.told.set(id, `Not saved: ${reason}.`));
    if (said.gone.length) notify(said.gone.length === 1 ? "Already handled elsewhere." : `${said.gone.length} already handled elsewhere.`);
    said.warnings.forEach(text => notify(text));
  }
  drawSoon();
  if (!S.gone) reload();
}
/* Drafts approved or discarded here that the server hasn't counted yet:
   the tab's title leaves them out, as Waiting on you does. */
export const held = () => D.waiting.reduce((sum, action) => sum + action.items.length, 0);
export const sendWaiting = () => D.waiting.filter(action => !action.sent).forEach(action => send(action, true));

alsoShow(() => D.waiting.map(action => {
  const word = action.verb === "approve" ? "Approved" : "Discarded", count = action.items.length;
  return action.sent ? {text: "Saving…", key: `saving ${action.items[0].id}`} : {text: count > 1 ? `${word} ${count} drafts.` : `${word}.`, label: "Undo",
    run: () => undo(action), key: `undo ${action.items[0].id}`};
}));
