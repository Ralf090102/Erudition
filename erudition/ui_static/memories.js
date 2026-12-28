/* What agents remember: read, correct, delete, bring back. A correction
   goes out with the version it was made from, so a newer text is shown and
   never overwritten unseen. */

import {S, address, answered, draw, drawSoon, say, edits, inOrder, isOpen, open, sending, saved, passFocus, drawAnswer, here} from "./state.js";
import {h, btn, title, muted, bad, fold, row, tag, failed, failure, field, editForm, stateText, GONE} from "./dom.js";
import {dayOf, shortDay, moment, plural} from "./format.js";
import {call, read} from "./server.js";
import {loading, dropNow, STALE} from "./live.js";
import {notify} from "./toasts.js";
import {homeDoc, refresh} from "./rail.js";

/* `changes` counts what is done here: an answer from before it is older than
   it. `doc` is the list as the server said it last, `at` that count then. */
const M = {doc: null, at: 0, changes: 0, text: "", list: null, trash: [], problems: [], error: null, asking: null, told: null, new: null, marking: false, unmarked: null, markedAt: null};
/* What there is to tidy (v21/15): `doc` is what the server said last, `given`
   what is shown of it, `whose` the threads it was last drawn for, `keeps`
   which Keep it is from. */
const T = {doc: null, at: 0, given: null, error: null, whose: null, keeps: inOrder()};
const TIDY = "/api/memory-tidy", ENOUGH_DAYS = 60;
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
  const before = M.list ?? [];
  if (!await ask(read("/api/memories", {}, limit))) return;
  const there = new Set(M.list?.map(memory => memory.id));
  if (before.every(memory => there.has(memory.id))) drawSoon();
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
  const id = S.route.params.get("open");
  if (id && !S.restore?.asLeft) {
    S.open.add(`memory ${id}`);
    S.filter = "";
  }
  load();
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
    S.focus = "title";
    refresh();
  }
  draw();
}
function newSince() {
  const items = newItems(), mark = M.new?.marked_at ?? M.markedAt;
  const since = mark ? `New since ${moment(mark)}` : `New in the last ${plural(M.new?.days, "day")}`;
  if (M.new?.state && M.new.state !== "ok") return h("section", {id: "new", class: "card"}, h("h2", {class: "section-label"}, since), stateText(M.new, "new"));
  if (!items.length) return null;
  const more = (M.new.total ?? items.length) - items.length;
  return h("section", {id: "new", class: "card"}, h("div", {class: "row"}, h("h2", {class: "section-label"}, since),
    btn(M.marking ? "Marking…" : "Mark seen", () => markSeen(items), "mark seen")),
    M.unmarked ? h("p", {class: "bad small", role: "status"}, M.unmarked) : null,
    h("ul", {class: "bare new-list"}, items.map(item => h("li", {},
      h("span", {class: "mono muted"}, item.kind === "decision" ? "Decision" : "Memory"),
      h("a", {class: "title", href: item.kind === "decision" ? address(item.side ? "note" : "project", item.path) : address("memories", "", {open: item.id}),
        "data-k": `new ${item.kind} ${item.id ?? item.path} ${item.title}`}, nameOf(item.title)),
      h("span", {class: "small muted"}, [item.project, /^\d{4}-\d{2}-\d{2}$/.test(item.at) ? shortDay(item.at) : moment(instant(item).toISOString())].filter(Boolean).join(" · "))))),
    more > 0 ? muted(`and ${plural(more, "more")}`) : null);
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
function dated(memory) {
  const said = memory.text.match(/^\uFEFF?---\r?\n([\s\S]*?)\r?\n---/)?.[1].match(/^created:[ \t]*["']?(\d{4}-\d{2}-\d{2})/m)?.[1];
  const day = said ?? dayOf(new Date(memory.modified)), year = day.slice(0, 4);
  return `${shortDay(day)}${year === dayOf(new Date()).slice(0, 4) ? "" : ` ${year}`}`;
}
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
function tidySection({same, unopened}) {
  const {given, error} = T, section = (...kids) => h("section", {id: "tidy", class: "card"}, ...kids);
  if (!given) return section(error ? [bad(`What there is to tidy couldn't be found: ${error.replace(/\.$/, "")}.`), h("p", {}, btn("Try again", () => loadTidy(), "tidy again"))] : muted("Looking through sessions"));
  const count = same.length + unopened.length, isReading = given.state === "reading", isShort = !isReading && given.days < ENOUGH_DAYS;
  const head = [h("b", {}, count || isReading ? `To tidy, ${count}` : "Nothing to tidy."), isReading ? h("span", {class: "small muted"}, " Looking through sessions") : null];
  T.whose = whose();
  const part = (label, ...kids) => h("div", {class: "part"}, muted(label), ...kids);
  const inside = [
    same.length ? part("Nearly the same text, or the same name", same.map(group)) : null,
    unopened.length || isShort || given.untold ? part(here(`Not known to have been opened by ${T.whose} on this machine in ${ENOUGH_DAYS} days`),
      isShort ? h("p", {}, here(`This machine keeps sessions for ${plural(given.days, "day")}, too few to tell.`))
        : given.untold ? h("p", {}, `A command that can't be read, in a thread of ${shortDay(dayOf(new Date(given.untold)))}, may have opened any of them.`)
        : [muted("A search through a whole folder, or a script, may have read one unseen."), ...unopened.map(notOpened)]) : null,
    given.kept ? h("div", {class: "acts"}, muted(`${given.kept} kept`), btn("Bring back", keepNone, "bring back", "text"), told("bring back")) : null].filter(Boolean);
  return section(error ? bad(`Not up to date: ${error.replace(/\.$/, "")}.`) : null, inside.length ? fold("to tidy", head, inside) : h("p", {}, head));
}
/* A text being changed in a group that is no longer shown goes on in the list. */
function handOver(same) {
  const shown = new Set(same.flatMap(({memories}) => memories.map(memory => memory.id)));
  for (const edit of edits.values()) {
    if (edit.kind !== "memory" || !edit.at || shown.has(edit.id)) continue;
    edit.at = "";
    S.open.add(edit.key);
  }
}

const area = edit => field(edit, "text", `The text of ${edit.title}`, {rows: Math.min(edit.now.text.split("\n").length + 2, 20)});
const editor = (memory, edit) => editForm(edit, {save: () => save(memory, edit), back: `${edit.at}edit ${memory.id}`},
  edit.changed ? [muted("It now reads:"), h("p", {class: "lines small quote"}, memory.text), muted("Your text, which Save puts in its place:")] : null, area(edit));
function view() {
  const shown = drawn();
  if (M.told && !M.told.isSaid) answer(null, M.told.text);
  return shown;
}
const HELD = "It may still be there, but it can't be read now. Your text is kept.";
function drawn() {
  if (!M.list) return [title("What agents remember"), M.error ? failed("The memories couldn't be loaded.", `${M.error}.`, load) : muted("Loading")];
  const tidy = toTidy(), words = S.filter.trim().toLowerCase();
  handOver(tidy.same);
  const shown = M.list.filter(memory => [memory.title, memory.description, memory.text].some(text => text.toLowerCase().includes(words)) || editOf(memory));
  const gone = [...edits.values()].filter(edit => edit.kind === "memory" && !M.list.some(memory => memory.id === edit.id));
  const named = new Map(shown.map(memory => [groupOf(memory), groupName(memory)]));
  const groups = [...named.keys()].sort((a, b) => (a !== "vault") - (b !== "vault") || named.get(a).localeCompare(named.get(b)));
  const box = h("input", {type: "search", "data-k": "filter", placeholder: "Only those with…", "aria-label": "Show only memories with this text", oninput: event => { S.filter = event.target.value; draw(); }});
  box.value = S.filter;
  return [title("What agents remember"), M.error ? bad(`Not up to date: ${M.error}.`) : null,
    M.problems.map(problem => bad("Some memories' projects couldn't be found. ", h("span", {class: "muted"}, problem.message))), M.doc.left_out ? bad("Not every memory is listed: one can't be read now.") : null, newSince(), M.list.length ? [tidySection(tidy), box] : null,
    gone.map(edit => h("section", {class: "card"}, h("h2", {}, edit.title), editForm(edit, {back: "title", told: M.doc.left_out ? HELD : GONE}, area(edit)))),
    groups.map(group => {
      const own = shown.filter(memory => groupOf(memory) === group), accounts = new Set(own.map(memory => memory.account));
      return h("section", {class: "card"}, h("h2", {}, named.get(group), accounts.size === 1 ? tag(own[0].account) : null), own.map(entry));
    }),
    shown.length ? null : h("p", {class: "muted"}, M.list.length ? "No memory holds this text." : "Nothing yet. What agents note down for later shows here."),
    M.trash.length ? h("section", {class: "card"}, fold("trash", h("b", {}, `Deleted in the last 30 days, ${M.trash.length}`), M.trash.map(gone =>
      h("div", {class: "item"}, h("div", {class: "row"}, h("div", {}, gone.title, h("span", {class: "small muted"}, ` ${placeName(gone.where)}, ${shortDay(dayOf(new Date(gone.deleted)))}`)), btn("Undo", () => bringBack(gone.undo, {id: gone.undo}), `undo ${gone.undo}`)), told(gone.undo))))) : null];
}
function band() {
  const counts = M.list ? [{label: "Memories", value: M.list.length}, ...(M.new?.total ? [{label: "New", value: M.new.total}] : [])] : [];
  return {back: [["Home", address("home")]], place: "Memories", counts};
}
export default {load, follows, view, enter, band, ready: () => !!(M.list || M.error), title: () => "What agents remember"};
