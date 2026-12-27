/* Words, numbers and dates. A day is written 2026-03-10 and is this
   machine's local day; a moment is an ISO time. */

export const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
/* A key for each text, its own also for equal ones. */
export function unique(texts) {
  const seen = new Map();
  return texts.map(text => {
    seen.set(text, (seen.get(text) ?? 0) + 1);
    return seen.get(text) > 1 ? `${text} (${seen.get(text)})` : text;
  });
}
/* What is known of a change that nobody answered: `done` is what it asked to be. */
export const unsure = (done = "done") => `No answer came, so this may be ${done} already`;
export const times = n => n === 1 ? "once" : n === 2 ? "twice" : `${n} times`;
export const unlinked = text => text.replace(/\[\[(?:[^\]|]*\|)?([^\]]*)\]\]/g, "$1");
export const plain = text => unlinked(text).replace(/\*\*(.+?)\*\*/g, "$1").replaceAll("`", "");
const FEW_CHARS = 48;
/* The start of a line, as the foot names it. */
export function few(text) {
  const words = plain(text);
  return `“${words.length > FEW_CHARS ? `${words.slice(0, FEW_CHARS).replace(/\s+\S*$/, "")}…` : words}”`;
}
export const stem = path => path.split("/").at(-1).replace(/\.md$/i, "");
export const folderName = path => path.split("/").map(part => part.replace(/^\d+[-_. ]+/, "")).filter(Boolean).join(" / ");
export const tokens = n => n >= 999_500 ? `${Number((n / 1e6).toFixed(1))}M` : n >= 1000 ? `${Math.round(n / 1000)}k` : String(n);
export const percent = share => share > 0 && share < 0.005 ? "under 1%" : `${Math.round(share * 100)}%`;

const DAY = new Intl.DateTimeFormat("en-GB", {weekday: "long", day: "numeric", month: "long"});
const SHORT = new Intl.DateTimeFormat("en-GB", {day: "numeric", month: "short"});
const TIME = new Intl.DateTimeFormat("en-GB", {hour: "2-digit", minute: "2-digit"});
const two = n => String(n).padStart(2, "0");

export const asDay = day => new Date(...day.split("-").map((part, at) => Number(part) - (at === 1 ? 1 : 0)));
export const dayOf = moment => `${moment.getFullYear()}-${two(moment.getMonth() + 1)}-${two(moment.getDate())}`;
export const longDay = day => DAY.format(asDay(day));
export const shortDay = day => SHORT.format(asDay(day));
export const time = stamp => TIME.format(new Date(stamp));
export const moment = stamp => `${SHORT.format(new Date(stamp))}, ${time(stamp)}`;
export function dayName(day, today = dayOf(new Date())) {
  const back = Math.round((asDay(today) - asDay(day)) / 86_400_000);
  return back === 0 ? "Today" : back === 1 ? "Yesterday" : longDay(day);
}
/* "14:20" today, "9 Mar, 14:20" before. */
export const when = stamp => dayOf(new Date(stamp)) === dayOf(new Date()) ? time(stamp) : moment(stamp);
export const ago = hours => hours < 1 ? "under an hour ago" : hours < 48 ? `${plural(Math.round(hours), "hour")} ago` : `${plural(Math.round(hours / 24), "day")} ago`;
/* T3 Code's own link to a thread, or null: its web app over https, or the
   desktop app's t3code://threads/. Any other link never becomes an href. */
export function t3Link(link) {
  try {
    const url = new URL(link);
    if (url.username || url.password) return null;
    const web = url.protocol === "https:" && url.host === "app.t3.codes" && url.pathname.startsWith("/threads/");
    return web || url.protocol === "t3code:" && url.host === "threads" ? url.href : null;
  } catch {
    return null;
  }
}
