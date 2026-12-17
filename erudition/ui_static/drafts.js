/* What waits for the owner: drafts of Log lines, and on the home screen the
   checks, changes and machines too. An action on a draft leaves the list at
   once and is sent when its undo time is over, or when the page is left. The
   server moves only a draft whose line is still the one shown here. */

import {S, UNDO_MS, draw, reload} from "./state.js";
import {h, btn, muted, tag, cut, limited, noteLink, copyButton, stateText, card} from "./dom.js";
import {plain, unlinked, shortDay, moment} from "./format.js";
import {call} from "./server.js";
import {notify, toasts, alsoShow} from "./toasts.js";

const MAX_ITEMS = 8, MAX_BESIDE = 3;
const D = {waiting: [], done: new Set(), ticked: new Set(), edit: null, told: new Map(), listed: []};

const hidden = id => D.done.has(id) || D.waiting.some(action => action.items.some(item => item.id === id));
export const needs = home => (home.needs_you.items ?? []).filter(item => item.kind !== "draft" || !hidden(item.id));

/* --- the cards --- */

export function needsCard(home) {
  const panel = home.needs_you, items = needs(home), drafts = items.filter(item => item.kind === "draft");
  const [shown, more] = limited("needs", items.filter(item => item.kind !== "draft"), MAX_ITEMS);
  D.listed = drafts;
  return card("needs", h("h2", {}, items.length ? `Waiting for you, ${items.length}` : "Waiting for you"),
    panel.state !== "ok" ? stateText(panel, "needs") : items.length ? [bulkBar(drafts), drafts.map(item => draftItem(item, drafts.length > 1)),
      shown.map(item => needItem(item, home)), more] : h("p", {class: "muted"}, "Nothing is waiting for you."));
}
/* Beside a thread its project's drafts come first. */
export function draftsCard(found, project) {
  const own = item => item.project === project ? 0 : 1;
  const drafts = found.filter(item => !hidden(item.id)).sort((a, b) => own(a) - own(b));
  const [shown, more] = limited("drafts", drafts, MAX_BESIDE);
  D.listed = shown;
  return drafts.length ? card("needs", h("h2", {}, drafts.length > 1 ? `Waiting for you, ${drafts.length}` : "Waiting for you"),
    bulkBar(shown), shown.map(item => draftItem(item, shown.length > 1)), more) : null;
}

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
  if (box) box.checked = D.ticked.has(item.id);
  return h("div", {class: "item"},
    h("p", {class: "small muted"}, h("label", {class: "pick"}, box, item.project || "Draft"), tag(item.account), ", ", noteLink(item.note, shortDay(item.date))),
    D.edit?.id === item.id ? editor(item) : [cut(`draft ${item.id}`, "", plain(item.what), item.outcome ? h("span", {class: "muted"}, ` → ${plain(item.outcome)}`) : null),
      h("div", {class: "acts"},
        btn("Approve", () => act("approve", [item]), `approve ${item.id}`, "main"),
        btn("Edit", () => { D.edit = {id: item.id, what: unlinked(item.what), outcome: unlinked(item.outcome)}; S.focus = `what ${item.id}`; draw(); }, `edit ${item.id}`),
        btn("Discard", () => act("discard", [item]), `discard ${item.id}`))],
    D.told.has(item.id) ? h("p", {class: "bad small", role: "status"}, D.told.get(item.id)) : null);
}
function editor(item) {
  const field = (name, label) => {
    const input = h("input", {type: "text", "data-k": `${name} ${item.id}`, "aria-label": label, oninput: event => { D.edit[name] = event.target.value; }});
    input.value = D.edit[name];
    return h("label", {class: "small"}, label, input);
  };
  const close = () => { D.edit = null; S.focus = `edit ${item.id}`; draw(); };
  const save = event => {
    event.preventDefault();
    if (!D.edit.what.trim()) {
      D.told.set(item.id, "Say what happened.");
      S.focus = `what ${item.id}`;
      return draw();
    }
    const same = D.edit.what === unlinked(item.what) && D.edit.outcome === unlinked(item.outcome);
    const text = [D.edit.what, D.edit.outcome].map(part => part.replaceAll("→", "->").trim()).filter(Boolean).join(" → ");
    act("approve", [item], same ? {} : {[item.id]: text});
  };
  return h("form", {class: "edit", onsubmit: save, onkeydown: event => { if (event.key === "Escape") close(); }},
    field("what", "What happened"), field("outcome", "Outcome"),
    h("div", {class: "acts"}, h("button", {class: "main", "data-k": `save ${item.id}`}, "Save and approve"), btn("Cancel", close, `cancel ${item.id}`)));
}
function bulkBar(drafts) {
  const ticked = drafts.filter(item => D.ticked.has(item.id));
  return ticked.length ? h("div", {class: "bulk"}, `${ticked.length} selected:`, btn("Approve", () => act("approve", ticked), "bulk approve", "main"),
    btn("Discard", () => act("discard", ticked), "bulk discard")) : null;
}

/* --- acting --- */

function act(verb, items, edits = {}) {
  const ids = items.map(item => item.id), next = D.listed[D.listed.findIndex(item => item.id === ids.at(-1)) + 1];
  const action = {verb, items, edits, sent: false};
  action.timer = setTimeout(() => send(action), UNDO_MS);
  D.waiting.push(action);
  ids.forEach(id => { D.ticked.delete(id); D.told.delete(id); });
  if (ids.includes(D.edit?.id)) D.edit = null;
  S.focus = next ? `${verb} ${next.id}` : `undo ${ids[0]}`;
  draw();
}
function undo(action) {
  clearTimeout(action.timer);
  D.waiting = D.waiting.filter(other => other !== action);
  S.focus = `${action.verb} ${action.items[0].id}`;
  draw();
}
async function send(action, leaving = false) {
  clearTimeout(action.timer);
  action.sent = true;
  toasts();
  const ids = action.items.map(item => item.id);
  const said = await call("/api/drafts", {approve: action.verb === "approve" ? ids : [], discard: action.verb === "discard" ? ids : [],
    edits: action.edits, expected: Object.fromEntries(action.items.map(item => [item.id, item.line]))}, leaving);
  D.waiting = D.waiting.filter(other => other !== action);
  if (said.error) {
    ids.forEach(id => D.told.set(id, `Not saved: ${said.error}.`));
  } else {
    [...said.approved, ...said.discarded, ...said.gone].forEach(id => D.done.add(id));
    said.changed.forEach(id => D.told.set(id, "This draft changed. Read it again."));
    said.failed.forEach(({id, reason}) => D.told.set(id, `Not saved: ${reason}.`));
    if (said.gone.length) notify(said.gone.length === 1 ? "Already handled elsewhere." : `${said.gone.length} already handled elsewhere.`);
    said.warnings.forEach(text => notify(text));
  }
  draw();
  if (!S.gone) reload();
}
export const sendWaiting = () => D.waiting.filter(action => !action.sent).forEach(action => send(action, true));

alsoShow(() => D.waiting.map(action => {
  const word = action.verb === "approve" ? "Approved" : "Discarded", count = action.items.length;
  return action.sent ? {text: "Saving…"} : {text: count > 1 ? `${word} ${count} drafts.` : `${word}.`, label: "Undo",
    run: () => undo(action), key: `undo ${action.items[0].id}`};
}));
