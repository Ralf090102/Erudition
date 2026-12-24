/* What happened, newest first: one row per event, days between them. */

import {S, address} from "./state.js";
import {h, btn, bad, muted, fold, flip} from "./dom.js";
import {plain, plural, stem, time, dayOf, dayName, percent, tokens} from "./format.js";

/* Text the page didn't write, beside text it did: neither turns the other's
   direction. */
const own = text => h("bdi", {}, text);
export const event = (at, ...kids) => h("li", {}, h("span", {class: "small muted at"}, at), h("div", {}, kids));

/* Reads in a row are one entry with all their notes, `of` how many events it
   is. `first` is the oldest of them, which stays when more are read. A note
   that was read is no searched one. */
function folded(events) {
  const out = [];
  for (const one of events) {
    const last = out.at(-1), same = last && dayOf(new Date(last.at)) === dayOf(new Date(one.at));
    if (one.kind !== "read") out.push(one);
    else if (last?.kind === "read" && same) {
      if (!one.searched || !last.notes.has(one.path)) last.notes.set(one.path, one);
      last.first = one.at;
      last.of++;
    } else out.push({...one, first: one.at, notes: new Map([[one.path, one]]), of: 1});
  }
  return out;
}
/* The commands in their place between the events of `rows`, both newest
   first; a run of reads with a command in it folds apart. While older events
   are left out, so are the commands older than the last event shown. */
function withCommands(rows, story, whole, routine) {
  const at = one => Date.parse(one.at), all = [...story.commands, ...routine].sort((one, other) => at(other) - at(one));
  const events = story.events.slice(0, rows.reduce((sum, row) => sum + (row.of ?? 1), 0));
  const commands = whole ? all : all.filter(one => at(one) > at(events.at(-1)));
  const out = [];
  for (const one of events) {
    while (commands.length && at(commands[0]) > at(one)) out.push(commands.shift());
    out.push(one);
  }
  return folded([...out, ...commands]);
}
/* `commands` is null while they are hidden, else how it stands with the
   routine ones (see `routineEnd`). */
export function storyPart(story, context, shown, more, commands) {
  const all = folded(story.events), whole = all.length <= shown, rows = [];
  const cut = all.slice(0, shown);
  let day = dayOf(new Date()), list = [];
  for (const one of commands ? withCommands(cut, story, whole, commands.open && commands.said?.commands || []) : cut) {
    const own = dayOf(new Date(one.at));
    if (own !== day) {
      if (list.length) rows.push(h("ol", {class: "story"}, list));
      rows.push(h("h3", {class: "day"}, dayName(own)));
      [day, list] = [own, []];
    }
    list.push(event(time(one.at), KINDS[one.kind]?.(one, context) ?? null));
  }
  if (list.length) rows.push(h("ol", {class: "story"}, list));
  return h("section", {id: "story"}, h("h2", {}, "Story"), rows.length ? rows : h("p", {class: "muted"}, "Nothing yet. Notes this thread reads or changes show here."),
    whole ? null : btn("Show more", more, "more story", "text"),
    whole && story.more && all.length ? muted("What happened before this isn't listed.") : null,
    whole && commands && story.commands_more ? muted(plural(story.commands_more, "earlier command")) : null,
    commands && story.routine ? routineEnd(story.routine, commands, whole) : null);
}
/* What ends the open list: the button with how many routine commands there
   are, and once they are `open`, whether they are `loading`, what the server
   `said` or its `error`. The place that is read aloud is there before there
   is something to say. */
function routineEnd(count, {open, loading, said, error, swap, again}, whole) {
  return h("div", {class: "routine"}, h("button", {type: "button", class: "text", "data-k": "routine", "aria-expanded": String(open), onclick: swap},
    open ? "Hide routine commands" : plural(count, "routine command")),
    h("div", {role: "status"}, open && error ? bad("The routine commands couldn't be loaded. ", h("span", {class: "muted"}, `${error}.`))
      : open && loading ? muted("Loading") : null),
    open && error ? btn("Try again", again, "routine again") : null,
    open && said?.more && whole ? muted(plural(said.more, "earlier routine command")) : null);
}

/* One note can stand in several events: the event is in its link's key, so
   the focus goes back to the one it left. */
const link = (path, {kind, at}) => h("a", {href: address("note", path), "data-k": `story ${kind} ${at} ${path}`}, own(stem(path)));
/* A file outside the vault, which has a folder, isn't the page's to open. The
   folder is "" for one whose place nobody knows: it is only a name. */
const file = ({path, folder}, run) => folder === undefined ? link(path, run)
  : [own(path.split(/[\\/]/).at(-1)), folder ? h("span", {class: "muted"}, " \u00b7 ", own(folder)) : null];
function reads({kind, notes, first: at}) {
  const all = [...notes.values()], searched = all.filter(one => one.searched).length, read = all.length - searched;
  if (all.length === 1) return h("p", {}, searched ? "Searched " : "Read ", file(all[0], {kind, at}));
  const word = all.some(one => one.folder !== undefined) ? "file" : "note";
  return fold(`read ${at}`, read ? `Read ${plural(read, word)}${searched ? `, searched ${searched}` : ""}` : `Searched ${plural(searched, word)}`,
    h("ul", {class: "bare"}, all.map(one => h("li", {}, file(one, {kind, at}), read && one.searched ? h("span", {class: "muted"}, " \u00b7 searched") : null))));
}
const KINDS = {
  read: reads,
  changed: one => [h("p", {}, one.created ? "Wrote " : "Changed ", link(one.path, one)), change(one)],
  logged: one => [one.project ? muted(one.project) : null, h("p", {}, "Logged: ", own(plain(one.what)), one.outcome ? h("span", {class: "muted"}, ` → ${plain(one.outcome)}`) : null)],
  compacted: (one, context) => [h("p", {}, h("b", {}, "Compacted")), one.before ? muted(context?.limit
    ? `From ${percent(Math.min(one.before / context.limit, 1))} to ${percent(one.after / context.limit)}` : `From ${tokens(one.before)} to ${tokens(one.after)} tokens`) : null],
  started: () => h("p", {}, "The thread started"),
  command: one => h("p", {class: one.routine ? "muted" : null}, h("code", {}, own(one.said)), one.failed && !one.routine ? [" ", h("span", {class: "small muted"}, "failed")] : null),
  setting: one => h("p", {}, `${{off: "Turned off", "name-only": "Set"}[one.state] ?? "Turned back on"} ${one.item_kind} `, own(one.item),
    one.state === "name-only" ? " to name only" : null),
};

/* Lines that both texts start or end with say nothing about the change. */
function trimmed({before, after, cut}) {
  const old = before.split("\n"), now = after.split("\n");
  let head = 0, tail = 0;
  while (head < Math.min(old.length, now.length) && old[head] === now[head]) head++;
  while (!cut && tail < Math.min(old.length, now.length) - head && old.at(-1 - tail) === now.at(-1 - tail)) tail++;
  const rest = lines => lines.slice(head, lines.length - tail).join("\n");
  return before && (rest(old) || rest(now)) ? [rest(old), rest(now)] : [before, after];
}
function change(one) {
  const key = `change ${one.at} ${one.path}`, open = S.open.has(key), parts = one.parts.filter(part => part.before || part.after);
  if (!parts.length) return null;
  const cls = open ? "" : "clamp", text = (tag, words) => words.trim() ? h(tag, {class: cls}, h("span", {class: "unseen"}, tag === "del" ? "Before: " : "After: "), words) : null;
  return h("div", {class: "change"}, (open ? parts : parts.slice(0, 1)).map(part => {
    const [old, now] = trimmed(part);
    return h("div", {}, text("del", old), text("ins", now), open && part.cut ? muted("Only its start is shown.") : null);
  }), h("button", {type: "button", class: "text small", "data-k": key, "data-parts": open ? 2 : parts.length, onclick: () => flip(key)},
    open ? "Show less" : parts.length > 1 ? `Show all ${parts.length} changes` : "Show all"));
}
