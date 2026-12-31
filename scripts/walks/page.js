/* What a walk has inside each page, before the page's own scripts run: a clock
   that moves only when the walk says so, a net that can be slow, lose an
   answer or never give one, and eyes that note every message, every error and
   every answer. It uses nothing of the page's code. */
(() => {
  if (window.top !== window || window.__walk) return;
  const KEPT = "walk's clock";
  const real = {debug: console.debug.bind(console),
    Date, setTimeout: setTimeout.bind(window), fetch: fetch.bind(window), frame: requestAnimationFrame.bind(window),
    get: key => { try { return Storage.prototype.getItem.call(sessionStorage, key); } catch { return null; } },
    set: (key, value) => { try { Storage.prototype.setItem.call(sessionStorage, key, value); } catch { /* about:blank has none */ } },
  };
  const squeeze = text => String(text ?? "").replace(/\s+/g, " ").trim();

  /* --- the clock --- */
  let wall = 0, now = 0, ids = 0, seed = 1, asked = 0;
  const timers = new Map();
  let hides = "";
  /* `goal`: until when time was to go on as the page reloaded; the new one goes on from there.
     `leaves`: since when it reloads. Until then the old page's time stands still. */
  let goal = null, leaves = 0;
  /* What the page said and no look has seen yet. A page that loads itself anew takes it away:
     what a person had two seconds to read was told all the same. */
  let said = [];
  const keep = () => real.set(KEPT, JSON.stringify([wall, now, seed, hides, goal, said.slice(-40)]));
  const before = JSON.parse(real.get(KEPT) ?? "null");
  if (before) [wall, now, seed, hides, goal, said] = before;
  said = said.filter(([at]) => at <= now - 2000);
  const born = now, stoodAt = before ? now : -1;
  class Moved extends real.Date {
    constructor(...given) { if (given.length) super(...given); else super(wall); }
    static now() { return wall; }
  }
  window.Date = Moved;
  performance.now = () => now - born + 1;
  const later = (run, ms, given, every) => {
    /* In whole milliseconds: a part of one would be lost beside `now`, and what waits for it would ask for ever. */
    const id = ++ids, wait = Math.max(Math.ceil(Number(ms) || 0), every ? 1 : 0);
    timers.set(id, {at: now + wait, run: typeof run === "function" ? () => run(...given) : () => {}, every: every ? wait : null, id});
    return id;
  };
  window.setTimeout = (run, ms, ...given) => later(run, ms, given, false);
  window.setInterval = (run, ms, ...given) => later(run, ms, given, true);
  window.clearTimeout = window.clearInterval = id => { timers.delete(id); };
  window.requestAnimationFrame = run => later(() => run(performance.now()), 16, [], false);
  window.cancelAnimationFrame = id => { timers.delete(id); };
  const givesUp = new WeakMap();
  AbortSignal.timeout = ms => {
    const over = new AbortController();
    givesUp.set(over.signal, now + ms);
    later(() => over.abort(new DOMException("signal timed out", "TimeoutError")), ms, [], false);
    return over.signal;
  };
  /* What the page draws by lot is the same on each try. */
  const lot = () => { seed = (seed * 48271) % 2147483647; return seed; };
  Math.random = () => lot() / 2147483647;
  const fill = bytes => { for (let i = 0; i < bytes.length; i++) bytes[i] = lot() >> 8; return bytes; };
  crypto.getRandomValues = into => { fill(new Uint8Array(into.buffer, into.byteOffset, into.byteLength)); return into; };
  crypto.randomUUID = () => {
    const hex = [...fill(new Uint8Array(16))].map(byte => byte.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-4${hex.slice(13, 16)}-8${hex.slice(17, 20)}-${hex.slice(20)}`;
  };

  /* What else is answered in the browser's own time counts as asked, too. */
  const counted = run => async function (...given) { asked++; try { return await run.apply(this, given); } finally { asked--; } };
  for (const name of ["digest", "importKey", "sign"]) SubtleCrypto.prototype[name] = counted(SubtleCrypto.prototype[name]);
  if (window.Clipboard) Clipboard.prototype.writeText = counted(Clipboard.prototype.writeText);

  const turns = new MessageChannel(), waiting = [];
  turns.port1.onmessage = () => waiting.shift()?.();
  const turn = () => new Promise(done => { waiting.push(done); turns.port2.postMessage(0); });

  /* --- the net --- */
  /* `told`: the server answered since what this tab may not show changed. */
  let open = 0, met = 0, faults = [], told = true, secrets = hides ? new RegExp(hides, "g") : null;
  const answers = [], trouble = [], leaks = [];
  /* Each change that the page asked for since it was loaded, and what became of it: "" while it waits,
     then "done", "refused", "failed" (it never left) or "lost" (nobody heard of its end). */
  const sent = [];
  /* When each question was asked last that had a good answer, by its path and what it was about, and when one had none. */
  const known = {}, missed = {}, waits = new Map();
  let passed = [];
  addEventListener("hashchange", () => { passed = Object.keys(missed); }, true);
  const pathOf = url => { const at = new URL(url, location.href); return at.origin === location.origin ? at.pathname + at.search : at.href; };
  const wait = ms => new Promise(done => later(done, ms, [], false));
  /* What a person does; of all other questions some only say that the tab is there. */
  const WRITES = /^\/api\/(access\/apply|machines\/(switch|code|remove|pair)|capture|compact|context-setting(\/undo)?|drafts|memories\/(change|delete|undo)|memory-keep|refresh|seen|settings|sync|upgrade)$/;
  const OWN = /^\/api\/(bye|changes|count|hello|login|ping)$/;
  function kindOf(path, body) {
    if (WRITES.test(path) || path === "/api/objectives" && String(body).includes('"request"') || path === "/api/bye" && String(body).includes('"sign_out"')) return "write";
    return OWN.test(path.split("?")[0]) ? path.startsWith("/api/changes") ? "news" : "own" : "read";
  }
  /* The first fault that fits this question; it is used up by it, unless it
     holds until a time. */
  function faultFor(path, body) {
    const is = one => one.on === "all" || one.on === kindOf(path, body) || one.on.startsWith("/") && path.startsWith(one.on);
    faults = faults.filter(one => one.until === undefined || one.until > now);
    const found = faults.find(is);
    if (found && found.until === undefined) met += faults.splice(faults.indexOf(found), 1).length;
    return found;
  }
  /* What the next change would meet on its way. */
  const barrier = () => {
    const them = faults.filter(one => (one.until === undefined || one.until > now) && (one.on === "all" || one.on === "write")).map(one => one.how);
    return ["failed", "refused"].find(how => them.includes(how)) ?? them[0] ?? "";
  };
  const cuts = new Set();
  const never = signal => new Promise((_, fail) => {
    const end = () => fail(signal.reason);
    cuts.add(() => fail(new TypeError("Failed to fetch")));
    if (signal?.aborted) end(); else signal?.addEventListener("abort", end);
  });
  /* One question after the other, so that the server hears them in the order
     they were asked in on each try. One it holds back keeps the others for a
     second. Which overlap is a fault of the net's to say. */
  let line = Promise.resolve(), isMute = false;
  /* What the server hasn't answered. After the patience of a whole wait it
     is one that never answers: time goes on without it, and the page is left
     to its own limits. */
  const flights = new Set(), mute = new Set();
  function giveUp() {
    isMute ||= flights.size > 0;
    for (const one of flights) { mute.add(one.path); one.isLost = true; asked--; one.cut.abort(); one.isDone(); }
    flights.clear();
  }
  const aborted = signal => new Promise((_, fail) => signal?.addEventListener("abort", () => fail(signal.reason)));
  async function carried(url, options) {
    const one = {path: pathOf(url).split("?")[0], isLost: false, cut: new AbortController()};
    flights.add(one);
    asked++;
    const first = line;
    line = new Promise(done => { one.isDone = done; });
    try {
      if (!options?.keepalive) await Promise.race([first, new Promise(done => real.setTimeout(done, isMute ? 100 : 1000))]);
      const {signal, ...rest} = options ?? {}, answer = await real.fetch(url, {...rest, signal: one.cut.signal}), body = await answer.arrayBuffer();
      return {answer, body};
    } catch (error) {
      if (one.isLost) await never(options?.signal);
      throw error;
    } finally {
      if (flights.delete(one)) asked--;
      one.isDone();
    }
  }
  window.fetch = async (url, options = {}) => {
    const path = pathOf(typeof url === "string" || url instanceof URL ? url : url.url), signal = options.signal;
    /* What is sent as the page goes is the browser's to deliver, and nobody is left to be told of it: it gets there, or not at all.
       Who signs out stays, and hears of it. */
    const met = faultFor(path, options.body), stays = !options.keepalive || path === "/api/bye" && String(options.body).includes('"sign_out"');
    const fault = stays || met?.how === "failed" || met?.how === "refused" ? met : undefined;
    if (!stays && !fault && options.headers?.["X-Erudition-Leaving"]) real.debug("walk: the page's last words");
    const began = Math.round(now), named = `${path.split("?")[0]} ${aboutOf(options.body)}`.trim();
    const own = kindOf(path, options.body) === "write" ? {path, body: String(options.body ?? ""), began, end: ""} : null;
    if (own) sent.push(own);
    open++;
    waits.set(options, [path.split("?")[0], fault?.how === "never", givesUp.get(signal) ?? null]);
    try {
      const answer = await answered(url, options, path, signal, fault, own ?? {});
      if (!own) (answer.status === 200 ? known : missed)[named] = began;
      passed = passed.filter(one => one !== named);
      return answer;
    } catch (error) {
      if (!own) missed[named] = began;
      passed = passed.filter(one => one !== named);
      if (own) own.end = fault?.how === "failed" ? "failed" : "lost";
      throw error;
    } finally {
      open--;
      waits.delete(options);
      if (own) own.ended = Math.round(now);
    }
  };
  /* What an answer to a change says of itself, and not what the document in it says of anything. */
  function endOf(path, status, text) {
    let said = null;
    try { said = JSON.parse(text); } catch { /* It isn't a document. */ }
    if (path.startsWith("/api/machines/") && (said?.why || said?.reason)) return "refused";
    if (["unanswered", "working"].includes(said?.reason)) return "unsure";
    const saysNo = status !== 200 || !!said?.error || !!said?.refused || [said?.changed, said?.failed].some(them => Array.isArray(them) && them.length) || ["changed", "refused", "busy", "error", "failed", "gone"].includes(said?.state);
    return saysNo ? "refused" : said?.unsure ? "unsure" : "done";
  }
  /* The changes that got to the server, by the ids the page gave them: asked for again it gives the same answer, so nobody else may refuse one. */
  const arrived = new Set();
  async function answered(url, options, path, signal, fault, own) {
    const hidden = secrets;
    if (signal?.aborted) throw signal.reason;
    const change = options.headers?.["X-Erudition-Change"];
    if (fault?.how === "refused" && !arrived.has(change)) {  // the server broke, or something before it said no: nothing was done
      own.end = "refused";
      return new Response(JSON.stringify({error: "That didn't work."}), {status: fault.status, headers: {"Content-Type": "application/json"}});
    }
    if (fault?.how === "failed") throw new TypeError("Failed to fetch");
    if (fault?.how === "held") await Promise.race([wait(fault.ms), never(signal)]);
    if (change) arrived.add(change);
    const {answer, body} = await Promise.race([carried(url, options), aborted(signal)]);
    if (fault?.how === "slow") await Promise.race([wait(fault.ms), never(signal)]);
    if (fault?.how === "lost") throw new TypeError("Failed to fetch");
    if (fault?.how === "never") await never(signal);
    if (signal?.aborted) throw signal.reason;
    const text = /json|text/.test(answer.headers.get("Content-Type") ?? "") ? new TextDecoder().decode(body) : "";
    note(path, answer.status, text, hidden);
    own.end = endOf(path, answer.status, text);
    try { ({state: own.state = "", gone: own.gone = []} = JSON.parse(text)); } catch { own.state = ""; own.gone = []; }
    const given = new Response(answer.status === 204 || answer.status === 304 ? null : body, {status: answer.status, statusText: answer.statusText, headers: answer.headers});
    Object.defineProperty(given, "url", {value: answer.url});
    return given;
  }
  const aboutOf = body => { try { const {path, thread, machine} = JSON.parse(body ?? "{}"); return path ?? thread ?? machine ?? ""; } catch { return ""; } };
  /* What the server says it can't tell the page the changes of. */
  let untold = [];
  const forms = () => document.querySelectorAll("form.edit").length;
  /* The forms that Enter sends though they show no Save, as they ask whether to drop what was typed: a browser sends a form
     that has no button for it when there is one line in it to type in. An objective's words that have no place any more aren't
     sent: they stand outside of any objective, or in a card that says so. */
  const entered = () => [...document.querySelectorAll("form.edit")].filter(form => !form.querySelector("button:not([type=button])") && form.querySelectorAll("input").length === 1
    && (form.closest(".objective") || form.querySelector("[data-k^='keep add ']") && !form.textContent.startsWith("This is gone.")))
    .map(form => form.querySelector("[data-k^='keep ']")?.dataset.k.slice(5)).filter(Boolean);
  /* The walk's own words: `seen` are those that stood on this page, or in a field of it, when it was looked at or something
     was pressed, `given` those that any answer brought. */
  const seen = new Set(), given = new Set(), WORDS = /[a-z]+x\d+(n\d+)?x/g;
  function see(text) {
    for (const word of [text, ...[...document.querySelectorAll(FIELD)].map(el => el.value)].join("\n").match(WORDS) ?? []) seen.add(word);
    return text;
  }
  function note(path, status, text, hidden) {
    if (path.startsWith("/api/changes") && status === 200) untold = Object.entries(JSON.parse(text).tags ?? {}).filter(([, tag]) => tag === "").map(([topic]) => topic);
    if (status === 500) trouble.push(`${status} for ${path}`);
    for (const word of text.match(WORDS) ?? []) given.add(word);
    if (!path.startsWith("/api/changes") && !path.startsWith("/api/hello")) answers.push([path.split("?")[0], status]);
    if (hidden === secrets) told = true;
    if (hidden) for (const found of new Set(text.match(hidden) ?? [])) leaks.push([`the answer to ${path.split("?")[0]}`, found]);
  }

  /* --- what the page says --- */
  const SAYS = "[role=status], [role=alert], .toast, .said, .bad, .failed";
  const heard = new WeakMap();
  function hear(el) {
    const place = el?.closest?.(SAYS);
    if (!place) return;
    const text = squeeze(place.textContent);
    if (heard.get(place) === text) return;
    heard.set(place, text);
    if (text) said.push([Math.round(now), place.closest(".set")?.id || draftOf(place) || formOf(place) || (place.closest("section.account") ? "the rail" : "") || place.id || place.className || place.getAttribute("role"), text]);
  }
  /* The form that it stands in, by the name of what is edited there: its buttons end with it. */
  const formOf = place => place.closest("form.edit") ? `a form: ${place.closest("form.edit").querySelector("[data-k^='cancel '], [data-k^='keep ']")?.dataset.k.replace(/^\w+ /, "") ?? ""}` : "";
  /* The draft in whose item it stands. */
  const draftOf = place => place.closest(".item")?.querySelector("[data-k^='approve '], [data-k^='what draft ']")?.dataset.k.replace(/^.* /, "draft ");
  new MutationObserver(changes => {
    for (const change of changes) {
      hear(change.target.nodeType === 1 ? change.target : change.target.parentElement);
      for (const added of change.addedNodes) {
        if (added.nodeType !== 1) continue;
        hear(added);
        added.querySelectorAll(SAYS).forEach(hear);
      }
    }
  }).observe(document, {subtree: true, childList: true, characterData: true});
  /* What an account may not see is drawn for a moment only: `[where, word]`. */
  const flashed = [];
  new MutationObserver(changes => {
    if (!secrets) return;
    const drawn = changes.flatMap(change => change.type === "childList" ? [...change.addedNodes] : [change.target]).filter(one => one.isConnected);
    const text = drawn.map(one => one.nodeType === 1 ? one.outerHTML : one.textContent).join("\n");
    for (const one of new Set(text.match(secrets) ?? [])) for (const where of partsWith(one)) flashed.push([where, one]);
  }).observe(document, {subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["title", "aria-label", "href", "alt", "data-k", "value"]});
  /* The page's own function that it happened in. */
  const whereOf = error => { const at = /at (?:async )?([\w.]+) \(.*?\/([\w-]+\.js)/.exec(error?.stack ?? ""); return at ? `, in ${at[1]} of ${at[2]}` : ""; };
  addEventListener("error", event => trouble.push(`an error: ${event.error?.message ?? event.message}${whereOf(event.error)}`));
  addEventListener("unhandledrejection", event => trouble.push(`an error: ${event.reason?.message ?? event.reason}${whereOf(event.reason)}`));
  addEventListener("securitypolicyviolation", event => trouble.push(`refused by the page's policy: ${event.blockedURI}`));

  /* --- time goes on --- */
  const PATIENCE = 8000;
  let held = false, stoppedAt = null;
  /* Until every question has its answer and what waits for it has run. One
     that the server holds back is given `patience` real milliseconds. */
  async function quiet(patience) {
    const since = real.Date.now();
    for (let still = 0; still < 3;) {
      await turn();
      if (leaves) {
        while (real.Date.now() - leaves < 3000) await new Promise(done => real.setTimeout(done, 5));
        leaves = 0;
      }
      if (asked === 0) { still++; continue; }
      still = 0;
      if (real.Date.now() - since > (isMute ? Math.min(patience, 500) : patience)) {
        held = true;
        if (patience >= PATIENCE) giveUp();
        return;
      }
      await new Promise(done => real.setTimeout(done, 1));
    }
    held = false;
  }
  /* Until the browser drew once: only then does it tell the page of sizes. */
  const drawnOnce = () => new Promise(done => { real.frame(() => done()); real.setTimeout(done, 100); });
  /* Until the walk's clock says `at`. A tab that time didn't go on in for a while catches up. */
  async function advance(at, patience = PATIENCE, draws = true) {
    /* A page that has just reloaded runs its scripts first. */
    for (const since = real.Date.now(); document.readyState !== "complete" && real.Date.now() - since < patience;) await new Promise(done => real.setTimeout(done, 1));
    const end = goal = Math.max(goal ?? 0, now, Math.round(at));
    await quiet(patience);
    await until(end, patience);
    if (draws) {
      await drawnOnce();
      await quiet(patience);
      await until(end, patience);
    }
    wall += end - now;
    now = end;
    goal = null;
    keep();
    return held;
  }
  async function until(end, patience) {
    for (;;) {
      let next = null;
      for (const timer of timers.values()) if (timer.at <= end && (!next || timer.at < next.at || timer.at === next.at && timer.id < next.id)) next = timer;
      if (!next) break;
      if (next.at > now) { wall += next.at - now; now = next.at; }
      if (next.every === null) timers.delete(next.id); else next.at = now + next.every;
      try { next.run(); } catch (error) { trouble.push(`an error: ${error.message}${whereOf(error)}`); }
      await quiet(patience);
      const bar = document.getElementById("gone");
      if (bar && !bar.hidden && /hasn't come back|doesn't answer/.test(bar.textContent)) stoppedAt = Math.round(now);
    }
  }

  /* --- eyes --- */
  /* Whether it is a page of Erudition's: this machine's own, or another one's by its name. */
  const isOurs = /^https?:$/.test(location.protocol);
  // Tailscale answers with an empty page of its own when nothing runs on the machine that it asked.
  const isNobodys = () => !isOurs || document.readyState === "complete" && !document.querySelector("#app");
  const isDrawn = el => el.checkVisibility({visibilityProperty: true}) && el.getClientRects().length > 0;
  /* What stands behind a dialog is drawn, and can't be pressed. */
  const isSeen = el => isDrawn(el) && !el.closest("[inert]");
  /* Whose page it says it is, above all else: "" on this machine's own. */
  const whose = () => { const name = document.querySelector("#away .whose"); return name && isSeen(name) ? squeeze(name.textContent) : ""; };
  const FIELD = "input:not([type=checkbox], [type=radio], [type=button]), textarea";
  const nameOf = el => el.dataset.k ?? (el.id ? `#${el.id}` : null);
  const labelOf = el => squeeze(el.getAttribute("aria-label") || el.innerText || el.title || el.value).slice(0, 80);
  const stateOf = el => el.getAttribute("aria-pressed") ?? el.getAttribute("aria-checked") ?? el.getAttribute("aria-expanded")
    ?? (el.matches("summary") ? String(el.parentElement.open) : null);
  /* What can be open or closed, or is shown in one of several ways. */
  const folds = () => [...document.querySelectorAll("#app [data-k], #bar [data-k]")].filter(el => isDrawn(el) && !el.matches("a, input:not([data-k^='tick '])"))
    .map(el => ({k: nameOf(el), on: el.matches("input") ? String(el.checked) : stateOf(el), says: el.matches("summary, input") ? "" : labelOf(el)}));
  function controls() {
    const found = [];
    for (const el of document.querySelectorAll("[data-k], #q, #capture-text, #skip, #to-home")) {
      if (!isSeen(el)) continue;
      const box = el.matches("input[type=checkbox], input[type=radio]");
      found.push({k: nameOf(el), tag: el.tagName.toLowerCase(), says: labelOf(el), off: !!(el.disabled || el.getAttribute("aria-disabled") === "true"),
        on: box ? el.checked : stateOf(el), field: el.matches(FIELD), href: el.getAttribute("href"), toast: squeeze(el.closest(".toast")?.textContent)});
    }
    return found;
  }
  const fields = () => [...document.querySelectorAll(FIELD)].map(el => [nameOf(el), el.value, isSeen(el)]);
  const find = (k, nth = 0) => [...document.querySelectorAll(k.startsWith("#") ? k : "[data-k]")].filter(el => nameOf(el) === k && isSeen(el))[nth] ?? null;

  /* Where a person can press the control; null when nothing of it can be hit. */
  function place(k, nth) {
    const el = find(k, nth);
    if (!el) return null;
    el.scrollIntoView({block: "center", inline: "nearest", behavior: "instant"});
    for (const box of el.getClientRects()) {
      for (const [x, y] of [[.5, .5], [.2, .5], [.8, .5], [.5, .2], [.5, .8], [.05, .5]]) {
        const at = [box.left + box.width * x, box.top + box.height * y], hit = document.elementFromPoint(...at);
        if (hit && (el === hit || el.contains(hit) || hit.contains(el) && hit.tagName === "LABEL" || hit.closest("label")?.control === el)) return at;
      }
    }
    const drawn = el.labels?.[0]?.getClientRects()[0];
    return drawn ? [drawn.left + drawn.width / 2, drawn.top + drawn.height / 2] : null;
  }

  /* What each part of the page shows, a line for each piece of text with the
     state of its control. Left out: messages that pass, and open edits with
     what stands around them. */
  const PASSING = "#toasts, #said, #skip, .unseen, .tip, span.said, .new, .graph-hint, .graph-tip, kbd, form.edit, form.compact > p, p[role=status], [role=status]:empty";
  const sectionOf = (el, root) => {
    for (let at = el.parentElement; at && at !== root.parentElement; at = at.parentElement) {
      if (!at.matches("section, nav, article, header, details, fieldset")) continue;
      const head = at.getAttribute("aria-label") ?? at.querySelector(":scope > h2, :scope > .section-head h2, :scope > .row h2, :scope > .head h2, :scope > h3")?.textContent;
      if (head) return squeeze(head).replace(/\d+/g, "#").slice(0, 40);
    }
    return "";
  };
  /* What stands around an open form: the draft or the memory that it is about, and the button that opened it. */
  const BLOCK = ".item, details, .gone, .reader";
  /* That of a thing which is gone stands in a card of its own, under its name. */
  const blockOf = el => {
    const card = el.closest("section.card");
    return el.closest(BLOCK) ?? (card && [...card.children].every(one => one.matches("h2, form.edit")) ? card : el);
  };
  /* A project shows one thing that waits, and a draft that is edited keeps that place (`firstOf` in project.js): a new tab has another one there. */
  const FIRST = ".first-wait";
  /* What Memories' reader shows stays while a word narrows the list to others: a new tab, which knows only the word, shows the first of those. */
  const READER = ".reader", isNarrowedAway = () => !!document.querySelector(READER) && !document.querySelector(".list [aria-current]") && !!document.querySelector(".list [data-k=filter]")?.value.trim();
  /* The memories in hand whose form isn't drawn, since another one is chosen beside the list: their rows say so. */
  const behind = (but = ":not([aria-current])") => [...document.querySelectorAll(`.list [data-k^='row memory ']${but}`)].filter(el => el.textContent.endsWith("Being changed")).map(el => el.dataset.k.slice("row ".length));
  const openForms = () => [...[...document.querySelectorAll("form.edit [data-k^='cancel '], form.edit [data-k^='keep ']")].map(el => el.dataset.k.replace(/^\S+ /, "")),
    ...behind(""),
    ...document.querySelector(`${FIRST} form.edit`) ? [FIRST] : [], ...isNarrowedAway() ? [READER] : []];
  /* An objective whose words are being changed stays where it is, also once another program ticked it. */
  const OBJECTIVE_WORDS = "label span, .words";
  const inHand = () => [...document.querySelectorAll(".objective form.edit")].map(el => squeeze(el.closest(".objective").querySelector(OBJECTIVE_WORDS)?.textContent));
  /* It is drawn past the end of a list that is cut, where a new tab has it behind "Show all": the keys of those in hand, and which of them this tab cut away. */
  const keysInHand = () => [...document.querySelectorAll(".objective form.edit")].map(el => el.closest(".objective").querySelector("[data-k^='objective ']")?.dataset.k).filter(Boolean);
  const cutAway = keys => {
    const notes = [...document.querySelectorAll("[data-k^='all objectives ']")].map(el => el.dataset.k.match(/^all objectives (.*?\.md) /)?.[1]).filter(Boolean);
    return keys.filter(key => ![...document.querySelectorAll("[data-k]")].some(el => el.dataset.k === key) && notes.some(note => key.startsWith(`objective ${note} `)));
  };
  /* One in hand that another program ticked stays in its list, and is counted by that list's "Show all". */
  const keptOnlyHere = all => all.dataset.k?.startsWith("all objectives ") ? [...all.parentElement.querySelectorAll(".objective.done form.edit")].filter(el => el.closest("details") === all.closest("details")).length : 0;
  /* `mine`: the objectives that a person ticked in the tab, or has in hand. They stay there, and a new tab leaves them out once they are done.
     `edited`: the forms that are open in the tab, by their edits' names.
     `behind`: the keys of the objectives in hand that the new tab cut away. */
  function shows(mine = [], edited = [], behind = []) {
    const parts = {}, ticked = new Set(mine), aside = new Set();
    const words = el => [el.querySelector(OBJECTIVE_WORDS)?.textContent ?? "", el.querySelector("[data-k^='objective ']")?.dataset.k.replace(/^.*?\.md /, "") ?? ""];  // a project's page shows the day at the start of an objective apart
    const isMine = el => words(el).flatMap(one => [one, one.replace(/[*`[\]]/g, "").replaceAll("→", "->")]).some(one => ticked.has(squeeze(one)));  // the walker's words have no marks, and an arrow as it is typed (`bare`)
    const isTicked = el => el.matches(".objective.done") && isMine(el);
    /* On a project's page one that is open again keeps its place too, and is held to what it says, not to where. So once something was ticked there,
       "Next", what each group counts and which of the done ones are shown are this tab's own. */
    const isTickedOn = location.hash.startsWith("#/project/") && ticked.size > 0;
    const again = isTickedOn ? [...document.querySelectorAll(".objective:not(.done)")].filter(isMine) : [];
    if (isTickedOn) document.querySelectorAll(".next-up, .goal-head, .goal-list[aria-label=Done] .objective.done, [data-k^='all done ']").forEach(el => aside.add(el));
    const isAllTicked = el => el.matches("details") && !!el.querySelector(".objective") && [...el.querySelectorAll(".objective")].every(isTicked);
    for (const name of edited) {
      if (name === FIRST || name === READER) document.querySelectorAll(name).forEach(el => aside.add(el));
      const [kind, id] = [name.split(" ")[0], name.replace(/^\S+ /, "")];
      for (const el of document.querySelectorAll("[data-k]")) {
        const key = el.dataset.k;
        if (kind === "add" && key === name) aside.add(el);
        if ((kind === "draft" || kind === "memory") && (key === `edit ${id}` || key === `fold ${name}` || key === `same edit ${id}` || key === `save ${name}` || key === `cancel ${name}` || key === `keep ${name}`)) aside.add(blockOf(el));
        if (kind === "memory" && [`row memory ${id}`, `row new ${id}`].includes(key)) {  // its row says that it is being changed, and so does the reader once it is chosen
          aside.add(el);
          if (el.hasAttribute("aria-current")) aside.add(document.querySelector(READER));
        }
      }
    }
    if (edited.some(name => name.startsWith("memory "))) {  // a memory in hand stays whatever the list is narrowed to, so that only the new tab has none
      [...document.querySelectorAll("#app p.muted")].filter(el => el.textContent === "No memory holds this text.").forEach(el => aside.add(el));
      if (document.querySelector(".list [data-k=filter]")?.value.trim()) document.querySelectorAll(".list section > .head").forEach(el => aside.add(el));
    }
    for (const el of document.querySelectorAll(".objective")) if (behind.includes(el.querySelector("[data-k^='objective ']")?.dataset.k)) aside.add(el);
    for (const card of new Set([...aside].map(el => el.closest("section.card")).filter(Boolean))) {  // what is gone may leave a card that no new tab has
      if ([...card.children].every(el => el.matches("h2") || aside.has(el))) aside.add(card);
    }
    for (const id of ["gone", "rail", "bar", "app"]) {
      const root = document.getElementById(id), lines = [], last = [];
      if (root?.checkVisibility({visibilityProperty: true})) {
        const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT, el =>
          el.matches(PASSING) || aside.has(el) || isTicked(el) || isAllTicked(el) || !el.checkVisibility({visibilityProperty: true}) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT);
        for (let el = walker.nextNode(); el; el = walker.nextNode()) {
          const done = el.matches("summary") ? [...el.parentElement.querySelectorAll(".objective.done")].filter(isTicked).length : 0;
          const state = [];
          let own = squeeze([...el.childNodes].filter(node => node.nodeType === 3).map(node => node.data).join(" "))
            .replace(/, (\d+)$/, (whole, count) => done ? `, ${count - done}` : whole)
            .replace(/^Show all \((\d+)\)$/, (whole, count) => `Show all (${count - keptOnlyHere(el)})`);
          if (el.matches("input[type=checkbox], input[type=radio]")) state.push(el.checked ? "on" : "off");
          if (el.matches("select")) state.push(`chosen ${el.value}`);
          if (el.matches("input[type=number], .hex")) state.push(`holds ${el.value}`);
          if (el.matches("img")) state.push(`picture ${el.alt}`);
          for (const name of ["aria-pressed", "aria-checked", "aria-current"]) if (el.hasAttribute(name) && !(edited.includes(READER) && el.closest(".list"))) state.push(`${name.slice(5)} ${el.getAttribute(name)}`);
          if (el.disabled || el.getAttribute("aria-disabled") === "true") state.push("disabled");
          if (isTickedOn && el.closest(".objective")) own = own.replace(/^Next( \u00b7 |$)/, "");
          if (own || state.length) (again.includes(el.closest(".objective")) ? last : lines).push([el.dataset.k ?? "", own, state.join(", "), sectionOf(el, root)]);
        }
      }
      parts[id] = [...lines, ...last.sort((one, other) => one.join() < other.join() ? -1 : 1)];
    }
    parts.title = [["", document.title, "", ""]];
    return parts;
  }

  /* Whether this word stands on a card in which a field holds what a person typed. */
  const isKeptByText = word => [...document.querySelectorAll("#app article")].some(el => el.outerHTML.includes(word) && [...el.querySelectorAll("textarea, input")].some(one => one.value));

  /* The parts of the page that have this word in their text or on an element of
     theirs, each with its section; "the document" where it is neither. */
  function partsWith(word) {
    const found = new Set();
    for (const id of ["gone", "rail", "bar", "app"]) {
      const root = document.getElementById(id);
      for (const el of root ? [root, ...root.querySelectorAll("*")] : []) {
        if (el.closest("form.edit") || !el.textContent.includes(word) && !el.outerHTML.includes(word)) continue;
        const inner = [...el.children].some(one => one.outerHTML.includes(word)), section = sectionOf(el, root);
        if (!inner) found.add(section ? `${id}/${section}` : id);
      }
    }
    return found.size ? found : ["the document"];
  }

  /* All that the page holds, as another person at this browser could read it. */
  function holds(pattern) {
    const found = [], look = (where, text) => { for (const one of new Set(String(text).match(pattern) ?? [])) found.push([where, one]); };
    const typed = els => [...els].map(el => el.value).join("\n");
    let whole = document.documentElement.outerHTML;
    for (const form of document.querySelectorAll("form.edit")) {
      look("an open form", `${form.outerHTML}\n${typed(form.querySelectorAll("input, textarea"))}`);
      whole = whole.replace(form.outerHTML, "");
    }
    const beside = document.querySelector("#peek:not([hidden])");
    if (beside) {
      look("the note beside the view", beside.outerHTML);
      whole = whole.replace(beside.outerHTML, "");
    }
    for (const one of new Set(whole.match(pattern) ?? [])) for (const where of partsWith(one)) found.push([where, one]);
    if (!isOurs) return found;
    look("a field", typed([...document.querySelectorAll("input, textarea")].filter(el => !el.closest("form.edit"))));
    look("the tab's title or address", `${document.title} ${decodeURIComponent(location.href.replace(/%(?![0-9a-f]{2})/gi, "%25"))}`);
    look("the history entry", JSON.stringify(history.state));
    for (const [name, store] of [["the tab's storage", sessionStorage], ["the browser's storage", localStorage]]) {
      look(name, JSON.stringify(Object.fromEntries(Object.entries({...store}).filter(([key]) => key !== KEPT))));
    }
    look("a cookie", document.cookie);
    return found;
  }

  /* A page waits with what is new while a person types, has selected a text,
     or left something in a field that it doesn't take. */
  function isWriting() {
    const at = document.activeElement, chosen = getSelection();
    return !!at?.matches(`${FIELD}, select`) && at.id !== "q" && at.id !== "capture-text" || !!chosen && !chosen.isCollapsed || !!document.querySelector("[aria-invalid=true]");
  }

  /* What stands under the list of the machines: the switch, the code and who is paired; null where it isn't drawn.
     An account is only told of it, in the words beside the switch's name. */
  function door() {
    const row = document.getElementById("set-pages"), box = row?.querySelector("[data-k='machine pages']");
    if (!row) return null;
    const about = squeeze(row.querySelector("#pages-about")?.textContent);
    return {may_change: !!box, on: box ? box.checked : about.startsWith("On."), turning: !!row.querySelector("[role=status]"), address: box ? squeeze(row.querySelector("code")?.textContent) : "",
      bad: [...row.querySelectorAll(".bad")].map(el => squeeze(el.textContent)), code: squeeze(document.querySelector("p.code .unseen")?.textContent).replaceAll(" ", ""),
      code_says: [...document.querySelector("[data-k='code']")?.closest("section").querySelectorAll("p") ?? []].map(el => squeeze(el.textContent)),
      removed: squeeze(document.querySelector("[data-k='paired']")?.closest("section").querySelector("p:not(.question p)")?.textContent),
      rows: [...document.querySelectorAll("ul.paired > li")].map(el => ({name: squeeze(el.querySelector("b")?.textContent), says: squeeze(el.querySelector("small")?.textContent), asks: squeeze(el.querySelector(".question p")?.textContent)})),
      paired: box ? [...document.querySelectorAll("ul.paired > li b")].map(el => squeeze(el.textContent)) : (about.match(/Paired with (.*)\.$/)?.[1] ?? "").split(", ").filter(Boolean)};
  }

  function look() {
    const gone = document.getElementById("gone"), app = document.getElementById("app");
    const taken = {at: isNobodys() ? "the browser's own page" : location.hash, born: performance.timeOrigin, title: document.title, busy: app?.getAttribute("aria-busy") !== "false", now: Math.round(now), stopped: stoppedAt, open, sent, known, missed, passed, waits: [...waits.values()], mute: [...mute], told, barrier: barrier(), behind: behind(), rows: [...document.querySelectorAll(".set .said")].map(el => [el.closest(".set").id, squeeze(el.textContent)]), writes: isWriting(),
      out: gone && !gone.hidden ? squeeze(gone.textContent) : "", controls: controls(), fields: fields(), forms: forms(), entered: entered(), door: door(), whose: whose(),
      toasts: [...document.querySelectorAll("#toasts .toast")].map(el => squeeze(el.textContent)),
      said: said.splice(0), answers: answers.splice(0), trouble: trouble.splice(0), leaks: leaks.splice(0), flashed: flashed.splice(0),
      held: secrets ? holds(secrets) : [], text: squeeze(see(document.body?.innerText ?? ""))};
    return taken;
  }

  /* Whether the page drew its view and waits for no answer. */
  const isThere = () => open === 0 && document.getElementById("app")?.getAttribute("aria-busy") === "false" && !!document.querySelector("#rail [data-k]");

  /* What leads out of the page stays unopened; the page still hears the press. From another machine's page the way back leads to this one's. */
  addEventListener("click", event => {
    const link = event.target.closest?.("a[href]");
    if (link && new URL(link.href, location.href).origin !== location.origin && link.dataset.k !== "back to visitor") event.preventDefault();
  });

  let hidden = false;
  Object.defineProperty(document, "hidden", {get: () => hidden, configurable: true});
  Object.defineProperty(document, "visibilityState", {get: () => hidden ? "hidden" : "visible", configurable: true});

  /* No listener for "pagehide": Chromium has ended the page's questions by then, and tells the page
     so after the first listener, which has to be the page's own. */
  addEventListener("beforeunload", () => { leaves = real.Date.now(); keep(); });
  Object.defineProperty(window, "__walk", {value: {
    realTimeout: real.setTimeout,
    begin(at, elapsed, lot, source) { if (!before) { wall = at; now = elapsed; seed = lot; this.secrets(source); } },
    jump(ms) { wall += ms; keep(); },
    clock(at, elapsed) { wall = at; now = elapsed; keep(); },
    advance, look, door, shows, isThere, place, find: (k, nth) => !!find(k, nth),
    net(one) { for (let i = 0; i < (one.times ?? 1); i++) faults.push(one.for === undefined ? {...one} : {...one, until: now + one.for}); },
    /* No fault waits any more, and no control has the focus, for which a view may keep what it shows. */
    calm() { faults = []; document.activeElement?.blur(); },
    untold: () => untold,
    now: () => now,
    forms, openForms, inHand, keysInHand, cutAway, isKeptByText,
    /* Lets go of the field that a person writes in or of what they selected, and says which it was. */
    rest() {
      const at = document.activeElement, key = at?.matches?.(`${FIELD}, select`) ? nameOf(at) : null;
      at?.blur();
      getSelection().removeAllRanges();
      return key;
    },
    /* A tab that stood on the browser's own page, or on another machine's, has no clock of the walk's: it goes on from now.
       `source`: what it may not show at the address where it was not since then. */
    catchUp(at, elapsed, source) {
      if (elapsed > now) { wall = at; now = elapsed; keep(); }
      if (source !== null && elapsed > stoodAt) this.secrets(source);
    },
    /* What the server says to a question that no control of the page asks: its status, and the reason for a no; nothing once it is gone. */
    async asks(path, body) {
      const answer = await real.fetch(path, {method: "POST", headers: {"Content-Type": "application/json", "X-Erudition-Key": sessionStorage.getItem("key") ?? ""}, body: JSON.stringify(body)}).catch(() => null), text = await answer?.text();
      if (!answer) return [0, ""];
      note(path, answer.status, text, secrets);
      return [answer.status, text];
    },
    isWell: () => !faults.some(one => one.until > now),
    /* How many of the failures that were laid out for so many questions have come true. */
    met: () => met,
    seen() { see(document.body?.innerText ?? ""); return [...seen]; },
    given: () => [...given],
    /* The server is gone, and with it what it hadn't answered. */
    cut() { cuts.forEach(end => end()); cuts.clear(); },
    hide(set) { hidden = set; document.dispatchEvent(new Event("visibilitychange")); },
    /* A person went to another tab and is back: a page that was visible all along takes the event for nothing. */
    comesBack() { this.hide(true); this.hide(false); },
    secrets(source) { if (source !== hides) told = false; hides = source; secrets = source ? new RegExp(source, "g") : null; keep(); },
    held: () => secrets ? holds(secrets) : [],
    folds, click(k) { const el = [...document.querySelectorAll("[data-k]")].find(el => el.dataset.k === k && isDrawn(el)); el?.click(); return !!el; },
    focus(k, nth) { const el = find(k, nth); el?.focus(); return !!el && document.activeElement === el; },
    /* A list's next entry, or the one before. An arrow does this on Linux and Windows, and opens the list on a Mac, where no script reaches it. */
    choose(k, by) {
      const el = find(k), at = el?.matches("select") ? Math.min(Math.max(el.selectedIndex + by, 0), el.length - 1) : -1;
      if (at < 0) return false;
      if (at !== el.selectedIndex) {
        el.selectedIndex = at;
        for (const name of ["input", "change"]) el.dispatchEvent(new Event(name, {bubbles: true}));
      }
      return true;
    },
    select(k, nth) {
      const el = find(k, nth), text = el && document.createTreeWalker(el, NodeFilter.SHOW_TEXT).nextNode();
      if (text) getSelection().setBaseAndExtent(text, 0, text, Math.min(4, text.length));
      return !!text;
    },
    /* Also of a field that a menu lies over. */
    value: k => (find(k) ?? document.querySelector(`[data-k="${k}"]`))?.value ?? null,
    fill(k, text) { const el = find(k); if (el.value !== text) { el.value = text; el.dispatchEvent(new Event("input", {bubbles: true})); } },
    unselect() { getSelection().removeAllRanges(); },
  }});
})();
