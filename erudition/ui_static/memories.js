/* What agents remember: read, correct, delete, bring back. A correction
   goes out with the version it was made from, so a newer text is shown and
   never overwritten unseen. With less than 1100 px of room each stands in a
   fold of a list; from there on (room.js) the list stands at the left and what
   is chosen in it at the right, in full. */

import {S, $, address, answered, draw, drawSoon, say, edits, holds, inOrder, isOpen, open, routeOf, sending, saved, passFocus, drawAnswer, here} from "./state.js";
import {h, btn, title, muted, bad, fold, row, tag, failed, failure, field, editForm, stateText, GONE} from "./dom.js";
import {dayOf, shortDay, moment, plain, plural, unique} from "./format.js";
import {call, read} from "./server.js";
import {loading, dropNow, STALE} from "./live.js";
import {notify} from "./toasts.js";
import {homeDoc, refresh} from "./rail.js";
import {besideTo, isInSight, isWide} from "./room.js";

/* `changes` counts what is done here: an answer from before it is older than
   it. `doc` is the list as the server said it last, `at` that count then. */
const M = {doc: null, at: 0, changes: 0, text: "", list: null, trash: [], problems: [], error: null, asking: null, told: null, new: null, marking: false, unmarked: null, markedAt: null};
/* What there is to tidy (v21/15): `doc` is what the server said last, `given`
   what is shown of it, `whose` the threads it was last drawn for, `keeps`
   which Keep it is from. */
const T = {doc: null, at: 0, given: null, error: null, whose: null, keeps: inOrder()};
const TIDY = "/api/memory-tidy", ENOUGH_DAYS = 60;
/* What is chosen in the wide form's list. `row` is the key of the row it was
   chosen at, since a memory that is new stands in the list twice, and `name`
   what the address calls it. `own` says that a person chose it, and not the
   view: only then it stands in the address and is an open fold in the narrow
   form. `order` is the list as it was drawn last, `instead` what was chosen
   before it went, `isAnew` whether the view is to choose as when it opens,
   `fold` the fold that was opened last when `row` was chosen, `wide` the form
   that was drawn last, and `words` the word in the field. */
const C = {row: null, name: null, own: false, order: [], instead: null, isAnew: false, fold: null, wide: null, words: ""};
async function change(path, body) {
  M.changes++;
  try { return await call(path, body); } finally { M.changes++; }
}

/* Whether there is anything new. After something was done it is asked with
   `call`, since what is said of that comes after the answer. */
async function ask(answer = read("/api/memories", {})) {
  const from = M.changes, said = await loading("memories", answer);
  if (!said || from !== M.changes || M.list && said.error && !said.status) return false;
  const text = JSON.stringify(said), isNew = text !== M.text;
  M.text = text;
  M.error = said.error ?? null;
  if (!said.error) [M.doc, M.at, M.list, M.trash, M.new, M.problems] = [said, from, said.memories, said.trash, said.new ?? null, said.problems ?? []];
  return isNew;
}
async function bring(limit = undefined) {
  const ids = () => [...M.list ?? [], ...M.new?.items ?? []].map(({id}) => id), before = ids();
  if (!await ask(read("/api/memories", {}, limit))) return;
  const there = new Set(ids());
  if (before.every(id => there.has(id))) drawSoon();
  else dropNow();
}
export async function load() {
  await Promise.all([bring(), loadTidy()]);
}
/* Whether there is anything new to tidy, or to say of it. What was known of
   the sessions stands while the server looks through them again. */
async function askTidy(answer = read(TIDY, {})) {
  const from = M.changes, said = await loading("memory-tidy", answer);
  if (!said || from !== M.changes || T.given && said.error && !said.status) return false;
  const was = JSON.stringify([T.given, T.error]);
  T.error = said.error ?? null;
  if (!said.error) [T.doc, T.at, T.given] = [said, from, said.state === "reading" && T.given?.state === "ready" ? {...said, state: "ready", unopened: T.given.unopened, untold: T.given.untold} : said];
  return JSON.stringify([T.given, T.error]) !== was;
}
async function loadTidy(limit = undefined) {
  if (await askTidy(read(TIDY, {}, limit))) drawSoon();
}
const held = ({doc, at}) => doc && at !== M.changes ? STALE : doc;
const follows = () => [{name: "memories", held: () => held(M), load: bring, lost() {}}, {name: "memory-tidy", held: () => held(T), load: loadTidy, lost() {}}];
function enter() {
  const name = S.route.params.get("open"), row = name && name === C.name ? C.row : null, isFresh = !S.restore?.asLeft;
  if (name && isFresh && foldOf(name)) openLast(foldOf(name));
  Object.assign(C, {row, name, own: !!name, instead: null, isAnew: false, fold: name ? lastFold() : null, wide: null, words: S.route.params.get("with") ?? ""});
  load();
}

/* --- the address: what a person chose, and the word in the field --- */

/* It takes the entry's place, so Back leaves the view at once. A browser
   refuses many of these in a row, so it waits for the last move, unless the
   view is about to go. The page loads itself anew only once it is written, and
   nothing here listens for "pagehide", which is app.js's alone. */
const SETTLED_MS = 300;
let writing = 0;
function writeSoon() {
  const {entry} = S;
  clearTimeout(writing);
  writing = setTimeout(() => { writing = 0; if (S.entry === entry) write(); }, SETTLED_MS);
}
function write() {
  const to = address("memories", "", {open: C.own && C.name, with: C.words.trim() && C.words});
  if (to === location.hash) return;
  history.replaceState(history.state, "", to);
  S.route = routeOf(location.hash);
}
function writeNow() {
  if (!writing) return;
  writing = clearTimeout(writing);
  if (S.route.name === "memories") write();
}
holds({settles: () => writing > 0});
addEventListener("click", event => { if (event.target.closest?.("a")) writeNow(); }, true);
addEventListener("focusout", ({target, relatedTarget}) => { if (relatedTarget && target.closest(".list") && !relatedTarget.closest(".list")) writeNow(); }, true);

/* What an address names is a fold in the narrow form, but for a decision. */
const foldOf = name => ({tidy: "to tidy", trash: "trash"})[name] ?? (name.startsWith("decision-") ? null : `memory ${name}`);
const nameOfFold = key => ({"to tidy": "tidy", trash: "trash"})[key] ?? key.replace(/^memory /, "");
const openFolds = () => [...S.open].filter(key => /^(memory .+|to tidy|trash)$/.test(key));
const lastFold = () => openFolds().at(-1) ?? null;
function openLast(key) {
  S.open.delete(key);
  S.open.add(key);
}
/* A project's place is Claude Code's folder name for it; one outside the
   home folder starts with the path's dash ("-code-garden"), not a word. */
export const placeName = where => where === "vault" ? "In your notes" : where.replace(/^-+/, "") || where;
/* A memory's group: the project its folder's sessions work on, when the
   server names one, else its place. */
const groupOf = memory => memory.project?.path ?? memory.where;
const groupName = memory => memory.project?.name ?? placeName(memory.where);
export const newest = count => M.list && [...M.list].sort((a, b) => b.modified.localeCompare(a.modified)).slice(0, count);
export const total = () => M.list?.length ?? 0;
export const problem = () => M.error;

/* --- changing --- */

/* `at` says where on the page something was pressed: "" in the list, "same "
   or "unopened " in To tidy, whose keys start with it. What was pressed there
   is answered once it is known what is left to tidy. `not` is what wasn't
   done when it fails, and `id` null when a toast was pressed. Only a delete
   closes its question: another one may have been opened meanwhile. */
async function act(path, body, {id, not, changed = "This changed meanwhile.", edit = null, at = ""}, done) {
  const asked = path === "delete" ? M.asking : null;
  if (edit) sending(edit);
  const said = await change(`/api/memories/${path}`, body), isChanged = said.state === "changed";
  await Promise.all([askAgain(), at ? askTidyAgain() : null]);
  if (!at) loadTidy();
  if (edit) answered(edit, said);
  if (M.asking === asked) M.asking = null;
  if (said.state === "done") {
    M.told = null;
    done(said);
    said.warnings.forEach(text => notify(text));
  } else {
    const text = isChanged ? changed : said.state === "refused" ? "This can't be changed here."
      : failure(not, said, said.error ?? said.warnings?.[0] ?? "the file is in use");
    if (edit) Object.assign(edit, {told: text, changed: edit.changed || isChanged});
    else answer(id && at + id, text);
  }
  drawAnswer(edit);
}
const askAgain = () => ask(call("/api/memories", {})), askTidyAgain = () => askTidy(call(TIDY, {}));
/* What went wrong is said once, where it was pressed: under the thing whose
   key is `id`, or as a toast when a toast was pressed, the person has left the
   view or the thing is gone. */
function answer(id, text) {
  M.told = null;
  say("");
  if (id && S.route.name === "memories") M.told = {id, text, isSaid: false};
  else notify(text);
}
const bringBack = (undo, {id = null, at = "", to = null} = {}) => act("undo", {undo},
  {id, not: "Not undone", changed: "Not undone: another memory has its name now.", at}, () => {
    notify("It is back.");
    if (to) passFocus(to, undo);
  });
const remove = (memory, at) => act("delete", {id: memory.id, version: memory.version}, {id: memory.id, not: "Not deleted", changed: "Not deleted: it changed meanwhile.", at},
  ({undo}) => passFocus(notify("Deleted.", "Undo", () => bringBack(undo, {at, to: at && `${at}delete ${memory.id}`})), memory.id));
/* Text typed since the save is for the version it made, if that is still the
   one that stands there. */
const isOwn = (memory, edit) => memory.text.trim() === edit.sent?.text.trim();
const save = (memory, edit) => act("change", {id: memory.id, version: edit.changed || isOpen(edit) && isOwn(memory, edit) ? memory.version : edit.version, text: edit.now.text}, {id: memory.id, not: "Not saved", edit, at: edit.at}, () => {
  const now = M.list.find(other => other.id === memory.id);
  if (now && isOwn(now, edit)) edit.version = now.version;
  edit.changed = false;
  saved(edit);
  passFocus(`${edit.at}edit ${memory.id}`, memory.id);
  notify("Saved.");
});
/* A group is known by its memories' ids, as the server names it. */
async function groupId(ids) {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode([...ids].sort().join("")));
  return [...new Uint8Array(hash)].map(byte => byte.toString(16).padStart(2, "0")).join("").slice(0, 16);
}
/* What the answer to a Keep or a Bring back says there is to tidy now. The
   server can have done it and not know the list: then it is the one that is
   shown, without what was kept, until the server tells it. */
function tidied(said, turn, {same, unopened, kept}) {
  const {given} = T;
  if (!T.keeps.isNews(turn)) return;
  T.given = said.state === "done" ? {...given, same, unopened, kept} : said.state === "reading" && given.state === "ready" ? {...said, state: "ready", unopened, untold: given.untold} : said;
  T.error = null;
}
/* The focus goes to the button of the same kind that comes next. */
async function keep(ids, key) {
  const buttons = [...document.querySelectorAll(`[data-k^="${SAME}keep "], [data-k^="${UNOPENED}keep "]`)].map(button => button.dataset.k), at = buttons.indexOf(key);
  const turn = T.keeps.ask(), said = await change("/api/memory-keep", {id: ids.length > 1 ? await groupId(ids) : ids[0], keep: true});
  if (said.error) {
    await Promise.all([askAgain(), askTidyAgain()]);
    answer(key, failure("Not kept", said));
  } else {
    M.told = null;
    const isOne = ids.length === 1, {same, unopened, kept} = T.given;
    T.given.unopened = unopened.filter(id => !isOne || id !== ids[0]);
    tidied(said, turn, {same: same.filter(group => isOne || group !== ids), unopened: T.given.unopened, kept: kept + 1});
    passFocus(buttons[at + 1] ?? buttons[at - 1] ?? "fold to tidy", key);
  }
  drawAnswer();
}
async function keepNone() {
  const turn = T.keeps.ask(), said = await change("/api/memory-keep", {all: true, keep: false});
  M.told = null;
  if (said.error) answer("bring back", failure("Not brought back", said));
  else tidied(said, turn, {...T.given, kept: 0});
  draw();
}

/* --- drawing --- */

const body = text => text.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n+/, "");
const editOf = memory => edits.get(`memory ${memory.id}`);
function told(id) {
  if (M.told?.id !== id) return null;
  if (!M.told.isSaid) say(M.told.text);
  M.told.isSaid = true;
  return h("p", {class: "bad small"}, M.told.text);
}

/* A name made of a file's words joined by `_` reads as words:
   "feedback_no_trailers" is "Feedback no trailers" (R12). A hyphen is
   written in words too ("follow-up"), so a name with hyphens stays. */
export const nameOf = title => /^[\p{L}\p{N}]+(?:_+[\p{L}\p{N}]+)+(?:\.md)?$/u.test(title)
  ? (words => words.charAt(0).toUpperCase() + words.slice(1))(title.replace(/\.md$/i, "").replace(/_+/g, " ")) : title;
/* The other places that hold the same memory, word for word. */
const sameText = memory => `${memory.title}\n${body(memory.text).trim()}`;
const copiesOf = memory => [...new Set(M.list.filter(other => other.id !== memory.id && groupOf(other) !== groupOf(memory) && sameText(other) === sameText(memory)).map(groupName))];

/* --- new since you last looked (D17) --- */

/* When an item happened, as a moment: a decision's day counts to its end,
   since the server compares decisions by day; a time without a zone is UTC. */
function instant(item) {
  if (/^\d{4}-\d{2}-\d{2}$/.test(item.at)) {
    const [year, month, day] = item.at.split("-").map(Number);
    return new Date(year, month - 1, day + 1);
  }
  return new Date(/(Z|[+-]\d{2}:?\d{2})$/.test(item.at) ? item.at : `${item.at}Z`);
}
const two = n => String(Math.abs(n)).padStart(2, "0");
function withZone(date) {
  const offset = -date.getTimezoneOffset();
  return `${dayOf(date)}T${two(date.getHours())}:${two(date.getMinutes())}:${two(date.getSeconds())}${offset < 0 ? "-" : "+"}${two(Math.trunc(offset / 60))}:${two(offset % 60)}`;
}
const newItems = () => [...(M.new?.items ?? [])].sort((a, b) => instant(b) - instant(a));
const isDay = at => /^\d{4}-\d{2}-\d{2}$/.test(at);
/* The mark is the newest memory shown, so whatever was saved after the list
   was drawn stays new, and the newest decision day shown, since a decision
   has no time. With only decisions shown, the memory mark is that day's
   start. */
async function markSeen(items) {
  if (M.marking) return;
  const memory = items.find(item => !isDay(item.at)), decision = items.find(item => isDay(item.at));
  const at = memory ? (/(Z|[+-]\d{2}:?\d{2})$/.test(memory.at) ? memory.at : withZone(instant(memory)))
    : withZone(new Date(...decision.at.split("-").map((n, i) => Number(n) - (i === 1 ? 1 : 0))));
  [M.marking, M.unmarked] = [true, null];
  draw();
  const said = await change("/api/seen", decision ? {at, decided: decision.at} : {at});
  M.marking = false;
  if (said.error) {
    M.unmarked = said.isLost ? `${said.error}.` : `Couldn't mark them seen: ${said.error.replace(/\.$/, "")}.`;
  } else {
    [M.new, M.markedAt, M.text] = [{items: [], total: 0, days: M.new?.days}, said.marked_at, ""];
    C.isAnew = !C.own || !C.name || C.name.startsWith("decision-");
    S.all.delete(NEW);
    S.focus = C.wide ? null : "title";
    refresh();
  }
  draw();
}
const sinceWhen = () => {
  const mark = M.new?.marked_at ?? M.markedAt;
  return mark ? `New since ${moment(mark)}` : `New in the last ${plural(M.new?.days, "day")}`;
};
/* The mark is one moment for all of them, also for those that aren't listed. */
const markButton = (items, cls) => btn(M.marking ? "Marking…" : M.new.total > 1 ? `Mark all ${M.new.total} seen` : "Mark 1 seen", () => markSeen(items), "mark seen", cls);
const notListed = () => Math.max(0, (M.new?.total ?? 0) - newItems().length);
const unmarked = () => M.unmarked ? h("p", {class: "bad small", role: "status"}, M.unmarked) : null;
const isUnread = () => !!M.new?.state && M.new.state !== "ok";
/* A word in brackets right after a decision's day is said beside it. */
const besideDay = (day, aside) => aside ? `${day} (${aside})` : day;
function newSince() {
  const items = newItems();
  if (isUnread()) return h("section", {id: "new", class: "card"}, h("h2", {class: "section-label"}, sinceWhen()), stateText(M.new, "new"));
  if (!items.length) return null;
  return h("section", {id: "new", class: "card"}, h("div", {class: "row"}, h("h2", {class: "section-label"}, sinceWhen()), markButton(items)),
    unmarked(),
    h("ul", {class: "bare new-list"}, items.map(item => h("li", {},
      h("span", {class: "mono muted"}, item.kind === "decision" ? "Decision" : "Memory"),
      h("a", {class: "title", href: item.kind === "decision" ? address(item.side ? "note" : "project", item.path) : address("memories", "", {open: item.id}),
        "data-k": `new ${item.kind} ${item.id ?? item.path} ${item.title}`}, nameOf(item.title)),
      h("span", {class: "small muted"}, [item.project, isDay(item.at) ? besideDay(shortDay(item.at), item.aside) : moment(instant(item).toISOString())].filter(Boolean).join(" · "))))),
    notListed() ? muted(`and ${notListed()} more`) : null);
}

function entry(memory) {
  const {id} = memory, edit = editOf(memory);
  const copies = copiesOf(memory);
  return fold(`memory ${id}`, [h("b", {}, nameOf(memory.title)), memory.description ? h("span", {class: "small muted"}, ` ${memory.description}`) : null,
    copies.length ? h("span", {class: "small muted"}, ` · also in ${copies.join(", ")}`) : null],
    [told(id), edit && !edit.at ? editor(memory, edit) : [textOf(memory), edit ? muted("You are changing it above, under To tidy.")
      : memory.writable ? actions(memory) : muted("Only the personal account can change this one.")]], {class: "memory", id: `memory-${id}`});
}
const textOf = memory => h("p", {class: "lines"}, body(memory.text).trim() || "It is empty.");
function actions(memory, at = "", more = null) {
  const {id} = memory, key = what => `${at}${what} ${id}`;
  if (M.asking === key("delete")) {
    return h("div", {class: "acts"}, "Delete this memory?", btn("Delete", () => remove(memory, at), key("sure"), "main"),
      btn(at ? "Cancel" : "Keep it", () => { M.asking = null; S.focus = key("delete"); draw(); }, key("cancel")));
  }
  return h("div", {class: "acts"}, at === UNOPENED ? null : btn("Edit", () => {
    M.told = null;
    open(`memory ${id}`, {text: memory.text}, {kind: "memory", id, title: memory.title, version: memory.version, changed: false, at});
  }, key("edit")),
    btn("Delete", () => { M.asking = key("delete"); S.focus = key("cancel"); draw(); }, key("delete")), more);
}

/* --- to tidy --- */

const SAME = "same ", UNOPENED = "unopened ";
/* The groups and the unopened ones that the list holds. */
function toTidy() {
  const held = new Map((M.list ?? []).map(memory => [memory.id, memory])), known = ids => ids.map(id => held.get(id)).filter(Boolean);
  return {same: (T.given?.same ?? []).map(ids => ({ids, memories: known(ids)})).filter(({memories}) => memories.length > 1), unopened: known(T.given?.unopened ?? [])};
}
/* When a memory is from: the day it says it was made, else its file's. */
const inYear = day => `${shortDay(day)}${day.slice(0, 4) === dayOf(new Date()).slice(0, 4) ? "" : ` ${day.slice(0, 4)}`}`;
const dated = memory => inYear(memory.text.match(/^\uFEFF?---\r?\n([\s\S]*?)\r?\n---/)?.[1].match(/^created:[ \t]*["']?(\d{4}-\d{2}-\d{2})/m)?.[1] ?? dayOf(new Date(memory.modified)));
function candidate(memory, at, more = null) {
  const {id} = memory, edit = editOf(memory);
  return h("div", {class: "candidate"}, edit?.at === at ? [h("b", {}, nameOf(memory.title)), editor(memory, edit)]
    : [fold(at + id, [h("b", {}, nameOf(memory.title)), h("span", {class: "small muted"}, ` ${groupName(memory)} · ${dated(memory)}`), tag(memory.account)], textOf(memory)),
      memory.writable ? actions(memory, at, more) : more ? h("div", {class: "acts"}, more) : null], told(at + id), more ? told(`${at}keep ${id}`) : null);
}
function group({ids, memories}) {
  const key = `${SAME}keep ${ids[0]}`;
  return h("div", {class: "item"}, row(`${ids.length} memories`, btn(ids.length === 2 ? "Keep both" : `Keep all ${ids.length}`, () => keep(ids, key), key)), told(key),
    h("div", {class: "twins"}, memories.map(memory => candidate(memory, SAME))));
}
const notOpened = memory => h("div", {class: "item"}, candidate(memory, UNOPENED, btn("Keep", () => keep([memory.id], `${UNOPENED}keep ${memory.id}`), `${UNOPENED}keep ${memory.id}`)));
/* The personal page asks every account's threads. Until the page knows who
   looks, it says what holds for both. */
const whose = () => homeDoc()?.rail?.account?.name === "personal" ? "a thread" : "this account's threads";
addEventListener("home-changed", () => { if (S.route.name === "memories" && T.whose && T.whose !== whose()) drawSoon(); });
const tidyError = () => T.error && !T.given ? [bad(`What there is to tidy couldn't be found: ${T.error.replace(/\.$/, "")}.`), h("p", {}, btn("Try again", () => loadTidy(), "tidy again"))]
  : T.error ? bad(`Not up to date: ${T.error.replace(/\.$/, "")}.`) : null;
/* A machine that keeps its sessions for less than that can't tell. */
const isShortOf = given => given.state !== "reading" && given.days < ENOUGH_DAYS;
/* All that stands under "To tidy". */
function tidyParts({same, unopened}) {
  const {given} = T, isShort = isShortOf(given);
  T.whose = whose();
  const part = (label, ...kids) => h("div", {class: "part"}, muted(label), ...kids);
  return [
    same.length ? part("Nearly the same text, or the same name", same.map(group)) : null,
    unopened.length || isShort || given.untold ? part(here(`Not known to have been opened by ${T.whose} on this machine in ${ENOUGH_DAYS} days`),
      isShort ? h("p", {}, here(`This machine keeps sessions for ${plural(given.days, "day")}, too few to tell.`))
        : given.untold ? h("p", {}, `A command that can't be read, in a thread of ${shortDay(dayOf(new Date(given.untold)))}, may have opened any of them.`)
        : [muted("A search through a whole folder, or a script, may have read one unseen."), ...unopened.map(notOpened)]) : null,
    given.kept ? h("div", {class: "acts"}, muted(`${given.kept} kept`), btn("Bring back", keepNone, "bring back", "text"), told("bring back")) : null].filter(Boolean);
}
const LOOKING = "Looking through sessions";
function tidySection(tidy) {
  const section = (...kids) => h("section", {id: "tidy", class: "card"}, ...kids);
  if (!T.given) return section(tidyError() ?? muted(LOOKING));
  const count = tidy.same.length + tidy.unopened.length, isReading = T.given.state === "reading";
  const head = [h("b", {}, count || isReading ? `To tidy, ${count}` : "Nothing to tidy."), isReading ? h("span", {class: "small muted"}, ` ${LOOKING}`) : null];
  const inside = tidyParts(tidy);
  return section(tidyError(), inside.length ? fold("to tidy", head, inside) : h("p", {}, head));
}
/* A text being changed in a group that is no longer shown goes on in the
   list, or in the wide form as what is chosen when that group was. One whose
   memory is gone stands over what is chosen (`orphans`). */
function handOver(same) {
  const shown = new Set(same.flatMap(({memories}) => memories.map(memory => memory.id)));
  for (const edit of edits.values()) {
    if (edit.kind !== "memory" || !edit.at || shown.has(edit.id)) continue;
    edit.at = "";
    S.open.add(edit.key);
    if (C.name === "tidy" && M.list.some(({id}) => id === edit.id)) Object.assign(C, {row: null, name: edit.id, own: true});
  }
}

const area = edit => field(edit, "text", `The text of ${edit.title}`, {rows: Math.min(edit.now.text.split("\n").length + 2, 20)});
const editor = (memory, edit) => editForm(edit, {save: () => save(memory, edit), back: `${edit.at}edit ${memory.id}`},
  edit.changed ? [muted("It now reads:"), h("p", {class: "lines small quote"}, memory.text), muted("Your text, which Save puts in its place:")] : null, area(edit));
function view() {
  const shown = M.list && takesForm(isWide()) ? halves() ?? drawn() : drawn();
  if (M.told && !M.told.isSaid) answer(null, M.told.text);
  return shown;
}
const HELD = "It may still be there, but it can't be read now. Your text is kept.";
const wordsNow = () => C.words.trim().toLowerCase();
const holdsWords = (...texts) => texts.some(text => text?.toLowerCase().includes(wordsNow()));
const holdsWord = memory => holdsWords(memory.title, memory.description, memory.text) || !!editOf(memory);
/* The groups of a list of memories, each with its name: the vault's first. */
function groupsOf(memories) {
  const named = new Map(memories.map(memory => [groupOf(memory), groupName(memory)]));
  return [...named.keys()].sort((a, b) => (a !== "vault") - (b !== "vault") || named.get(a).localeCompare(named.get(b)))
    .map(key => ({name: named.get(key), own: memories.filter(memory => groupOf(memory) === key)}));
}
const account = own => new Set(own.map(memory => memory.account)).size === 1 ? tag(own[0].account) : null;
function wordField() {
  const box = h("input", {type: "search", "data-k": "filter", placeholder: "Only those with…", "aria-label": "Show only memories with this text", oninput: event => { C.words = event.target.value; writeSoon(); draw(); }});
  box.value = C.words;
  return box;
}
/* What is said of the list as a whole. */
const troubles = () => [M.error ? bad(`Not up to date: ${M.error}.`) : null,
  M.problems.map(problem => bad("Some memories' projects couldn't be found. ", h("span", {class: "muted"}, problem.message))), M.doc.left_out ? bad("Not every memory is listed: one can't be read now.") : null];
/* A text whose memory is gone, to copy. */
const orphans = cls => [...edits.values()].filter(edit => edit.kind === "memory" && !M.list.some(memory => memory.id === edit.id))
  .map(edit => h("section", {class: cls}, h("h2", {}, edit.title), editForm(edit, {back: "title", told: M.doc.left_out ? HELD : GONE}, area(edit))));
const NOTHING = "Nothing yet. What agents note down for later shows here.", NONE_HOLDS = "No memory holds this text.", TRASH = "Deleted in the last 30 days";
const deleted = () => M.trash.map(gone => h("div", {class: "item"},
  h("div", {class: "row"}, h("div", {}, gone.title, h("span", {class: "small muted"}, ` ${placeName(gone.where)}, ${shortDay(dayOf(new Date(gone.deleted)))}`)), btn("Undo", () => bringBack(gone.undo, {id: gone.undo}), `undo ${gone.undo}`)), told(gone.undo)));
function drawn() {
  untell();
  if (!M.list) return [title("What agents remember"), M.error ? failed("The memories couldn't be loaded.", `${M.error}.`, load) : muted("Loading")];
  const tidy = toTidy();
  handOver(tidy.same);
  const shown = M.list.filter(holdsWord);
  return [title("What agents remember"), troubles(), newSince(), M.list.length ? [tidySection(tidy), wordField()] : null, orphans("card"),
    groupsOf(shown).map(({name, own}) => h("section", {class: "card"}, h("h2", {}, name, account(own)), own.map(entry))),
    shown.length ? null : h("p", {class: "muted"}, M.list.length ? NONE_HOLDS : NOTHING),
    M.trash.length ? h("section", {class: "card"}, fold("trash", h("b", {}, `${TRASH}, ${M.trash.length}`), deleted())) : null];
}

/* --- the wide form: the list, and what is chosen in it --- */

const NEW = "new memories", FIRST = 12;
/* Every row there is, in the list's order: `key` is its own, `name` what the
   address calls it, and `fits` whether the word in the field leaves it there. */
function rowsOf(tidy) {
  const held = new Map(M.list.map(memory => [memory.id, memory])), items = isUnread() ? [] : newItems();
  const keys = unique(items.map(item => `row new ${item.id ?? `${item.path} ${item.title}`}`));
  const news = items.map((item, at) => item.kind === "decision"
    ? {key: keys[at], name: item.id ? `decision-${item.id}` : null, group: NEW, item, title: plain(item.title), about: ["Decision", item.project, besideDay(inYear(item.at), item.aside)],
      fits: holdsWords([item.at, item.aside && `(${item.aside})`, item.title, item.why && `Why: ${item.why}`, item.beat && `Beat: ${item.beat}`].filter(Boolean).join(" "))}
    : {...ofMemory(held.get(item.id) ?? item), key: keys[at], group: NEW, item, day: item.at});
  const count = tidy.same.length + tidy.unopened.length, isLooking = !T.given && !T.error || T.given?.state === "reading";
  const isToTidy = M.list.length > 0 && (isLooking || !!T.given && !!(count || T.given.untold || T.given.kept || isShortOf(T.given)));
  return [...news,
    isToTidy ? {key: "row tidy", name: "tidy", title: count || isLooking ? "To tidy" : "Nothing to tidy", count, isLooking, tidy, fits: true} : null,
    ...groupsOf(M.list).flatMap(({name, own}) => own.map(memory => ({...ofMemory(memory), group: name}))),
    M.trash.length ? {key: "row trash", name: "trash", title: TRASH, count: M.trash.length, fits: true} : null].filter(Boolean);
}
/* One that is new and isn't in the list has no text, and says so. */
const ofMemory = memory => ({key: `row memory ${memory.id}`, name: memory.id, memory, title: nameOf(memory.title),
  about: ["Memory", memory.where ? groupName(memory) : memory.project, memory.modified ? dated(memory) : shortDay(dayOf(instant(memory)))],
  fits: memory.modified ? holdsWord(memory) : holdsWords(memory.title)});

/* The form that is drawn, true for the wide one. What a person chose is an
   open fold in the narrow form, and the fold that was opened last is what is
   chosen in the wide one, unless somebody types in another. One whose memory
   went meanwhile is still said to be open, and is passed over. */
function takesForm(wide) {
  const was = C.wide;
  C.wide = wide;
  if (was === null || was === wide) return wide;
  if (!wide) {
    const chosen = C.name && foldOf(C.name), begun = [...edits.values()].filter(edit => edit.kind === "memory" && !edit.at).map(edit => edit.key);
    for (const key of begun) S.open.add(key);
    if (chosen && (C.own || begun.includes(chosen) || M.asking === `delete ${C.name}`)) openLast(chosen);
    C.fold = C.own ? lastFold() : null;
    return wide;
  }
  const there = new Set(rowsNow().map(({name}) => name)), isThere = key => there.has(nameOfFold(key));
  const edit = edits.get(document.activeElement?.dataset.k?.replace(/^\S+ /, "")), typed = edit?.kind === "memory" ? edit.at ? "to tidy" : edit.key : null;
  const chosen = typed && isThere(typed) ? typed : lastFold() === C.fold ? null : openFolds().findLast(isThere);
  if (chosen && nameOfFold(chosen) !== C.name) {
    Object.assign(C, {row: null, name: nameOfFold(chosen), own: true, instead: null, isAnew: false});
    writeSoon();
  }
  return wide;
}
/* A choice is told by its title, which stays in the page's status only while
   its row is what the reader shows: an account that lost it would else have it
   on its page when no other one is told in its place. */
let spoken = null;
function tell({title: said}) {
  spoken = said;
  say(said);
}
function untell(shown = null) {
  if (spoken === null || spoken === shown) return;
  if ($("said").textContent === spoken) say("");
  spoken = null;
}
/* The chosen row, or null when the address names what isn't there. What went
   while it was chosen gives its place to the row that came after it, else to
   the one before, and takes it back when it is there again and nobody chose
   another. The focus goes with it (app.js), and it is told. */
function chosenOf(rows) {
  const by = new Map(rows.map(row => [row.key, row])), was = C.row, had = C.name;
  if (!C.own && !C.isAnew && by.has(C.instead?.row)) Object.assign(C, C.instead, {instead: null});
  let row = C.isAnew ? null : by.get(C.row) ?? rows.find(({name}) => name && name === C.name) ?? null;
  if (!row && (was || !had)) {
    row = (was && !C.isAnew ? besides(was, by) : null) ?? firstOf(rows);
    Object.assign(C, {instead: was && !C.isAnew ? {row: was, name: had, own: C.own} : null, name: row.name, own: false});
  }
  C.isAnew = false;
  C.order = rows.map(({key}) => key);
  if (!row) return null;
  C.row = row.key;
  if (!was || was === row.key) return row;
  const at = document.activeElement;
  S.focus = at?.closest(".list") ? row.key : at?.closest(".reader") ? "reader" : null;
  if (had && had === row.name) return row;
  tell(row);
  queueMicrotask(() => besideTo(0));
  writeSoon();
  return row;
}
/* The row that came after `was`, else the nearest one before it. */
function besides(was, by) {
  const at = C.order.indexOf(was), fits = key => by.get(key)?.fits;
  return by.get(C.order.slice(at + 1).find(fits) ?? C.order.slice(0, Math.max(at, 0)).findLast(fits));
}
/* What the view chooses by itself: the newest of what is new, else the newest memory. */
function firstOf(rows) {
  const fitting = rows.filter(({fits}) => fits), from = fitting.length ? fitting : rows;
  return from.find(({group}) => group === NEW) ?? from.filter(({memory}) => memory).sort((a, b) => b.memory.modified.localeCompare(a.memory.modified))[0] ?? from[0];
}
/* Whoever is in a text in the reader, from the press on Edit on, has chosen
   what it shows, also when the view did: neither what was there before nor the
   button takes it away then. The text of what is gone (`orphans`) isn't of it. */
function takes() {
  if (!C.wide || C.own) return;
  Object.assign(C, {own: true, instead: null});
  writeSoon();
}
/* What a person chooses. `focus` is the control that keeps it. The row comes
   into sight whole, but for one that is pressed: the page stays under it. */
function choose(row, focus = row.key, isPressed = false) {
  Object.assign(C, {row: row.key, name: row.name, own: true, instead: null, fold: lastFold()});
  S.focus = focus;
  besideTo(0);
  tell(row);
  writeSoon();
  draw();
  const el = document.querySelector(".list [aria-current]");
  if (el && !(isPressed && isInSight(el))) el.scrollIntoView({block: "nearest"});
}
const rowsNow = () => rowsOf(toTidy());
/* The next row that the word in the field leaves, also one behind "All n". */
function nextOf(rows) {
  return rows.slice(rows.findIndex(({key}) => key === C.row) + 1).find(({fits}) => fits);
}
function goOn() {
  const rows = rowsNow(), next = nextOf(rows);
  if (!next) return;
  if (next.group === NEW && rows.filter(({group, fits}) => group === NEW && fits).indexOf(next) >= FIRST) S.all.add(NEW);
  choose(next, "next");
}

/* The list is one stop of Tab: the row with the focus, else the chosen one,
   else the first. The buttons over what is new are rows for the keys only. */
const ROWS = "[data-row]";
function stopAt(list, el) {
  if (!el || el.tabIndex === 0) return;
  for (const other of list.querySelectorAll(`${ROWS}[tabindex="0"]`)) other.tabIndex = -1;
  el.tabIndex = 0;
}
const stopOf = list => list.querySelector(`${ROWS}[aria-current]`) ?? list.querySelector(".one") ?? list.querySelector(ROWS);
const onList = {
  onfocusin: ({currentTarget, target}) => { if (target.matches(ROWS)) stopAt(currentTarget, target); },
  onfocusout: ({currentTarget, relatedTarget}) => { if (!relatedTarget?.matches?.(ROWS)) stopAt(currentTarget, stopOf(currentTarget)); },
  onkeydown: event => {
    if (!event.target.matches(ROWS) || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const all = [...event.currentTarget.querySelectorAll(ROWS)], at = all.indexOf(event.target);
    const to = {ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1}[event.key];
    if (to === undefined) return;
    event.preventDefault();
    const row = all[to] && rowsNow().find(({key}) => key === all[to].dataset.k);
    if (row) return choose(row);
    all[to]?.focus({preventScroll: true});
    all[to]?.scrollIntoView({block: "nearest"});
  },
};
const about = (...parts) => h("span", {class: "mono muted"}, parts.flat().filter(Boolean).join(" · "));
/* One of the list's rows; `kids` is what it shows. */
const line = (key, cls, onclick, isChosen, ...kids) => h("button", {type: "button", class: cls, "data-k": key, "data-row": true, tabindex: -1, "aria-current": isChosen ? "true" : null, onclick}, kids);
const pick = row => () => { const now = rowsNow().find(({key}) => key === row.key); if (now) choose(now, now.key, true); };
const rowLine = row => h("li", {}, line(row.key, "one", pick(row), row.key === C.row, h("span", {class: "title"}, row.title),
  about(row.about, row.memory && editOf(row.memory) ? "Being changed" : null)));
const wholeLine = row => h("h2", {class: "whole"}, line(row.key, "one", pick(row), row.key === C.row, h("span", {class: "section-label"}, row.title),
  about(row.isLooking ? LOOKING : null, row.count || !row.isLooking ? String(row.count) : null)));
const heading = (words, ...aside) => h("div", {class: "head"}, h("h2", {class: "section-label"}, words), aside);

function newRows(rows) {
  const fitting = rows.filter(({fits}) => fits), items = newItems(), shown = S.all.has(NEW) ? fitting : fitting.filter(({key}, at) => at < FIRST || key === C.row);
  if (!fitting.length) return null;
  const all = () => { S.all.add(NEW); S.focus = fitting.find(row => !shown.includes(row)).key; draw(); };
  const mark = markButton(items, "head-link mono");
  mark.tabIndex = -1;
  mark.dataset.row = "";
  return h("section", {id: "new"}, heading(sinceWhen(), mark), unmarked(), h("ul", {class: "bare"}, shown.map(rowLine)),
    shown.length < fitting.length ? line("all new", "head-link mono", all, false, `All ${fitting.length}`) : null,
    notListed() && !wordsNow() ? muted(`and ${notListed()} more`) : null);
}
function list(rows) {
  const at = key => rows.find(row => row.key === key), memories = rows.filter(({key, fits}) => key.startsWith("row memory ") && fits), news = rows.filter(({group}) => group === NEW);
  const names = [...new Set(memories.map(({group}) => group))];
  const el = h("div", {class: "list", ...onList}, wordField(), news.length ? newRows(news) : null, at("row tidy") ? wholeLine(at("row tidy")) : null,
    names.map(name => {
      const own = memories.filter(({group}) => group === name);
      return h("section", {}, heading([name, account(own.map(({memory}) => memory))], h("span", {class: "mono muted"}, String(own.length))), h("ul", {class: "bare"}, own.map(rowLine)));
    }),
    !M.list.length ? h("p", {class: "muted"}, NOTHING) : !memories.length && !news.some(({fits}) => fits) ? h("p", {class: "muted"}, NONE_HOLDS) : null,
    at("row trash") ? wholeLine(at("row trash")) : null);
  stopAt(el, stopOf(el));
  return el;
}
const GONE_NOW = "This one isn't there any more.", UNREAD = "It may still be there, but it can't be read now.";
function ofDecision({item, title: said, about: words}) {
  const part = (name, text) => text ? [h("h3", {class: "muted"}, name), h("p", {class: "lines"}, plain(text))] : null;
  return {head: [about(words), h("h2", {id: "chosen", class: "card-title"}, said)], inside: [part("Why", item.why), part("What it beat", item.beat)],
    acts: item.path ? h("a", {class: "button", href: address(item.side ? "note" : "project", item.path), "data-k": "open chosen"}, item.side ? "Open the note" : "Open the project") : null};
}
function ofMemoryRow({memory, title: said, about: words}) {
  const {id, description, text} = memory, edit = editOf(memory), copies = text === undefined ? [] : copiesOf(memory);
  const head = [h("div", {}, about(words), tag(memory.account)), h("h2", {id: "chosen", class: "card-title"}, said),
    description ? muted(description) : null, copies.length ? muted(`Also in ${copies.join(", ")}`) : null, told(id)];
  if (text === undefined) return {head, inside: muted(UNREAD), acts: null};
  if (edit && !edit.at) return {head, inside: editor(memory, edit), acts: null};
  return {head, inside: [textOf(memory), edit ? muted("You are changing it under To tidy.") : memory.writable ? null : muted("Only the personal account can change this one.")],
    acts: !edit && memory.writable ? actions(memory) : null};
}
const ofTidy = ({tidy, isLooking, title: said}) => ({head: h("h2", {id: "chosen", class: "card-title"}, said),
  inside: h("div", {id: "tidy"}, isLooking ? muted(LOOKING) : null, T.given ? tidyParts(tidy) : null), acts: null});
const ofTrash = ({title: said}) => ({head: h("h2", {id: "chosen", class: "card-title"}, said), inside: h("div", {}, deleted()), acts: null});
/* What is chosen, in full. */
function reader(row, rows) {
  const {head, inside, acts} = !row ? {head: h("h2", {id: "chosen", class: "card-title"}, isUnsureOf(C.name) ? UNREAD : GONE_NOW), inside: null, acts: null}
    : row.memory ? ofMemoryRow(row) : row.item ? ofDecision(row) : row.name === "tidy" ? ofTidy(row) : ofTrash(row);
  const next = row ? btn("Next", goOn, "next") : null;
  if (next && !nextOf(rows)) next.setAttribute("aria-disabled", "true");
  return h("section", {class: "reader beside", "data-stays": "always", "data-k": "reader", tabindex: 0, "aria-labelledby": "chosen", onfocusin: ({target}) => { if (target.closest("form") && !target.closest(".gone")) takes(); }}, orphans("gone"), head, inside, h("div", {class: "acts"}, acts, next));
}
/* Whether the server left something out that an address can name. */
const isUnsureOf = name => name.startsWith("decision-") ? isUnread() : name === "tidy" ? !!T.error : !!M.doc.left_out;
/* Null when there is nothing that a list could hold. */
function halves() {
  const tidy = toTidy();
  handOver(tidy.same);
  const rows = rowsOf(tidy);
  if (!rows.length) return null;
  const row = chosenOf(rows);
  untell(row?.title);
  return [title("What agents remember"), troubles(), isUnread() ? stateText(M.new, "new") : null, tidyError(),
    h("div", {class: "memories spread"}, list(rows), h("div", {class: "vr", "aria-hidden": "true"}), reader(row, rows))];
}
function band() {
  const counts = M.list ? [{label: "Memories", value: M.list.length}, ...(M.new?.total ? [{label: "New", value: M.new.total}] : [])] : [];
  return {back: [["Home", address("home")]], place: "Memories", counts};
}
export default {load, follows, view, enter, band, ready: () => !!(M.list || M.error), title: () => "What agents remember"};
