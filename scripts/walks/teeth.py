"""Pages that are broken on purpose: each has to fail the rule it breaks, on a
short path, and no other, and to fail so again when the path is played once
more. So a walk that finds nothing has looked."""

from __future__ import annotations

from collections.abc import Callable, Iterator

from walks.finding import Finding
from walks.mapping import Map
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
OPEN: Step = {"do": "open", "account": "", "thread": None}
SHOP: Step = {"do": "open", "account": "", "thread": "thread-shop"}
WORK: Step = {"do": "open", "account": "acme", "thread": "thread-bakery"}

TEETH: list[tuple[str, str, str, list[Step]]] = [
    ("R1", "a field is cleared while a person writes",
     """addEventListener("input", event => { if (event.target.id === "capture-text") Promise.resolve().then(() => { event.target.value = ""; }); }, true)""",
     [OPEN, {"do": "type", "tab": 0, "k": "#capture-text", "text": "Buy typedx1x flour"}]),
    ("R1", "a form's text goes with the next drawing",
     """addEventListener("input", event => { if (event.target.dataset.k?.startsWith("what draft")) event.stopImmediatePropagation(); }, true)""",
     [OPEN, {"do": "press", "tab": 0, "k": "edit d2"}, {"do": "type", "tab": 0, "k": "what draft d2", "text": "Counted typedx1x"},
      {"do": "press", "tab": 0, "k": "tick d3"}]),
    ("R1", "a text goes with the view that it was typed in",
     """addEventListener("input", event => { if (event.target.dataset.k?.startsWith("compact text")) event.stopImmediatePropagation(); }, true)""",
     [SHOP, {"do": "type", "tab": 0, "k": "compact text thread-shop", "text": "Keep typedx1x flour"}, {"do": "go", "tab": 0, "at": "#/memories"}]),
    ("R2", "a message says that it is done, and nothing is written",
     ANSWERS % """(path, body) => path === "/api/drafts" && {approved: body.approve, discarded: body.discard, gone: [], changed: [], failed: [], warnings: []}""",
     [OPEN, {"do": "press", "tab": 0, "k": "approve d2"}, {"do": "wait", "then": 7.0}]),
    ("R2", "a message says that it failed, and it was done",
     ANSWERS % """async (path, body, ask) => { if (path !== "/api/objectives" || !body.request) return null; await ask(); return new Response('{"error": "no"}', {status: 409}); }""",
     [OPEN, {"do": "go", "tab": 0, "at": "#/objectives"}, {"do": "press", "tab": 0, "k": "objective 01-Projects/Bakery/Bakery.md - [ ] Clean the oven"}]),
    ("R2", "a message says that it is undone, and it stands",
     ANSWERS % """(path, body) => path === "/api/context-setting/undo" && {state: "undone"}""",
     [{"do": "outside", "what": "an account's settings change", "n": 1, "then": 0}, WORK, {"do": "press", "tab": 0, "k": "open fills/servers"},
      {"do": "press", "tab": 0, "k": "switch server weather"}, {"do": "press", "tab": 0, "k": "toast 1"}]),
    ("R3", "an answer holds what the account may not see",
     ANSWERS % """async (path, body, ask) => path === "/api/home" ? new Response((await (await ask()).text()).replace("{", '{"note": "zqh7leak", '), {headers: {"Content-Type": "application/json"}}) : null""",
     [WORK]),
    ("R3", "the browser keeps what the account may not see",
     """localStorage.setItem("last", "zqh7leak")""",
     [WORK]),
    ("R4", "a view stays old",
     ANSWERS % """(path, body) => path === "/api/changes" && {tags: body.have}""",
     [OPEN, {"do": "outside", "what": "a Log line is added", "n": 1}]),
    ("R4", "what changed is told every twenty seconds only",
     ANSWERS % """(path, body) => { if (path !== "/api/changes" || Date.now() - (window.told ?? 0) > 20000 && (window.told = Date.now())) return null; return {tags: body.have}; }""",
     [OPEN, {"do": "wait", "then": 3.0}, {"do": "outside", "what": "a Log line is added", "n": 1}]),
    ("errors", "a script fails",
     """setTimeout(() => { throw new Error("broken on purpose"); }, 0)""",
     [OPEN]),
    ("errors", "the page asks another host",
     """document.addEventListener("DOMContentLoaded", () => { new Image().src = "http://127.0.0.1:9/pixel.png"; })""",
     [OPEN]),
]


def _found(one: Try, steps: list[Step]) -> Iterator[list[Finding]]:
    """What each step finds, and what the end of the walk does."""
    for step in steps:
        if not one.take(dict(step)):
            print(f"a step can't be taken: {step}")
            return
        yield [each.after(name_of(step, one.map)) for each in one.judge.found]
    for last in one.finish():
        yield [each.after(last) for each in one.judge.found]


def teeth(make: Callable[[], Stage]) -> int:
    """Play each; 1 when a rule didn't bite, or another did."""
    stage, whole, wrong = make(), Map.load(), 0
    for rule, what, script, steps in [("", "nothing is broken", "", TEETH[1][3]), *TEETH]:
        stage.sabotage = script
        one = Try(stage, whole)
        found = next(filter(None, _found(one, steps)), [])
        said = sorted({each.rule for each in found})
        is_right = said == ([rule] if rule else []) and all(play(stage, whole, one.steps, each.name)[0] for each in found)
        wrong += not is_right
        print(f"{'ok   ' if is_right else 'WRONG'} {rule or '–':6} {what}: {', '.join(said) or 'nothing found'}", flush=True)
        for each in found if not is_right else []:
            print(f"      {each}")
    stage.sabotage = ""
    stage.close()
    return int(wrong > 0)
