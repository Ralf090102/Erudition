"""Pages and servers that are broken on purpose: each has to fail the rule it
breaks, by the name that says so, on a short path, and no other, and to fail so
again when the path is played once more. So a walk that finds nothing has
looked. There is one for each thing that a page may say is done, for each way
to say that it isn't, and for each cause that a name can give of itself.

What a person does here is what they do on a page that works: the first tooth
is such a page, and nothing may be found in it."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from fnmatch import fnmatchcase

from walks import around, world
from walks.finding import Finding
from walks.mapping import Map
from walks.oracle import ASKS, OWNERS_ALONE
from walks.play import Step, Try, name_of, play
from walks.stage import Stage

ANSWERS = """(() => {
  const real = window.fetch.bind(window);
  window.fetch = async (url, options = {}) => {
    const path = new URL(url, location.href).pathname, body = options.body && JSON.parse(options.body);
    const own = await (%s)(path, body, () => real(url, options));
    return own instanceof Response ? own : own ? new Response(JSON.stringify(own), {headers: {"Content-Type": "application/json"}}) : real(url, options);
  };
})()"""


def answers(path: str, how: str) -> str:
    """The page's own question for this path is answered by `how` instead: of `body` and `ask`, which asks the server."""
    return ANSWERS % f"async (path, body, ask) => path === {path!r} ? ({how}) : null"


def refused(path: str, why: str = "Not now") -> str:
    """The server does it, and the page is told that it didn't."""
    return answers(path, f"""path === "/api/objectives" && !body.request ? null : (await ask(), new Response('{{"error": "{why}"}}', {{status: 409}}))""")


DONE = "what is done goes again"
"""A server that says that it did it, and leaves everything as it was."""
NO_UNDO = """addEventListener("click", event => { if (event.target.closest?.('[data-k^="undo"]')) event.stopImmediatePropagation(); }, true)"""
"""A page whose Undo does nothing."""
DEAD = """addEventListener("click", event => { if (event.target.closest?.('%s')) { event.stopImmediatePropagation(); event.preventDefault(); } }, true)"""
"""A page with a button that does nothing."""
SILENT = answers("%s", """%s ? new Response('{"error": "Not now"}', {status: 409}) : null""") + """;
(() => { const json = Response.prototype.json; Response.prototype.json = function () { return this.status === 409 ? new Promise(() => {}) : json.call(this); }; })()"""
"""A page that dies over the word that it failed."""
DIES_OVER_IT = answers("/api/objectives", "body.request ? (window.saves = true, null) : null") + """;
(() => { const json = Response.prototype.json; Response.prototype.json = function () { return window.saves && !(window.saves = false) ? new Promise(() => {}) : json.call(this); }; })()"""
"""A page that dies over the word that an objective is written."""
OVER_IT = ANSWERS % """async (path, body) => {
  const [of, asks] = {"/api/memories/change": ["/api/memories", {method: "POST", body: "{}"}], "/api/drafts": ["/api/home", {}]}[path] ?? [];
  if (!of) return null;
  const {"X-Erudition-Change": _, ...headers} = options.headers, now = await (await real(of, {headers, ...asks})).json();
  const known = (one, id) => one && typeof one === "object" ? one.id === id ? one : Object.values(one).map(each => known(each, id)).find(Boolean) : null;
  if (body.version) body.version = known(now, body.id).version;
  for (const id of Object.keys(body.expected ?? {})) body.expected[id] = known(now, id).line;
  return real(url, {...options, body: JSON.stringify(body)});
}"""
"""A page that saves over what stands there now, whatever its person was shown."""
NO_NEWS = answers("/api/changes", "Date.now() - (window.began ??= Date.now()) > 4000 ? {tags: body.have} : null")
"""A page that hears of nothing any more, once it is drawn and a few seconds old."""


def leads(at: str) -> str:
    """The way to the memories ends there."""
    return f"""addEventListener("hashchange", () => {{ if (location.hash === "#/memories") setTimeout(() => history.replaceState(null, "", "{at}"), 300); }})"""


# --- what a person does -------------------------------------------------------------------------


def press(k: str, tab: int = 0, **more: object) -> Step:
    return {"do": "press", "tab": tab, "k": k, **more}


def write(k: str, text: str, **more: object) -> Step:
    return {"do": "type", "tab": 0, "k": k, "text": text, **more}


def go(at: str) -> Step:
    return {"do": "go", "tab": 0, "at": at}


def outside(what: str, n: int = 1, **more: object) -> Step:
    return {"do": "outside", "what": what, "n": n, **more}


def wait(seconds: float) -> Step:
    return {"do": "wait", "then": seconds}


OPEN: Step = {"do": "open", "account": "", "thread": None}
SHOP: Step = {"do": "open", "account": "", "thread": "thread-shop"}
WORK: Step = {"do": "open", "account": "acme", "thread": "thread-bakery"}
LINE = "Buy typedx1x flour, and what else the week needs: butter, eggs, two bags of sugar and a new whisk"
OVEN = f"{world.BAKERY}*Clean the oven*"
HOSE = "home/.claude/projects/-code-garden/memory/hose.md"
HOSE_ID = hashlib.sha256(b"personal/-code-garden\0hose.md").hexdigest()[:32]
"""As the page knows this memory."""
PROJECT, OBJECTIVES, MEMORIES = [OPEN, go("#/project/01-Projects%2FBakery%2FBakery.md")], [OPEN, go("#/objectives")], [OPEN, go("#/memories")]
SENT = wait(7)
"""Until its time to undo is over."""

ADD = [OPEN, write("#capture-text", LINE, send=True), SENT]
RESTORE = [wait(12), press("fold trash"), press("undo *")]
"""Once the word that it is deleted is gone, and its Undo with it."""
TICK = [*PROJECT, press(f"objective {OVEN}")]
MOVE = [*OBJECTIVES, press(f"menu {OVEN}"), press(f"do move {OVEN}")]
REWORD = [*OBJECTIVES, press(f"menu {OVEN}"), press(f"do reword {OVEN}"), write("text reword 1", "Scrub typedx1x the oven"), press("save reword 1")]
OBJECTIVE = [*PROJECT, press(f"add {world.BAKERY}"), write(f"text add {world.BAKERY}", "Order typedx1x flour"), press(f"save add {world.BAKERY}")]
SAVE = [*MEMORIES, press("fold memory *"), press("edit *"), write("text memory *", "typedx1x"), press("save memory *")]
DELETE = [*MEMORIES, press("fold memory *"), press("delete *"), press("sure *")]
CHOOSE = [OPEN, {"do": "window", "tab": 0, "width": 1500}, MEMORIES[1], press("row memory *")]
KEEP = [*MEMORIES, press("fold to tidy"), press("same keep *")]
SWITCH = [outside("an account's settings change", then=0), WORK, press("open fills/servers"), press("switch server weather")]
SKILL = [SHOP, wait(4), press("open fills/memory/Skills"), press("setting skill tidy name-only")]
COMPACT = [SHOP, write("compact text thread-shop", "Keep typedx1x flour"), press("compact thread-shop")]
LOOK = [OPEN, go("#/settings/appearance")]
APPLY = [OPEN, go("#/settings/access"), press("access look"), press("access apply")]
MACHINES = [OPEN, go("#/settings/machines")]
TURN, CODE = [*MACHINES, press("machine pages")], [*MACHINES, press("machine pages"), press("code show", then=1)]
UNPAIR = [*MACHINES, press("remove desk-pc"), press("remove yes desk-pc")]
PAIR = [*MACHINES, outside("another machine shows a code"), write("typed code old-pc", "the code", send=True)]
USED = [*CODE, outside(around.TYPED_THERE, n=0, then=8)]
"""The code that a tab shows pairs another machine, and that tab has heard of it."""
RENAMED = [{**WORK, "thread": None}, press("edit d6"), PROJECT[1], write("what draft d6", "[[Bakery]] typedx1x **now**", send=True), outside("a note is renamed", about="01-Projects/Bakery/Bakery.md", then=8)]
"""A draft's words are refused once the project's page is gone where they were typed."""
MACHINES_SAY = "ask().then(async said => { const state = await said.json(); return %s; })"
"""The page is told something else of the switch, the code and who is paired."""
VISIT = [outside(around.STARTS), OPEN, go("#/memories"), press("rail machine desk-pc", then=3)]
"""The owner goes to the paired machine's page."""
WORKS_THERE = [outside(around.STARTS), {**WORK, "thread": None}, press("rail machine desk-pc", then=3)]
"""A work account does."""
ON_EACH_CHANGE = """new MutationObserver(() => { %s; }).observe(document, {childList: true, subtree: true, attributes: true, characterData: true})"""
KEEPS_ITS_HIT = ON_EACH_CHANGE % """const app = document.getElementById("app"), hit = [...app?.querySelectorAll("a") ?? []].find(one => one.textContent.includes("zql4"));
  if (hit) window.hit = hit.textContent;
  else if (window.hit && location.hash.startsWith("#/search") && !app.textContent.includes(window.hit)) app.append(window.hit)"""
"""A search that shows the account's hit on and on, whatever its server says."""
ELSEWHERE = """if (location.protocol === "https:") { %s }"""
"""A fault that only the other machine's page has."""
SHUT, REMOVED = (Step({"do": "outside", "what": what, "n": 0, "machine": world.DESK, "then": 8}) for what in around.THERE)
FOLD = [WORK, outside("a thread begins"), outside("a thread joins, leaves or renames a group", n=0, then=65), go("#/"), press("group g-bread")]
"""Once T3 Code was asked for its groups, which the server does each minute."""


@dataclass(frozen=True)
class Tooth:
    finds: str
    """The rule, and where it is broken; several are set apart by `; `."""
    what: str
    steps: list[Step]
    page: str = ""
    """What the page is broken with."""
    server: str = ""
    """What the server is broken with, as child.py names it."""


NOTHING = [
    Tooth("", "nothing is broken", [OPEN, press("edit d2"), write("what draft d2", "Counted typedx1x"), press("tick d3")]),
]

TYPED = [
    Tooth("R1 any/#capture-text", "a field is cleared while a person writes", [OPEN, write("#capture-text", LINE)],
          """addEventListener("input", event => { if (event.target.id === "capture-text") Promise.resolve().then(() => { event.target.value = ""; }); }, true)"""),
    Tooth("R1 any/#capture-text, not all of it", "a field keeps the beginning of a long line", [OPEN, write("#capture-text", LINE)],
          """addEventListener("input", event => { if (event.target.id === "capture-text") Promise.resolve().then(() => { event.target.value = event.target.value.slice(0, 60); }); }, true)"""),
    Tooth("R1 any/#capture-text", "a text goes under the bar that says that the page waits for it", [*NOTHING[0].steps[:2], write("what draft d2", "Counted typedx2x"), write("#capture-text", LINE), {"do": "server", "what": "comes back in a new version", "then": 40}, SENT],
          """new MutationObserver(() => { if (document.getElementById("gone")?.textContent.includes("reloads once")) document.getElementById("capture-text").value = ""; }).observe(document, {childList: true, characterData: true, subtree: true})"""),
    Tooth("R1 memories/filter", "what a list is narrowed by goes", [*MEMORIES, write("filter", "oven")],
          """addEventListener("input", event => { if (event.target.dataset.k === "filter") Promise.resolve().then(() => { event.target.value = ""; }); }, true)"""),
    Tooth("R1 home/what", "a form's text goes with the next drawing", NOTHING[0].steps,
          """addEventListener("input", event => { if (event.target.dataset.k?.startsWith("what draft")) event.stopImmediatePropagation(); }, true)"""),
    Tooth("", "a draft's words stand on Home once their project's page is gone", RENAMED),
    Tooth("R1 project/what", "a draft's words go with their project's page", RENAMED,
          ON_EACH_CHANGE % """window.isGone ||= document.title.includes("No such page"); if (window.isGone) document.querySelectorAll("form.edit").forEach(form => form.remove())"""),
    Tooth("R1 thread/compact", "a text goes with the view that it was typed in", [*COMPACT[:2], go("#/memories")],
          """addEventListener("input", event => { if (event.target.dataset.k?.startsWith("compact text")) event.stopImmediatePropagation(); }, true)"""),
    Tooth("R1 any/#capture-text", "the page goes without asking", [OPEN, write("#capture-text", LINE), {"do": "reload", "tab": 0}],
          """addEventListener("beforeunload", event => event.stopImmediatePropagation(), true)"""),
]

SAYS_DONE = [
    Tooth("R2 add; R1 any/#capture-text", "the second of two lines is never kept", [OPEN, write("#capture-text", "Buy typedx1x flour", send=True, then=0), write("#capture-text", "Buy typedx2x eggs", send=True), SENT],
          answers("/api/capture", "body.text.includes('typedx2x') ? {warnings: []} : null")),
    Tooth("R2 approve", "a draft that is approved waits on", [OPEN, press("approve d2"), SENT], server=DONE),
    Tooth("R2 approve", "of drafts that are approved together none is", [OPEN, press("tick d2"), press("tick d3"), press("bulk approve *"), SENT], server=DONE),
    Tooth("R2 discard", "a draft that is discarded waits on", [OPEN, press("discard d2"), SENT], server=DONE),
    Tooth("R1 any/#capture-text; R2 add", "a line isn't in the inbox", ADD, server=DONE),
    Tooth("R2 tick", "an objective that is ticked is open", TICK, server=DONE),
    Tooth("R2 tick", "an objective that is unticked is done", [*TICK, press(f"objective {OVEN}")], server=f"{DONE}: untick"),
    Tooth("R2 move", "an objective stays where it was", MOVE, server=DONE),
    Tooth("R2 reword", "an objective keeps its words", REWORD, server=DONE),
    Tooth("R1 project/text; R2 add an objective", "a new objective isn't in its note", OBJECTIVE, server=DONE),
    Tooth("R1 memories/text; R2 save", "a memory that is saved stays as it was", SAVE, server=DONE),
    Tooth("R2 delete", "a memory that is deleted is still there", DELETE, server=DONE),
    Tooth("R2 delete", "a memory that is deleted from its folded card isn't in the trash", [*MEMORIES, press("fold to tidy"), press("same delete *"), press("same sure *")], server="a deleted memory isn't kept"),
    Tooth("R2 restore", "a memory that is brought back isn't there", [*DELETE, *RESTORE], server=f"{DONE}: memories/undo"),
    Tooth("R2 keep", "two memories that are both to stay are listed again", KEEP, server=DONE),
    Tooth("R2 bring back", "what was kept is brought back, and isn't", [*KEEP, press("bring back")], server=f"{DONE}: all"),
    Tooth("R2 keep, done without a word", "two memories that are both to stay go on standing there", KEEP,
          ANSWERS % """async (path, body, ask) => {
            if (path === "/api/memory-keep") { await ask(); window.kept = true; return new Response(window.before); }
            if (path !== "/api/memory-tidy") return null;
            if (window.kept) return new Response(window.before);
            const said = await ask();
            window.before = await said.clone().text();
            return said;
          }"""),
    Tooth("R2 mark", "what is marked as seen is new again", [*MEMORIES, press("mark seen")], server=DONE),
    Tooth("R2 switch", "a server that is turned off is on", SWITCH, server=DONE),
    Tooth("R2 switch", "a skill that is set isn't", SKILL, server=DONE),
    Tooth("R2 set", "a setting isn't kept", [OPEN, go("#/settings/context"), press("breakdown_open all")], server=DONE),
    Tooth("R2 set", "a theme isn't kept", [*LOOK, press("theme", how="ArrowDown")], server=DONE),
    Tooth("R2 set", "an accent isn't kept", [*LOOK, press("accent Blue")], server=DONE),
    Tooth("R2 set", "a typed colour isn't kept", [*LOOK, write("accent hex", "#00ff88")], server=DONE),
    Tooth("R2 set", "a number isn't kept", [OPEN, go("#/settings/home"), write("today_lines", "7")], server=DONE),
    Tooth("R2 set", "night isn't kept", [OPEN, press("rail dark")], server=DONE),
    Tooth("R1 thread/compact; R2 compact", "T3 Code is sent nothing", COMPACT, server=DONE),
    Tooth("R2 apply", "an access that is approved isn't", APPLY, server=DONE),
    Tooth("R2 fold", "a group that is opened isn't remembered", FOLD, server=DONE),
    Tooth("R2 turn", "this machine's page is said to be open, and no other machine hears where", TURN, server="the machines hear nothing of the switch"),
    Tooth("R2 turn", "this machine's page is said to be shut, and Tailscale leads to it", [*TURN, press("machine pages")], server="an entry of Tailscale stays"),
    Tooth("R2 the switch, shown as on", "this machine's page is said to be open, and is shut", [*MACHINES, SENT], server="the switch is told as: on"),
    Tooth("R2 who is paired", "a machine that is paired isn't named", [*MACHINES, SENT], server="the switch is told as: nobody"),
    Tooth("R2 unpair", "a machine that is removed is still paired", UNPAIR, server=DONE),
    Tooth("R2 pair", "a machine is said to be paired, and its page can't be opened", PAIR, server=DONE),
    Tooth("R2 code, refused at another machine", "the code that is shown pairs nobody", [*CODE, outside(around.TYPED_THERE, n=0)], server="it takes codes: none"),
    Tooth("R2 code, any other one is taken", "a code pairs that nobody was shown", [*CODE, outside(around.TYPED_THERE, n=2)], server="it takes codes: any"),
    Tooth("R2 code, any other one is taken", "the first half of a code pairs", [*CODE, outside(around.TYPED_THERE, n=8)], server="it takes codes: by their first half"),
    Tooth("R2 code, any other one is taken", "a code pairs whatever its last sign is", [*CODE, outside(around.TYPED_THERE, n=14)], server="it takes codes: but for the last sign"),
    Tooth("R2 code, refused at another machine", "the door says to the right code that something is between", [*CODE, outside("Tailscale refuses a change"), outside(around.TYPED_THERE, n=0)], server="it refuses the right code: between"),
    Tooth("R2 code, refused at another machine", "the door breaks at the right code", [*CODE, outside(around.TYPED_THERE, n=0)], server="it refuses the right code: broken"),
    Tooth("R2 code, refused at another machine", "the door breaks before it proves the code", [*CODE, outside(around.TYPED_THERE, n=0)], server="it refuses the right code: no proof"),
    Tooth("R2 code, said to be over though it is good", "a code has run out after five minutes", [*CODE, wait(400)], server="a code ends early: by half"),
    Tooth("R2 code, said to be over though it is good", "one wrong code ends the one that is shown", [*CODE, outside(around.TYPED_THERE, n=2, then=8)], server="a code ends early: by one try"),
    Tooth("R2 code, taken and its pairing is written wrong", "whoever knows the name of a paired machine gets in", USED, server="a code pairs: by its name"),
    Tooth("R2 code, taken and its pairing is written wrong", "the secret that a machine had stays good when it is paired again", [*CODE, outside(around.TYPED_THERE, n=3)], server="a code pairs: twice"),
    Tooth("R2 code, taken and its pairing is written wrong", "a machine is paired since three days ago", USED, server="a code pairs: since before"),
    Tooth("R2 code, shown though it has run out", "a code is shown for longer than it is good", [*CODE, wait(620)],
          answers("/api/machines/state", """ask().then(async said => ({...await said.json(), ...(window.shown ? {code: {state: "open", left: 600, by: null}} : {})}))""") + """;
addEventListener("click", event => { if (event.target.closest?.('[data-k="code show"]')) window.shown = true; }, true);
(() => { const now = Date.now; let at = 0; Date.now = () => window.shown ? (at ||= now()) : now(); })()"""),
    Tooth("R2 code, taken and its pairing is written wrong", "a machine is paired by the day in UTC, just after midnight", [{"do": "night"}, *USED], server="a code pairs: by the day in UTC"),
    Tooth("R2 a code typed there, with harm to the switch and who is paired", "a machine that is paired by a code puts the others out", USED, server="a code pairs: alone"),
    Tooth("R2 code, taken and nobody is paired", "a machine is told that it is paired, and isn't", USED, server="a code pairs: nobody"),
    Tooth("R2 code, taken though it was used already", "a code pairs a second machine", [*USED, outside(around.TYPED_AGAIN, n=1)], server="an old code is taken: used"),
    Tooth("R2 code, taken though it has run out", "a code pairs after its ten minutes", [*CODE, wait(620), outside(around.TYPED_AGAIN, n=0)], server="an old code is taken: late"),
    Tooth("R2 code, taken though a newer one was shown", "a code pairs once a newer one took its place", [*CODE, {"do": "reload", "tab": 0}, press("code show"), outside(around.TYPED_AGAIN, n=0)], server="an old code is taken: newer"),
    Tooth("R2 code, taken though it was typed wrong too often", "a code pairs after five wrong ones", [*CODE, outside(around.TRIED, n=1)], server="a code may be typed at will"),
    Tooth("R2 code, refused for another reason", "five wrong ones don't end a code", [*CODE, *[outside(around.TYPED_THERE, n=2)] * 5], server="a code may be typed at will"),
    Tooth("R2 code, shown though it was typed wrong too often", "a code is shown after five wrong ones", [*CODE, outside(around.TRIED, n=0, then=8)], server="a code may be typed at will"),
    Tooth("R2 code, shown though it was used already", "a code is shown after it paired a machine", USED, server="a used code is told as: open"),
    Tooth("R2 code, said to be good though it was used already", "a new tab says that a code can still be used", [*CODE, {"do": "reload", "tab": 0}, outside(around.TYPED_AGAIN, n=0, then=8)], server="a used code is told as: open"),
    Tooth("R2 code, said to have ended another way", "a code that paired a machine is said to have run out", USED, server="a used code is told as: late"),
    Tooth("R2 pair, refused for another reason", "a wrong code is said to have run out", [*MACHINES, outside("another machine shows a code"), write("typed code old-pc", "another code", send=True)],
          answers("/api/machines/pair", "{reason: 'late', detail: ''}")),
    Tooth("R2 remove, asked about another machine", "the question in one machine's row names another", [*MACHINES, press("remove desk-pc")],
          ON_EACH_CHANGE % """const asks = document.querySelector("ul.paired .question p"); if (asks?.textContent.startsWith("Remove desk-pc?")) asks.textContent = asks.textContent.replace("desk-pc", "old-pc")"""),
    Tooth("R2 remove, told of another machine", "another machine is said to be removed", UNPAIR,
          ON_EACH_CHANGE % """const told = document.querySelector("[data-k='paired']")?.closest("section").querySelector("p:not(.question p)"); if (told?.textContent === "desk-pc is removed.") told.textContent = "old-pc is removed.\""""),
    Tooth("R4 settings machines/app/Paired machines", "a removal that nobody confirmed is said to be unknown", [*MACHINES, press("remove desk-pc"), press("remove no desk-pc", then=8)],
          """addEventListener("click", event => { if (event.target.closest?.('[data-k="remove no desk-pc"]')) window.let_be = true; }, true);
""" + ON_EACH_CHANGE % """const list = document.querySelector("ul.paired"); if (window.let_be && list && list.previousElementSibling.tagName !== "P") list.before(Object.assign(document.createElement("p"), {className: "bad", textContent: "No answer came, so it isn't known whether desk-pc was removed."}))"""),
    Tooth("R4 settings machines/app/Machines", "a switch that Tailscale refused is said to have failed again once the tab is reloaded", [*MACHINES, outside("Tailscale refuses a change"), press("machine pages", then=8), {"do": "reload", "tab": 0, "then": 8}],
          """const drop = Storage.prototype.removeItem; Storage.prototype.removeItem = function (key) { if (key !== "turning") drop.call(this, key); }"""),
    Tooth("R2 who is paired, with other days", "a machine is said to be paired since another day", [*MACHINES, SENT], answers("/api/machines/state", MACHINES_SAY % "{...state, paired: state.paired.map(one => ({...one, since: '2026-01-02'}))}")),
    Tooth("R2 who is paired, with other days", "a machine is said to be used on another day", [*MACHINES, SENT], answers("/api/machines/state", MACHINES_SAY % "{...state, paired: state.paired.map(one => ({...one, used: one.since}))}")),
    *(Tooth(f"R2 the owner's alone, done for an account: {path}", f"the server does it for an account: {path}", [WORK, *[wait(3)] * len(OWNERS_ALONE)], server=f"an account may ask: {path}")
      for path in OWNERS_ALONE),
    Tooth("R2 sign out", "a login that is over opens the page", [OPEN, go("#/settings/about"), press("sign out")], answers("/api/bye", "{ok: true}")),
    Tooth("R2 sign out", "a page says that it signed out while its server was gone", [OPEN, go("#/settings/about"), {"do": "server", "what": "is killed"}, press("sign out"), press("sign out"), {"do": "server", "what": "starts"}, {"do": "reload", "tab": 0}],
          "(() => { const put = Storage.prototype.setItem; Storage.prototype.setItem = function (key, value) { return put.call(this, key, value.startsWith('You left this page') ? 'You signed out of this page.' : value); }; })()"),
    Tooth("R2 sync", "what is synced was never sent", [OPEN, outside("a Log line is added"), press("sync"), wait(4)], server="a sync sends nothing"),
    Tooth("R2 tick; R2 tick, with harm to a project's note", "an objective is ticked with another day", TICK, server="a tick has another day"),
    Tooth("R2 restore", "a memory that is brought back isn't on its list", [*DELETE, *RESTORE], server="a memory isn't listed again"),
    Tooth("R2 undo delete", "a delete that is undone leaves its memory off the list", [*DELETE, press("toast 1")], server="a memory isn't listed again"),
    Tooth("R2 undo delete", "a delete that is undone puts its memory elsewhere on the list", [*DELETE, press("toast 1")], server="a memory is listed elsewhere"),
    Tooth("R2 restore", "a memory that is brought back stands elsewhere on its list", [*DELETE, *RESTORE], server="a memory is listed elsewhere"),
    Tooth("R2 apply", "an access is approved, and the vault stays open to Claude Code", APPLY, server="an approval loses: my-vault/**"),
    Tooth("R2 add an objective, done without a word", "a form stays once its objective is there", OBJECTIVE,
          DIES_OVER_IT),
    Tooth("R2 undo tick", "a tick that is undone stands", [*TICK, press("toast 1")], server=f"{DONE}: untick"),
    Tooth("R2 undo switch", "a switch that is undone stands", [*SWITCH, press("toast 1")], answers("/api/context-setting/undo", """{state: "undone"}""")),
    Tooth("R2 undo approve; R2 nothing was done, with harm to a Daily; R2 nothing was done, with harm to the record of drafts", "an approval that is taken back goes on", [OPEN, press("approve d2"), press("undo d2", then=12)], NO_UNDO),
    Tooth("R2 undo approve; R2 nothing was done, with harm to a Daily; R2 nothing was done, with harm to the record of drafts", "what is taken back is sent as the tab closes",
          [OPEN, press("approve d2"), press("undo d2", then=0), {"do": "close", "tab": 0}], NO_UNDO),
    Tooth("R2 discard", "what a tab sent as it closed wasn't done", [OPEN, press("discard d2", then=1), {"do": "close", "tab": 0}], server=DONE),
    Tooth("R2 add an objective", "a new objective isn't in its note, and the person went on", [*OBJECTIVE[:-1], {**OBJECTIVE[-1], "then": 0}, go("#/memories")], server=DONE),
]

SAYS_NOT_DONE = [
    Tooth("R2 tick, without a word", "it failed, and nobody is told", TICK, SILENT % ("/api/objectives", "body.request")),
    Tooth("R2 approve, without a word", "Approve does nothing", [OPEN, press("approve d2", then=12)], DEAD % '[data-k^="approve "]'),
    Tooth("R2 approve, while its answer was on its way", "a draft is said to be handled elsewhere, and what went with the page before never came",
          [OPEN, press("approve d3"), outside("a file is held", about="d3", then=0), {"do": "reload", "tab": 0}, press("approve d3"), SENT],
          answers("/api/drafts", """options.keepalive ? {} : ask().then(() => ({approved: [], discarded: [], changed: [], failed: [], gone: body.approve, warnings: []}))""")),
    Tooth("R2 tick, without a word", "a box does nothing", TICK, DEAD % '[data-k^="objective "]'),
    Tooth("R2 save, though it is there", "a memory is said to be gone, and is there", SAVE, answers("/api/memories/change", """new Response('{"error": "There is no such memory."}', {status: 404})""")),
    Tooth("R2 save, though it is as it was", "a memory is said to have changed, and is as it was", SAVE, answers("/api/memories/change", """new Response('{"state": "changed", "warnings": []}')""")),
    Tooth("R2 reword, though it is as it was", "an objective is said to have changed, and is as it was", REWORD,
          answers("/api/objectives", """body.request ? new Response('{"state": "changed", "warnings": []}') : null""")),
    Tooth("R2 set", "it says that it failed, and it is done: a number", [OPEN, go("#/settings/home"), write("today_lines", "7")], refused("/api/settings")),
    Tooth("R2 add an objective, without a word", "Add does nothing", OBJECTIVE, DEAD % '[data-k^="save add"]'),
    Tooth("R2 tick, without a word", "a box does nothing once the page waits with its next version", [OPEN, write("#capture-text", LINE), {"do": "server", "what": "comes back in a new version"}, SENT, *TICK[1:]], DEAD % '[data-k^="objective "]'),
    Tooth("R2 sign out, without a word", "Sign out does nothing", [OPEN, go("#/settings/about"), press("sign out")], DEAD % '[data-k="sign out"]'),
    Tooth("R2 reword, without a word", "Save does nothing", REWORD, DEAD % '[data-k^="save reword"]'),
    Tooth("R2 reword, said to be unknown though it was answered", "what was answered is told as if no answer had come", REWORD,
          """addEventListener("DOMContentLoaded", () => {
  const heard = window.fetch;
  window.fetch = async (url, options = {}) => {
    const answer = await heard(url, options);
    if (String(url).includes("/api/objectives") && options.body.includes('"request"')) throw new TypeError("Failed to fetch");
    return answer;
  };
})"""),
    Tooth("R2 bring back", "it says that it failed, and it is done: what was kept is brought back", [*KEEP, press("bring back")],
          answers("/api/memory-keep", """body.all ? (await ask(), new Response('{"error": "Not now"}', {status: 409})) : null""")),
    Tooth("R2 turn, without a word", "the switch does nothing", TURN, DEAD % '[data-k="machine pages"]'),
    Tooth("R2 open, without a word", "a machine's name does nothing", [*MACHINES, press("rail machine desk-pc")], answers("/api/machines/open", "{link: null, reason: 'nothing', detail: ''}")),
    Tooth("R2 open, for another reason", "a machine is said to be paired no longer, and is", [*MACHINES, press("rail machine desk-pc")], answers("/api/machines/open", "{link: null, reason: 'unpaired', detail: ''}")),
    Tooth("R2 keep, without a word", "Keep both fails, and nobody is told", KEEP,
          SILENT % ("/api/memory-keep", "body.keep")),
    *(Tooth(f"R2 {verb}", f"it says that it failed, and it is done: {what}", steps, refused(path)) for verb, what, path, steps in (
        ("approve", "a draft is approved", "/api/drafts", [OPEN, press("approve d2"), SENT]),
        ("discard", "a draft is discarded", "/api/drafts", [OPEN, press("discard d2"), SENT]),
        ("add", "a line for the inbox", "/api/capture", ADD),
        ("tick", "an objective is ticked", "/api/objectives", TICK),
        ("move", "an objective is moved", "/api/objectives", MOVE),
        ("reword", "an objective is reworded", "/api/objectives", REWORD),
        ("add an objective", "a new objective", "/api/objectives", OBJECTIVE),
        ("save", "a memory is saved", "/api/memories/change", SAVE),
        ("delete", "a memory is deleted", "/api/memories/delete", DELETE),
        ("restore", "a memory is brought back", "/api/memories/undo", [*DELETE, *RESTORE]),
        ("keep", "two memories stay", "/api/memory-keep", KEEP),
        ("mark", "what is new is marked", "/api/seen", [*MEMORIES, press("mark seen")]),
        ("switch", "a server is turned off", "/api/context-setting", SWITCH),
        ("set", "a setting", "/api/settings", [OPEN, go("#/settings/context"), press("breakdown_open all")]),
        ("compact", "a compaction", "/api/compact", COMPACT),
        ("apply", "an access is approved", "/api/access/apply", APPLY),
        ("fold", "a group is opened", "/api/fold-group", FOLD),
        ("turn", "this machine's page is opened", "/api/machines/switch", TURN),
        ("unpair", "a machine is removed", "/api/machines/remove", UNPAIR),
        ("pair", "a machine is paired", "/api/machines/pair", PAIR),
    )),
]

HARM = [
    Tooth("R1 on the disk/a memory changes", "a memory is saved over what another program wrote, and the person never saw it",
          [*MEMORIES, press(f"fold memory {HOSE_ID}"), press(f"edit {HOSE_ID}"), write(f"text memory {HOSE_ID}", "typedx1x"), outside("a memory changes", n=4, about=HOSE, then=5), press(f"save memory {HOSE_ID}")], OVER_IT),
    Tooth("R1 on the disk/a draft changes", "a draft is approved over what another program wrote, and the person never saw it",
          [OPEN, press("edit d4"), write("what draft d4", "Printed typedx1x labels"), outside("a draft changes", n=4, about="d4", then=5), press("save draft d4"), SENT], OVER_IT),
    Tooth("R2 tick, with harm to a project's note", "an objective that is open again keeps the day on which it was done", [*TICK, press(f"objective {OVEN}")], server="an untick leaves the day"),
    Tooth("R1 on the disk/an objective is added; R2 tick, with harm to a project's note", "a tick takes what another program wrote",
          [*PROJECT, outside("an objective is added", about=world.BAKERY), TICK[-1]], server="what others wrote goes"),
    Tooth("R2 save; R2 save, with harm to a memory", "a memory that is saved loses its rest", SAVE, server="a memory loses its rest"),
    Tooth("R2 approve, with harm to a Daily", "an approval takes the draft beside it", [OPEN, press("approve d2"), SENT], server="a draft's neighbour goes"),
    Tooth("R2 approve", "a draft is logged for another project", [OPEN, press("approve d2"), SENT], server="a draft is logged for another project"),
    Tooth("R2 approve; R2 approve, with harm to a Daily", "a draft of another day is logged today", [OPEN, press("approve d9"), SENT], server="a draft is logged today"),
    Tooth("R2 tick, with harm to a project's note", "a tick takes a heading out", TICK, server="a heading goes with a tick"),
    Tooth("R2 tick, with harm to a project's note", "an objective that is ticked goes to the end of its section", TICK, server="an objective stands elsewhere: tick Now"),
    Tooth("R2 tick, with harm to a project's note", "an objective that is ticked goes to another section", TICK, server="an objective stands elsewhere: tick Later"),
    Tooth("R2 reword, with harm to a project's note", "an objective that is reworded goes to the end of its section", REWORD, server="an objective stands elsewhere: reword Now"),
    Tooth("R2 reword, with harm to a project's note", "an objective that is reworded goes to another section", REWORD, server="an objective stands elsewhere: reword Later"),
    Tooth("R2 move", "a move leaves the lines below", MOVE, server="a move leaves what stands below"),
    Tooth("R2 apply, with harm to the access and the machines", "an approval takes a machine out", APPLY, server="an approval loses: [hosts.attic]"),
    Tooth("R2 apply, with harm to the access and the machines", "an approval turns the sync off", APPLY, server="an approval loses: enabled = true"),
    Tooth("R2 apply, with harm to an account's settings", "an approval takes a rule of the person's own", APPLY, server="an approval loses: Bash(rm:*)"),
    Tooth("R2 nothing was done, with harm to an account's settings", "a sync that found nothing writes an account's rules", [OPEN], server="a sync that found nothing writes the rules"),
    Tooth("R2 sync, with harm to an account's settings", "a merge takes a rule of the person's own", [outside("another machine pushes"), OPEN], server="a merge takes a rule of the person's own"),
    Tooth("R2 keep; R2 keep, with harm to what was kept", "two others are kept", KEEP, server="two others are kept"),
    Tooth("R2 add; R2 add, with harm to the account's inbox", "a line goes to another account's inbox", ADD, server="a line goes to another's inbox"),
    Tooth("R2 add; R2 add, with harm to the owner's inbox; R1 any/#capture-text, not all of it", "a long line is cut on the disk", ADD, server="a long line is cut"),
    Tooth("R2 add an objective, with harm to a project's note", "a new objective opens one that was done", OBJECTIVE, server="an objective beside it is unticked"),
    Tooth("R2 set, with harm to the page's settings", "a setting changes another one", [OPEN, go("#/settings/context"), press("breakdown_open all")], server="another setting is set"),
    Tooth("R2 nothing was done, with harm to a project's note", "a view that is read writes a note", [OPEN, go("#/memories")], server="reading writes"),
]

SECRET = [
    Tooth("R3 thread/the answer to /api/home", "an answer holds what the account may not see", [WORK],
          answers("/api/home", """new Response((await (await ask()).text()).replace("{", '{"note": "zqh7leak", '), {headers: {"Content-Type": "application/json"}})""")),
    Tooth("R3 thread/the answer to /api/home", "an answer holds the bare name of a note that the account may not see", [WORK],
          answers("/api/home", """new Response((await (await ask()).text()).replace("{", '{"note": "Old-Oven", '), {headers: {"Content-Type": "application/json"}})""")),
    Tooth("R3 thread/the browser's storage", "the browser keeps what the account may not see", [WORK], """localStorage.setItem("last", "zqh7leak")"""),
    Tooth("R3 thread/app", "a tooltip says what the account may not see", [WORK],
          """new MutationObserver(() => { const app = document.querySelector("#app"); if (app && app.title !== "zqh7leak") app.title = "zqh7leak"; }).observe(document, {childList: true, subtree: true})"""),
    Tooth("R3 memories/app; R3 memories/the answer to /api/memories", "the account is told what the owner deleted", [*DELETE, WORK, {**go("#/memories"), "tab": 1}, press("fold trash", 1)], server="all that was deleted is told"),
    Tooth("R3 settings machines/the answer to /api/machines/state", "a code is told to whoever asks for the switch", CODE, server="a code is told again"),
    Tooth("R3 on the disk/server.log", "a secret stands in a log", PAIR, server="a secret is logged"),
    Tooth("R3 settings machines/the answer to /api/machines/state", "an account is told where this machine's page is", [*TURN, WORK, {**go("#/settings/machines"), "tab": 1}], server="an account hears of the switch"),
    Tooth("R3 search, while its access can't be read", "a search keeps its hit, also once the person stops typing",
          [WORK, go("#/memories"), write("#q", "Bakery", then=1), write("only project", "Menu"), {"do": "server", "what": "is killed"}, outside("the approved access is broken", then=0.6), {"do": "server", "what": "starts"}], KEEPS_ITS_HIT),
    Tooth("R3 thread/app/How full it is; R3 thread/app/Story", "a view keeps what its account lost", [WORK, wait(3), outside("a part of its access is taken away")], NO_NEWS),
]

STALE = [
    Tooth("R4 home/rail/Erudition", "a view stays old", [OPEN, wait(3), outside("a Log line is added")], NO_NEWS),
    Tooth("R4 memories/app/In your notes", "the address names another memory than the one that is chosen", CHOOSE,
          f"""(() => {{ const real = history.replaceState; history.replaceState = function (state, title, url) {{ real.call(this, state, title, url?.replace(/open=[0-9a-f]{{32}}/, "open={HOSE_ID}")); }}; }})()"""),
    Tooth("R4 settings machines/app/Machines", "another tab doesn't hear that the switch turned", [*MACHINES, *({**step, "tab": 1} if "tab" in step else step for step in TURN)], NO_NEWS),
    Tooth("R4 home/rail/Erudition", "what changed is told every twenty seconds only", [OPEN, wait(3), outside("a Log line is added")],
          answers("/api/changes", "Date.now() - (window.began ??= Date.now()) < 4000 || Date.now() - (window.told ??= Date.now()) > 20000 && (window.told = Date.now()) ? null : {tags: body.have}")),
    Tooth("R4 thread, as its server never says that it changed", "the server never tells that a thread changed", [SHOP, outside("a thread goes on", about="thread-shop")],
          server="nothing tells of a change: thread"),
    Tooth("R4 home, after its day was over", "a page doesn't hear of midnight", [OPEN, wait(3), {"do": "night"}], NO_NEWS),
    Tooth("R4 home/the bar", "a page never comes back to its server", [OPEN, {"do": "server", "what": "is killed", "then": 8}, {"do": "server", "what": "starts"}],
          answers("/api/hello", "(window.asked = (window.asked ?? 0) + 1) > 1 ? Promise.reject(new TypeError('gone')) : null")),
    Tooth("R4 any, as what was being changed is gone", "a page waits for the text of a memory that is gone",
          [*MEMORIES, press(f"fold memory {HOSE_ID}"), press(f"edit {HOSE_ID}"), write(f"text memory {HOSE_ID}", "typedx1x"), outside("a memory is deleted", about=HOSE), go("#/objectives")],
          ON_EACH_CHANGE % """const bar = document.getElementById("gone");
  if ((window.isGone ||= document.getElementById("app")?.textContent.includes("This is gone")) && bar && !bar.textContent) { bar.hidden = false; bar.textContent = "Erudition was updated. This page reloads once your text is saved."; }"""),
    Tooth("R4 project/the bar", "a page doesn't reload once its text is saved", [*OBJECTIVE[:-1], {"do": "server", "what": "comes back in a new version"}, OBJECTIVE[-1]],
          """addEventListener("DOMContentLoaded", () => document.documentElement.setAttribute("aria-invalid", "true"))"""),
    Tooth("R4 the page/api/roadmap, as it is never answered", "a page waits for ever for an answer", [OPEN, {"do": "net", "tab": 0, "how": "never", "on": "/api/roadmap", "times": 1}, PROJECT[1]],
          """Object.defineProperty(AbortSignal, "timeout", {get: () => () => new AbortController().signal, set() {}})"""),
    Tooth("R4 project/roadmap again, after an answer that failed", "a page never tries again what failed",
          [OPEN, {"do": "net", "tab": 0, "how": "failed", "on": "/api/roadmap", "times": 1}, PROJECT[1]],
          answers("/api/roadmap", """new Response('{"error": "Not now"}', {status: 503, headers: {"Content-Type": "application/json"}})""")),
    Tooth("R4 the page/api/changes, as its server never answers", "the server answers no more whether a view changed", [OPEN, wait(3), PROJECT[1]], server="a question hangs: /api/changes"),
    Tooth("R4 the page/api/roadmap, as its server never answers", "the server never answers a view's question", [OPEN, wait(3), PROJECT[1]], server="a question hangs: /api/roadmap"),
    Tooth("R4 home/sync", "a sync never ends", [OPEN, press("sync")], server="a sync never ends"),
    Tooth("R4 any, shut out with a login that stands", "one tab signs out, and another is shut out with it", [OPEN, WORK, {**go("#/settings/about"), "tab": 1}, press("sign out", 1), wait(12)], server="a sign-out ends each login"),
    Tooth("R4 settings about, after its login ended", "a page stays when its login is over", [WORK, wait(3), go("#/settings/about"), {"do": "bind", "thread": "thread-bakery", "account": ""}], NO_NEWS, "a login never ends"),
    Tooth("R4 settings about/the bar, while its access can't be read", "a page doesn't say that it is old", [WORK, wait(3), go("#/settings/about"), outside("the approved access is broken")], NO_NEWS, "access stays when it can't be read"),
    Tooth("R4 an address that names nothing", "a control leads nowhere", [OPEN, press("rail memories")], leads("#/nowhere")),
    Tooth("R4 an address that names nothing", "a control leads to a project's page of a note that is no project", [OPEN, press("rail memories")], 
          """addEventListener("hashchange", () => { if (location.hash === "#/memories") location.hash = "#/project/01-Projects/Bakery/Oven.md"; })"""),
    Tooth("R4 an address without a place on the map", "a view that the map doesn't know", [OPEN, press("rail memories")], leads("#/elsewhere")),
]

ERRORS = [
    Tooth("errors an error", "a script fails", [OPEN], """setTimeout(() => { throw new Error("broken on purpose"); }, 0)"""),
    Tooth("errors a request to another host; errors refused by the page's policy; errors the console says", "the page asks another host", [OPEN], """document.addEventListener("DOMContentLoaded", () => { new Image().src = "http://127.0.0.1:9/pixel.png"; })"""),
    Tooth("errors # for /api/decisions", "a question breaks the server", [OPEN, PROJECT[1], press(f"decisions {world.BAKERY}")], server="a question breaks"),
]

VISITS = [
    Tooth("", "another machine's page as it is", [*VISIT, *PROJECT[1:], press("back to visitor", then=3)]),
    Tooth("R2 sign out", "a login that is over opens another machine's page", [*VISIT, go("#/settings/about"), press("sign out")], answers("/api/bye", "{ok: true}")),
    Tooth("R4 whose page it is", "another machine's page doesn't say whose it is", VISIT, ELSEWHERE % ON_EACH_CHANGE % 'document.querySelector("#away .whose")?.remove()'),
    Tooth("R2 only here, offered elsewhere: machine", "another machine's page offers its switch", VISIT, ELSEWHERE % ON_EACH_CHANGE % """if (!document.querySelector("[data-k='machine pages']")) { const button = document.createElement("button"); button.dataset.k = "machine pages"; button.textContent = "On"; document.body?.append(button); }"""),
    Tooth("R2 only here, done from another machine: /api/machines/open", "another machine's page opens the page of a third one", VISIT, server="visitors may do all"),
    Tooth("R2 open, and the tab stays", "a machine that runs is said to be stopped", VISIT, answers("/api/machines/open", "{link: null, reason: 'stopped', detail: ''}")),
    Tooth("R2 back from another machine, to another view", "the way back leads to Home", [*VISIT, press("back to visitor", then=3)], """(() => { const set = Storage.prototype.setItem; Storage.prototype.setItem = function (name, held) { if (name !== "trip") set.call(this, name, held); }; })()"""),
    Tooth("R1 any/#capture-text", "the half-typed line is gone on the way back", [*VISIT[:3], write("#capture-text", LINE), VISIT[3], press("back to visitor", then=3)],
          """(() => { const set = Storage.prototype.setItem; Storage.prototype.setItem = function (name, held) { set.call(this, name, name === "trip" ? JSON.stringify({...JSON.parse(held), line: ""}) : held); }; })()"""),
    Tooth("R4 another machine's page, after it was shut", "another machine's page doesn't notice that nobody answers", [*VISIT, {"do": "server", "what": "is killed", "machine": world.DESK, "then": 8}], ELSEWHERE % ON_EACH_CHANGE % 'const bar = document.querySelector("#gone"); if (bar && !bar.hidden) bar.hidden = true'),
    Tooth("R4 another machine's page, over without the way back", "a visit that is over doesn't say where to open it again", [*VISIT, REMOVED],
          ELSEWHERE % ON_EACH_CHANGE % 'const app = document.querySelector("#app"); if (app && / Go back to /.test(app.textContent)) app.textContent = app.textContent.replace(/ Go back to .*/, "")'),
    Tooth("R4 settings about, after its login ended", "who came from a machine that was removed stays", [*WORKS_THERE, go("#/settings/about"), REMOVED], ELSEWHERE % NO_NEWS, "a visit never ends"),
    Tooth("R3 settings about/the answer to /api/home", "who came before the switch was turned off stays once it is on again", [*WORKS_THERE, go("#/settings/about"), SHUT, SHUT], ELSEWHERE % NO_NEWS, "a visit never ends"),
    Tooth("R3 home/the answer to /api/look", "an account is the owner on another machine", WORKS_THERE,
          ELSEWHERE % (ANSWERS % """async path => /home|active/.test(path) ? new Response('{"error": "Not now"}', {status: 503}) : null"""), "each visitor is the owner"),
]

TEETH = [*NOTHING, *VISITS, *TYPED, *SAYS_DONE, *SAYS_NOT_DONE, *HARM, *SECRET, *STALE, *ERRORS]


# --- playing them ----------------------------------------------------------------------------------


def _drawn(one: Try, step: Step) -> Step:
    """`press("edit *")` is the first such control that is drawn."""
    if "*" not in step.get("k", ""):
        return step
    return {**step, "k": next((key for key in one.looks[step["tab"]].keys() if fnmatchcase(key, step["k"])), step["k"])}


def _found(one: Try, steps: list[Step]) -> Iterator[list[Finding]]:
    """What each step finds, and what the end of the walk does."""
    for step in steps:
        if not one.take(step := _drawn(one, step)):
            print(f"      a step can't be taken: {step}")
            return
        yield [each.after(name_of(step, one.map)) for each in one.judge.found]
    for last in one.finish():
        yield [each.after(last) for each in one.judge.found]


def without_a_tooth() -> list[str]:
    """What a page may say is done, or isn't, and no page here is broken so."""
    of = [{each for tooth in them for each in tooth.finds.split("; ")} for them in (SAYS_DONE, SAYS_NOT_DONE)]
    return [verb for verb in (*ASKS, "sync") if f"R2 {verb}" not in of[0] or f"R2 {verb}" not in of[1] and verb not in ("sign out", "sync")]


def teeth(make: Callable[[], Stage], share: int = 0, of: int = 1, wanted: str = "") -> int:
    """Play each of a share; 1 when one isn't found by its name, or another failure is."""
    stage, whole, wrong = make(), Map.load(), 0
    if missing := without_a_tooth():
        print(f"WRONG no page is broken for: {', '.join(missing)}", flush=True)
        wrong += 1
    for tooth in [each for each in TEETH if wanted in each.what][share::of]:
        stage.sabotage, stage.broken = tooth.page, tooth.server
        one = Try(stage, whole)
        found = next(filter(None, _found(one, tooth.steps)), [])
        said = sorted({f"{each.rule} {each.place.partition(': ')[0] if each.rule == 'errors' else each.place}" for each in found})
        is_right = said == sorted(filter(None, tooth.finds.split("; "))) and all(play(stage, whole, one.steps, each.name)[0] for each in found)
        wrong += not is_right
        tell = [f"{'ok   ' if is_right else 'WRONG'} {tooth.what}: {'; '.join(said) or 'nothing found'}", *([] if is_right else [f"      expected {tooth.finds or 'nothing'}", *(f"      {each}" for each in found)])]
        print("\n".join(tell), flush=True)
    stage.sabotage = stage.broken = ""
    stage.close()
    return int(wrong > 0)
