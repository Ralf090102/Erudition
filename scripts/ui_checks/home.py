"""Home's checks (v17/06): the header band, Working now with the fullest
thread as the panel, Waiting on you, Today, the `waiting` route, and the
drafts' actions.

Run by scripts/ui_check.py, which gives every name used here.

The thread rows and some Waiting items are given to the page in the
browser (`stubbed`): the server's own rows are real only for the shop
thread of `page_world`. A pass says how the page draws a row of
`/api/active` as `specs/v17/evidence/page-data.md` gives it, not that the
server makes such a row."""

# ruff: noqa: F405
from __future__ import annotations

import copy
import sys

from erudition import threadgroups
from ui_check import *  # noqa: F403
from ui_checks.shell import settled, sowing

DAY = "Tuesday 10 March"
"""`ui_world.NOW`'s day, the band's title."""
NOW_Z = "2026-03-10T08:00:00.000Z"


def split(tokens: int) -> dict:
    """Five groups that add up to `tokens`."""
    parts = {"conversation": tokens * 50 // 100, "tools": tokens * 30 // 100, "servers": tokens * 8 // 100, "memory": tokens * 7 // 100}
    return {**parts, "system": tokens - sum(parts.values())}


RIDGE = {
    "points": [["2026-03-10T06:12:00.000Z", 20_000], ["2026-03-10T06:30:00.000Z", 180_000], ["2026-03-10T06:48:00.000Z", 420_000],
               ["2026-03-10T07:00:00.000Z", 612_000], ["2026-03-10T07:00:00.000Z", 58_000], ["2026-03-10T07:20:00.000Z", 300_000],
               ["2026-03-10T07:40:00.000Z", 610_000], ["2026-03-10T07:58:00.000Z", 783_000]],
    "marks": [{"at": "2026-03-10T07:00:00.000Z", "tokens": 612_000, "label": "Compacted", "kind": "compaction"},
              {"at": "2026-03-10T07:20:00.000Z", "tokens": 300_000, "label": "Read 14 files", "kind": "step"},
              {"at": "2026-03-10T07:40:00.000Z", "tokens": 610_000, "label": "Test run", "kind": "step"}],
}


def row(thread: str, title: str, share: float | None, state: str = "working", *, letter: str = "B", name: str = "Bakery",
        compacts_at: int = 900_000, reserve: int | None = 100_000, groups: bool = True, frees: int | None = 610_000,
        turns: int | None = 9, ridge: dict | None = None, since: str = "2026-03-10T07:40:00.000Z") -> dict:
    """A row of `/api/active` as page-data.md shapes it."""
    tokens = round(share * compacts_at) if share is not None else 120_000
    return {"thread": thread, "title": title, "project": {"letter": letter, "name": name, "path": f"01-Projects/{name}/{name}.md"},
            "machine": "my-laptop", "state": state, "since": since, "waiting_known": True, "tokens": tokens,
            "compactions": sum(mark["kind"] == "compaction" for mark in (ridge or {}).get("marks", [])), "compact": True,
            "compacts_at": compacts_at if share is not None else None, "share": share,
            "near": share is not None and share >= 0.8, "groups": split(tokens) if groups else None,
            "reserve": reserve if share is not None else None, "frees": {"tokens": frees, "mark": "≈"} if frees else None,
            "turns_left": {"turns": turns, "mark": "≈"} if turns else None, "ridge": ridge,
            "link": f"https://app.t3.codes/threads/env-page/{thread}"}


def threads(*states: str) -> list[dict]:
    """The frame's three threads, the first in the state given (working by default)."""
    first = states[0] if states else "working"
    return [row("thread-a", "Retry failed card payments", 0.87, first, ridge=copy.deepcopy(RIDGE)),
            row("thread-b", "Import the old tickets", 0.36, "working", letter="A", name="Atlas", frees=None, turns=None),
            row("thread-c", "Weekly digest", 0.22, "idle", letter="G", name="Garden", turns=None, since="2026-03-10T07:20:00.000Z")]


def question(thread: str, title: str, text: str | None, link: bool = True) -> dict:
    return {"kind": "question", "title": f"{title} is waiting on your answer", "question": text, "thread": thread,
            "link": f"https://app.t3.codes/threads/env-page/{thread}" if link else None, "project": "Bakery",
            "detail": None, "note": None, "command": None}


def stub(target: object, path: str, change: Callable[[dict], object]) -> None:
    """`answers`, but quiet when the page closes while an answer is on its
    way, as it may at the end of a check."""
    def handle(route: Route) -> None:
        try:
            got = route.fetch()
            document = got.json()
        except Exception as error:  # noqa: BLE001
            print(f"  stub: {path} not fetched: {str(error).splitlines()[0]}", flush=True)
            try:
                route.abort()
            except Exception:  # noqa: BLE001, S110
                pass
            return
        change(document)
        try:
            route.fulfill(response=got, json=document)
        except Exception:  # noqa: BLE001, S110
            pass

    target.route(re.compile(rf"{re.escape(path)}(\?.*)?$"), handle)  # type: ignore[attr-defined]


def stubbed(site: Callable[..., Site], rows: list[dict] | None, change: Callable[[Path], None] = normal, base: ModuleType = ui_world,
            home: Callable[[dict], object] | None = None, grouped: list[dict] | None = None, **context) -> Site:
    """A server on `change`'s vault whose `/api/active` answers `rows`, with
    `grouped` as it is by then, and whose `/api/home` answers go through
    `home` first."""
    s = site(change, base, **context)
    if rows is not None:
        given = copy.deepcopy(rows)
        stub(s.context, "/api/active", lambda said: said.update(threads=copy.deepcopy(given), grouped=copy.deepcopy(grouped or []), problems=[]))
    if home:
        stub(s.context, "/api/home", home)
    s.page.reload()
    s.page.wait_for_selector("#app[aria-busy=false]")
    return s


def asking(*items: dict) -> Callable[[dict], None]:
    """Waiting on you holds `items` before what the server found."""
    def change(home: dict) -> None:
        waiting = home["waiting"]
        waiting["items"][:0] = copy.deepcopy(list(items))
        waiting["totals"]["question"] = waiting["totals"].get("question", 0) + len(items)
        waiting["total"] += len(items)
        home["rail"]["counts"]["waiting"] = waiting["total"]
    return change


def section(page: Page, name: str) -> Locator:
    return page.locator("#app section", has=page.locator("h2", has_text=re.compile(rf"^{re.escape(name)}$")))


def band_count(page: Page, label: str) -> str:
    """A tile's value, found by the label it shows (v18/02: the full name
    is hidden for assistive tech beside it)."""
    shown = page.locator("dt [aria-hidden=true]", has_text=re.compile(rf"^{re.escape(label)}$", re.IGNORECASE))
    return page.locator("#bar .counts > div", has=shown).locator("dd").inner_text()


OVERLAPS = """() => {
  const boxes = [...document.querySelectorAll('#app *')].filter(el => !el.closest('svg') && el.offsetParent && el.checkVisibility()
    && [...el.childNodes].some(node => node.nodeType === 3 && node.textContent.trim()))
    .map(el => [el, ...el.getClientRects()]);
  const found = [];
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const [a, ...ra] = boxes[i], [b, ...rb] = boxes[j];
    if (a.contains(b) || b.contains(a)) continue;
    for (const x of ra) for (const y of rb)
      if (x.width && y.width && x.left < y.right - 2 && y.left < x.right - 2 && x.top < y.bottom - 2 && y.top < x.bottom - 2)
        found.push(a.textContent.slice(0, 30) + ' / ' + b.textContent.slice(0, 30));
  }
  return found.slice(0, 5);
}"""
"""Text drawn over other text in the view."""


def no_text_over_text(page: Page, what: str) -> None:
    found = page.evaluate(OVERLAPS)
    assert not found, f"{what}: {found}"


# --- the header band ----------------------------------------------------------------


def check_the_band_says_home_the_day_and_four_counts(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads(), home=asking(question("thread-x", "Plan the beds", None)))
    page = s.page
    title(page, DAY)
    assert page.locator("#bar .crumbs").inner_text().strip().upper() == "HOME"
    labels = [dt.text_content() for dt in page.locator("#bar .counts dt [aria-hidden=true]").all()]
    assert labels == ["Working", "Waiting", "Open", "Logged"], labels
    doc = s.document()
    open_ = sum(project["total"] - project["done"] for project in doc["rail"]["projects"])
    assert band_count(page, "Working") == "2" and band_count(page, "Waiting") == "10", page.locator("#bar").inner_text()
    assert band_count(page, "Open") == str(open_) and band_count(page, "Logged") == str(doc["rail"]["counts"]["log_today"])
    waiting = page.locator("#bar .counts dd").nth(1)
    assert "accent" in (waiting.get_attribute("class") or "")
    assert "accent" not in (page.locator("#bar .counts dd").first.get_attribute("class") or "")


# --- Working now ----------------------------------------------------------------


def check_the_fullest_thread_is_the_panel_and_the_rest_are_cards(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads())
    page = s.page
    working = section(page, "Working now")
    panel = working.locator(".feature")
    assert panel.count() == 1
    text = squeeze(panel.inner_text()).upper()
    for shown in ("Bakery", "my-laptop", "Retry failed card payments", "87%", "783k of 900k", "Compacts by itself at 900k, in about 9 turns.",
                  "Open thread", "Compact", "Frees 610k"):
        assert shown.upper() in text, f"{shown!r} is not in the panel: {text}"
    assert "accent" in (panel.locator(".numeral").first.get_attribute("class") or ""), "87 % is near its limit"
    assert panel.locator(".ridge svg").count() == 1 and panel.locator(".ridge circle.mark").count() == 3
    assert panel.locator(".ridge line.limit").count() == 1, "the dashed compaction line"
    assert [text.upper() for text in inner_texts(panel.locator(".legend-row li"))] == ["CONVERSATION", "TOOL RESULTS", "SERVERS", "MEMORY", "SYSTEM"]
    cards = working.locator(".thread-card:not(.feature)")
    assert cards.count() == 2
    assert squeeze(cards.nth(0).inner_text()).upper().startswith("A ATLAS · MY-LAPTOP IMPORT THE OLD TICKETS 36%")
    assert "IDLE SINCE 08:20" in cards.nth(1).inner_text().upper()


def check_every_thread_card_is_a_link_to_its_thread_page(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads())
    page = s.page
    working = section(page, "Working now")
    for at, card in enumerate(working.locator(".thread-card").all()):
        thread = ("thread-a", "thread-b", "thread-c")[at]
        hrefs = card.locator("a[href]").evaluate_all("links => links.map(link => link.getAttribute('href'))")
        assert f"#/thread/{thread}" in hrefs, (thread, hrefs)
    assert working.get_by_role("link", name="Open thread").get_attribute("href") == "#/thread/thread-a"
    card = working.locator(".thread-card:not(.feature)").first
    box = card.bounding_box()
    assert box
    page.mouse.click(box["x"] + box["width"] - 12, box["y"] + box["height"] - 12)
    page.wait_for_function("location.hash === '#/thread/thread-b'")
    s.trouble[:] = [text for text in s.trouble if "thread-b" not in text and "404" not in text]


def check_a_card_opens_the_real_thread(site: Callable[..., Site]) -> None:
    """With the server's own row: the shop thread's panel opens its page."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/")
    page.locator("#app .feature").get_by_role("link", name="Order form and prices").click()
    title(page, "Order form and prices")


def check_the_bars_five_widths_match_the_data(site: Callable[..., Site]) -> None:
    rows = threads()
    s = stubbed(site, rows)
    for card, given in zip(section(s.page, "Working now").locator(".thread-card").all(), rows, strict=True):
        bar = card.locator(".bar")
        width = bar.evaluate("el => el.getBoundingClientRect().width")
        whole = given["compacts_at"] + given["reserve"]
        parts = {**given["groups"], "free": whole - given["tokens"] - given["reserve"], "reserve": given["reserve"]}
        drawn = [name for name, n in parts.items() if n > 0]
        room = width - 2 * (len(drawn) - 1)
        for name in ("conversation", "tools", "servers", "memory", "system"):
            got = bar.locator(f"[data-part={name}]").evaluate("el => el.getBoundingClientRect().width")
            want = room * parts[name] / whole
            assert abs(got - want) <= 1, (given["thread"], name, got, want)


def check_compact_sits_beside_what_it_frees_and_is_plain(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads())
    panel = s.page.locator(".feature")
    button = panel.get_by_role("button", name="Compact", exact=True)
    frees = panel.locator(".frees")
    assert frees.inner_text().upper() == "FREES 610K"
    b, f = button.bounding_box(), frees.bounding_box()
    assert b and f
    assert f["y"] < b["y"] + b["height"] and b["y"] < f["y"] + f["height"], "on one line"
    assert min(abs(f["x"] - (b["x"] + b["width"])), abs(b["x"] - (f["x"] + f["width"]))) <= 24, (b, f)
    assert "main" not in (button.get_attribute("class") or "")
    fill = s.page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent-fill')")
    assert style(button, "backgroundColor") != s.page.evaluate(
        "fill => { const probe = document.body.appendChild(document.createElement('i')); probe.style.color = fill;"
        " const got = getComputedStyle(probe).color; probe.remove(); return got; }", fill)


def check_the_ridge_says_how_it_grew(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads())
    said = s.page.locator(".feature .ridge svg").get_attribute("aria-label") or ""
    assert "How the context grew: now 783k of 900k" in said and "compacted at 08:00 from 612k to 58k" in said, said


# --- the states of Working now --------------------------------------------------------


def check_only_idle_threads(site: Callable[..., Site]) -> None:
    rows = [{**one, "state": "idle"} for one in threads()]
    s = stubbed(site, rows)
    panel = s.page.locator(".feature")
    assert "IDLE SINCE 08:40" in panel.inner_text().upper()
    assert band_count(s.page, "Working") == "0"


def check_the_fullest_thread_waits_on_you(site: Callable[..., Site]) -> None:
    ask = question("thread-a", "Retry failed card payments", "Refund the whole order, or only the failed item?")
    s = stubbed(site, threads("waiting"), home=asking(ask))
    page = s.page
    panel = page.locator(".feature")
    assert "“Refund the whole order, or only the failed item?”" in panel.inner_text()
    opener = panel.get_by_role("link", name="Open in T3 Code")
    assert opener.get_attribute("href") == ask["link"]
    assert "filled" in (opener.get_attribute("class") or "")
    waiting = section(page, "Waiting on you")
    assert "Refund the whole order" not in waiting.inner_text(), "the question is shown once"
    assert band_count(page, "Waiting") == "10"
    assert page.locator("#app .filled, #app button.main").count() == 1


def check_the_waiting_question_opens_in_t3_code_and_nothing_answers(site: Callable[..., Site]) -> None:
    asked = question("thread-z", "Plan the beds", "Water at dawn or at dusk?")
    plain_one = question("thread-y", "Price list", None)
    no_link = question("thread-w", "Sort the seeds", None, link=False)
    s = stubbed(site, threads(), home=asking(asked, plain_one, no_link))
    page = s.page
    waiting = section(page, "Waiting on you")
    first = waiting.locator(".item").nth(0)
    assert "“Water at dawn or at dusk?”" in first.inner_text()
    assert "A THREAD STOPPED TO ASK" in first.inner_text().upper()
    opener = first.get_by_role("link", name="Open in T3 Code")
    assert opener.get_attribute("href") == asked["link"] and "filled" in (opener.get_attribute("class") or "")
    second = waiting.locator(".item").nth(1)
    assert "Price list is waiting on your answer" in second.inner_text()
    assert "filled" not in (second.get_by_role("link", name="Open in T3 Code").get_attribute("class") or ""), "one filled button a view"
    third = waiting.locator(".item").nth(2)
    assert third.get_by_role("link").filter(has_text="Open in T3 Code").count() == 0 and "Answer it in T3 Code" in third.inner_text()
    assert page.locator("#app").get_by_role("button", name=re.compile("Answer", re.I)).count() == 0
    assert page.locator("#app").get_by_role("link", name=re.compile("^Answer", re.I)).count() == 0
    assert page.locator("#app .filled, #app button.main").count() == 1


def check_a_compaction_asked_for_shows_its_own_state(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads())
    page = s.page
    page.route("**/api/compact", lambda route: route.fulfill(json={"asked": True}))
    panel = page.locator(".feature")
    panel.get_by_role("button", name="Compact", exact=True).click()
    panel.get_by_text("Compaction asked").wait_for()
    come_back(page)
    page.wait_for_timeout(300)
    assert panel.get_by_text("Compaction asked").count() == 1
    assert panel.get_by_role("button", name="Compact", exact=True).get_attribute("aria-disabled") == "true"


def check_what_isnt_known_is_said(site: Callable[..., Site]) -> None:
    rows = [row("thread-a", "Retry failed card payments", 0.87, groups=False, frees=None, ridge=copy.deepcopy(RIDGE)),
            row("thread-b", "No size yet", None, frees=None, turns=None)]
    s = stubbed(site, rows)
    panel, card = s.page.locator(".feature"), s.page.locator(".thread-card:not(.feature)")
    assert panel.locator(".bar [data-part=unknown]").count() == 1 and panel.locator(".bar [data-part=conversation]").count() == 0
    assert "isn't known" in (panel.locator(".bar").get_attribute("aria-label") or "")
    assert "Frees" not in panel.inner_text()
    assert card.locator(".numeral").count() == 0 and "size not known yet" in card.inner_text().lower()


def check_threads_that_couldnt_be_read_leave_the_rest(site: Callable[..., Site]) -> None:
    s = site(normal)
    s.context.route("**/api/active", lambda route: route.fulfill(status=500, json={"error": "the threads couldn't be read"}))
    s.page.reload()
    s.page.wait_for_selector("#app[aria-busy=false]")
    working = section(s.page, "Working now")
    assert "Threads couldn't be read: the threads couldn't be read." in squeeze(working.inner_text()), working.inner_text()
    assert section(s.page, "Waiting on you").locator(".item").count() == 9
    assert section(s.page, "Today").locator(".timeline li").count() > 0
    assert band_count(s.page, "Working") == "–"
    s.trouble[:] = [text for text in s.trouble if "500" not in text]


def check_no_thread_working(site: Callable[..., Site]) -> None:
    s = stubbed(site, [])
    says(s, "working", "Nothing is running. Threads show here while they work and for 2 hours after.")
    assert s.page.locator(".feature, .thread-card").count() == 0


def check_one_thread_is_the_panel_alone(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads()[:1])
    assert s.page.locator(".feature").count() == 1 and s.page.locator(".thread-card:not(.feature)").count() == 0


def check_while_it_loads_the_frame_stands(site: Callable[..., Site]) -> None:
    """Grey bars where the parts will be, and nothing moves sideways when they come."""
    s = stubbed(site, threads())
    held: list[Route] = []
    s.page.route(re.compile(r"/api/(home|active)(\?.*)?$"), held.append)
    s.page.reload()
    s.page.locator("#app .skeleton").first.wait_for()
    boxes = """() => ['#working', '#needs', '#today'].map(id => document.querySelector(id)?.getBoundingClientRect())
        .map(box => box && {x: box.x, y: box.y, width: box.width})"""
    before = s.page.evaluate(boxes)
    assert all(before), ("every part's frame is drawn while it loads", before)
    assert s.page.locator("#app[aria-busy=true]").count() == 1
    assert s.page.locator("#needs .item, #working .thread-card:not(.loading)").count() == 0, "a grey bar is never taken for an item"
    for route in held:
        route.fallback()
    s.page.wait_for_selector("#app[aria-busy=false]")
    s.page.locator(".feature:not(.loading)").wait_for()
    after = s.page.evaluate(boxes)
    for name, was, now in zip(("working", "needs", "today"), before, after, strict=True):
        assert abs(was["x"] - now["x"]) < 1 and abs(was["width"] - now["width"]) < 1, (name, was, now)
    assert abs(before[0]["y"] - after[0]["y"]) < 1


def check_home_draws_first_from_its_own_load(site: Callable[..., Site]) -> None:
    """The rail's poll records no visit, so it never stands in for Home's own
    `/api/home`: while that is held, Home shows its frame, even after a poll
    has answered; once Home has drawn, a poll brings it up to date."""
    s = stubbed(site, threads())
    page = s.page
    go(page, "#/memories")
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    held: list[Route] = []
    page.route(re.compile(r"/api/home$"), held.append)
    page.evaluate("location.hash = '#/'")
    page.locator("#app .skeleton").first.wait_for()
    with page.expect_response(re.compile(r"/api/home\?poll=1$")):
        page.evaluate("import('/rail.js').then(rail => { rail.refresh(); })")
    page.wait_for_timeout(300)
    assert page.locator("#today .timeline li p").count() == 0, "Home drew the poll's answer"
    assert page.locator("#app [aria-busy=true]").count() >= 1
    page.unroute(re.compile(r"/api/home$"))
    for route in held:
        route.fallback()
    section(page, "Today").locator(".timeline li", has_text="Fixed the form").wait_for()


def check_home_recovers_from_its_own_first_load_failing(site: Callable[..., Site]) -> None:
    """Home's own first `/api/home` fails: it says so, and once the rail's
    next poll is answered, Home loads again by itself, without Try again
    (06's critic)."""
    s = stubbed(site, threads())
    page = s.page
    go(page, "#/memories")
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    failing = [True]

    def first_fails(route: Route) -> None:
        if failing[0]:
            failing[0] = False
            route.fulfill(status=500, json={"error": "The vault can't be read."})
        else:
            route.fallback()

    page.route(re.compile(r"/api/home$"), first_fails)
    go(page, "#/")
    page.get_by_text("Home couldn't be loaded: The vault can't be read.").wait_for()
    poll(page)
    section(page, "Today").locator(".timeline li", has_text="Fixed the form").wait_for(timeout=8_000)
    assert "couldn't be loaded" not in page.locator("#app").inner_text()
    s.trouble[:] = [text for text in s.trouble if "status of 500" not in text]


def check_no_project_says_0_next(site: Callable[..., Site]) -> None:
    """R12: a project with nothing next says nothing about it, on Home and in
    its rail, where 0.17's Home wrote "0 next" (10's critic moved the check
    here from the objectives view)."""
    s = site(shop, page_world)
    page = s.page
    go(page, "#/")
    section(page, "Today").locator(".timeline li").first.wait_for()
    page.locator("#rail .projects a").first.wait_for()
    text = page.locator("#app").inner_text() + page.locator("#rail").inner_text()
    assert "Bakery" in text and "Garden" in text, text
    assert not re.search(r"\b0 next\b", text), text


def check_homes_sync_wait_ends_when_home_is_left(site: Callable[..., Site]) -> None:
    """Home asks again 2 s after a sync it saw running; left before then, the
    view it went to isn't loaded again by it (11's critic: `sync.js` `watch`)."""
    s = stubbed(site, threads(), change=shop, base=page_world, home=lambda home: home.update(sync={**home["sync"], "state": "syncing"}))
    page = s.page
    page.get_by_text("Syncing…").first.wait_for()
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url) if "/api/memories" in request.url else None)
    go(page, "#/memories")
    page.locator(".memory").first.wait_for()
    page.wait_for_timeout(2_500)
    assert len(asked) == 1, asked


def check_sync_now_sends_the_files_it_was_shown_with(site: Callable[..., Site]) -> None:
    """The access files wait for the person's word and change again: the
    button with the focus says the same and is another one."""
    versions = ["first"]
    held = {"state": "held", "at": None, "lines": [], "files": ["System/machines.toml"]}
    s = stubbed(site, threads(), change=shop, base=page_world, home=lambda home: home.update(sync={**held, "version": versions[-1]}))
    page = s.page
    button = page.locator("#sync").get_by_role("button", name="Sync now")
    button.focus()
    versions.append("second")
    log_line(s, "Greased the tins")
    page.locator("#today li", has_text="Greased the tins").wait_for(timeout=2 * WITHIN)
    assert not focused(page).startswith("sync"), focused(page)
    asked: list[dict] = []
    page.route("**/api/sync", lambda route: (asked.append(route.request.post_data_json), route.fulfill(json={})))
    button.click()
    soon(page, lambda: bool(asked))
    assert asked[0]["push_access"] == "second", asked


def check_sync_now_pressed_again_syncs_again(site: Callable[..., Site]) -> None:
    """The same as before, once that has its answer, is another wish: the
    server does what has an id of its own."""
    s = site(shop, page_world)
    page, ids = s.page, list[str | None]()
    page.route("**/api/sync", lambda route: (ids.append(route.request.headers.get("x-erudition-change")), route.fulfill(json={})))
    for times in (1, 2):
        page.locator("#sync").get_by_role("button", name="Sync now").click()
        soon(page, lambda times=times: len(ids) == times)
        page.wait_for_timeout(200)
    assert len(set(ids)) == 2 and None not in ids


def check_a_part_that_failed_says_why_and_the_rest_stands(site: Callable[..., Site]) -> None:
    def broken(home: dict) -> None:
        home["waiting"] = {"state": "error", "message": "Daily notes couldn't be read.", "fix": None}
        home["activity"] = {"state": "error", "message": "The Log couldn't be read.", "fix": None}

    s = stubbed(site, threads(), home=broken)
    says(s, "needs", "This part couldn't be read.", "Daily notes couldn't be read.")
    says(s, "today", "This part couldn't be read.", "The Log couldn't be read.")
    assert s.page.locator(".feature").count() == 1 and s.page.locator(".thread-card:not(.feature)").count() == 2


def check_nothing_waits(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads(), ui_world.quiet, home=lambda home: home.update(waiting={**home["waiting"], "items": [], "totals": {}, "total": 0}))
    says(s, "needs", "Nothing waits on you.")
    assert section(s.page, "Waiting on you").get_by_role("link", name=re.compile(r"^All")).count() == 0


def only(*items: dict) -> Callable[[dict], None]:
    """Waiting on you holds `items` and nothing else."""
    def change(home: dict) -> None:
        home["waiting"].update(items=copy.deepcopy(list(items)), totals={"question": len(items)}, total=len(items))
        home["rail"]["counts"]["waiting"] = len(items)
    return change


def check_the_fullest_threads_question_alone_isnt_nothing(site: Callable[..., Site]) -> None:
    ask = question("thread-a", "Retry failed card payments", "Refund the whole order, or only the failed item?")
    s = stubbed(site, threads("waiting"), home=only(ask))
    waiting = section(s.page, "Waiting on you").inner_text()
    assert "Nothing waits on you" not in waiting, waiting
    assert "Only the thread above waits on you." in waiting, waiting


def check_the_panel_opens_t3_code_from_its_row_when_the_question_is_missing(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads("waiting"))
    opener = s.page.locator(".feature").get_by_role("link", name="Open in T3 Code")
    assert opener.get_attribute("href") == "https://app.t3.codes/threads/env-page/thread-a"
    assert "filled" in (opener.get_attribute("class") or "")


def check_the_filled_button_goes_to_the_first_question_with_a_link(site: Callable[..., Site]) -> None:
    no_link = question("thread-w", "Sort the seeds", None, link=False)
    linked = question("thread-z", "Plan the beds", "Water at dawn or at dusk?")
    s = stubbed(site, threads(), home=asking(no_link, linked))
    waiting = section(s.page, "Waiting on you")
    opener = waiting.locator(".item").nth(1).get_by_role("link", name="Open in T3 Code")
    assert "filled" in (opener.get_attribute("class") or "")
    assert s.page.locator("#app .filled, #app button.main").count() == 1


BAD_LINKS = ("javascript:alert(1)", "https://evil@app.t3.codes/threads/env/x", "https://app.t3.codes.evil.example/threads/env/x", "http://app.t3.codes/threads/env/x",
             "https://evil.example/threads/env/x", "t3code://evil/x", "data:text/html,hi")


def check_only_t3_codes_own_links_become_buttons(site: Callable[..., Site]) -> None:
    """A `link` that isn't T3 Code's own (https on app.t3.codes, or the app's
    t3code://threads/) never becomes an href: the item reads "Answer it in
    T3 Code" instead, on Home, on Waiting on you and on the thread page.
    The app's own scheme still opens (07's and 09's critics)."""
    asks = [{**question(f"thread-{i}", f"Thread {i}", None), "link": bad} for i, bad in enumerate(BAD_LINKS)]
    rows = threads("waiting")
    rows[0]["link"] = BAD_LINKS[0]
    good = {**question("thread-g", "Plan the beds", None), "link": "t3code://threads/env-page/thread-g"}
    s = stubbed(site, rows, change=shop, base=page_world, home=asking(good, *asks))
    page = s.page

    def hrefs() -> list[str]:
        return page.evaluate("[...document.querySelectorAll('#app a[href]')].map(a => a.getAttribute('href'))")

    for at in ("#/", "#/waiting"):
        go(page, at)
        page.locator("#app section").first.wait_for()
        assert not [href for href in hrefs() if href in BAD_LINKS], (at, [href for href in hrefs() if href in BAD_LINKS])
        assert good["link"] in hrefs(), at
        if at == "#/":
            feature = page.locator(".feature")
            assert "Answer it in T3 Code" in feature.inner_text() and feature.locator(".filled").count() == 0
    for bad in BAD_LINKS:
        stub(s.context, "/api/thread", lambda said, bad=bad: said.update(link=bad, waiting={"question": None}))
        go(page, "#/")
        go(page, f"#/thread/{SHOP}")
        page.get_by_text("Answer it in T3 Code.").wait_for()
        assert bad not in hrefs(), bad
        page.unroute(re.compile(r"/api/thread(\?.*)?$"))


def check_an_items_number_is_read_apart_from_its_kind(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads(), home=asking(question("thread-z", "Plan the beds", "Water at dawn or at dusk?")))
    """The list is an `ol`, which numbers its items for a screen reader; the
    drawn number is hidden from it, so "01" doesn't run into "A thread"."""
    waiting = section(s.page, "Waiting on you")
    assert waiting.locator("ol.items > li .item .kind").count() >= 1
    said = waiting.locator(".item .kind").first.evaluate(
        "el => [...el.childNodes].filter(n => !(n.nodeType === 1 && n.getAttribute('aria-hidden') === 'true')).map(n => n.textContent).join('')")
    assert said == "A thread stopped to ask", said


def check_no_log_lines_today_shows_yesterdays_last_three(site: Callable[..., Site]) -> None:
    def yesterday(vault: Path) -> None:
        (vault / "Daily/2026-03-10.md").unlink()
        ui_world.daily(vault, "2026-03-09", "".join(f"- [[Garden]] Yesterday's line {i} (manual)\n" for i in range(1, 6)))

    s = stubbed(site, threads(), yesterday)
    today = section(s.page, "Today")
    assert today.locator("h3").inner_text() == "Yesterday"
    shown = [squeeze(text) for text in inner_texts(today.locator(".timeline li"))]
    assert shown == ["Yesterday's line 5 Garden", "Yesterday's line 4 Garden", "Yesterday's line 3 Garden"], (shown, today.inner_text())


# --- Waiting on you --------------------------------------------------------------------


def check_the_page_says_what_the_document_says(site: Callable[..., Site]) -> None:
    for change in STATES.values():
        s = stubbed(site, [], change)
        home = s.document()
        if home["waiting"].get("state", "ok") == "ok":
            items = home["waiting"]["items"]
            assert s.page.locator("#needs .item").count() == len(items)
            assert s.page.title() == (f"({home['waiting']['total']}) Erudition" if home["waiting"]["total"] else "Erudition")
            for item in items:
                says(s, "needs", plain(s, item["title"]), item["command"] or "", item.get("project") or "")
        if home["activity"]["state"] != "ok":
            says(s, "today", home["activity"]["message"], "couldn't be read" if home["activity"]["state"] == "error" else "Off")
        else:
            today = [line for day in home["activity"]["days"] if day["date"] == "2026-03-10" for group in day["projects"] for line in group["lines"]]
            assert s.page.locator("#today .timeline li").count() == min(len(today), home["settings"]["today_lines"]) or not today
            for line in today[:home["settings"]["today_lines"]]:
                says(s, "today", plain(s, line["what"]))
        for gone in ("#projects", "#threads", "#health", "#access", "#appearance", "#memories"):
            assert s.page.locator(gone).count() == 0, gone
        s.close()


def check_waiting_shows_at_most_five_a_kind_and_all_opens_with_a_way_back(site: Callable[..., Site]) -> None:
    checks = [{"kind": "check", "title": f"Check {i} failed on this machine", "detail": None, "note": None, "command": None, "fix": None,
               "host": "my-laptop", "account": "personal", "checked_at": "2026-03-10T05:00:00Z"} for i in range(7)]

    def many(home: dict) -> None:
        for panel in (home["waiting"], home["needs_you"]):
            panel["items"] = [item for item in panel["items"] if item["kind"] != "check"]
            at = next((i for i, item in enumerate(panel["items"]) if item["kind"] not in ("question", "error")), 0)
            panel["items"][at:at] = copy.deepcopy(checks)
        home["waiting"]["totals"]["check"] = 7
        home["waiting"]["total"] = len(home["needs_you"]["items"])
        home["rail"]["counts"]["waiting"] = home["waiting"]["total"]

    s = stubbed(site, [], home=many)
    page = s.page
    waiting = section(page, "Waiting on you")
    shown = waiting.locator(".item", has_text=re.compile(r"Check \d failed"))
    assert shown.count() == 5
    total = s.document()["waiting"]["total"]
    every = waiting.get_by_role("link", name=f"All {total}")
    every.click()
    page.wait_for_function("location.hash === '#/waiting'")
    page.wait_for_selector("#app[aria-busy=false]")
    title(page, "Waiting on you")
    assert page.locator("#app .item", has_text=re.compile(r"Check \d failed")).count() == 7
    groups = inner_texts(page.locator("#app section h2"))
    assert groups and len(groups) == len(set(groups)), groups
    page.locator("#bar").get_by_role("link", name="Home").click()
    title(page, DAY)


def check_the_waiting_route_filtered_to_a_project_lists_only_its_items(site: Callable[..., Site]) -> None:
    s = site(much)
    go(s.page, "#/waiting?project=Garden")
    items = s.page.locator("#app .item")
    drafts = [item for item in s.document()["needs_you"]["items"] if item.get("project") == "Garden"]
    assert items.count() == len(drafts) and len(drafts) > 5, (items.count(), len(drafts))
    assert all("Garden" in text for text in inner_texts(items))
    assert "Bakery" not in s.page.locator("#app").inner_text()
    assert s.page.get_by_role("link", name=re.compile("every project", re.I)).get_attribute("href") == "#/waiting"


def forty_eight(vault: Path) -> None:
    """47 drafts today and the Bakery's of 5 March."""
    drafts = "".join(f"- [[Garden]] Draft {i} with a few words → ok (auto:session) ^q{i}\n" for i in range(47))
    ui_world.daily(vault, "2026-03-10", ui_world.LOG["2026-03-10"], drafts)


def check_with_48_drafts_home_stays_short(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads(), forty_eight)
    assert s.document()["waiting"]["totals"]["draft"] == 48
    assert s.page.locator("#needs .item", has_text=re.compile(r"Draft \d")).count() == 4 and s.page.locator("#needs .item", has_text="holiday menu").count() == 1
    height = s.page.evaluate("document.documentElement.scrollHeight")
    assert height < 2400, height


def check_today_is_cut_to_the_setting(site: Callable[..., Site]) -> None:
    def many_lines(vault: Path) -> None:
        much(vault)
        threadpage.save_settings(vault, "personal", {"today_lines": 5})

    s = stubbed(site, [], many_lines)
    today = section(s.page, "Today")
    assert today.locator(".timeline li").count() == 5
    assert squeeze(today.locator(".timeline li").first.inner_text()).startswith("Line 29 of the day"), today.inner_text()
    assert today.get_by_role("link", name="Whole log").get_attribute("href") == "#/log"


def check_today_draws_the_newest_dot_in_the_accent(site: Callable[..., Site]) -> None:
    timed = ui_world.LOG["2026-03-10"] + "- [[Garden]] 07:15 Watered the beds (manual)\n- [[Bakery]] 08:05 Lit the oven (manual)\n"
    s = stubbed(site, [], lambda vault: ui_world.daily(vault, "2026-03-10", timed))
    rows = section(s.page, "Today").locator(".timeline li")
    first, second = squeeze(rows.nth(0).inner_text()), squeeze(rows.nth(1).inner_text())
    assert first.startswith("08:05 Lit the oven") and second.startswith("07:15 Watered"), (first, second)
    dot = "(el, which) => getComputedStyle(el, '::before').backgroundColor"
    accent = s.page.evaluate("getComputedStyle(document.querySelector('.section-label'), '::before').backgroundColor")
    assert rows.nth(0).evaluate(dot, None) == accent and rows.nth(1).evaluate(dot, None) != accent


# --- the layout -------------------------------------------------------------------------


def check_home_holds_its_layout_at_900_px(site: Callable[..., Site]) -> None:
    """At 900 px the rail takes 228: Home stacks, and Working now has the whole column."""
    s = stubbed(site, threads())
    page = s.page
    for width in (900, 1100):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(50)
        fits(page, f"home at {width}")
        no_text_over_text(page, f"home at {width}")
        working = section(page, "Working now").bounding_box()
        app = page.locator("#app").bounding_box()
        assert working and app and working["width"] >= 0.6 * app["width"], (width, working, app)
    page.set_viewport_size({"width": 1280, "height": 900})
    page.wait_for_timeout(50)
    working, waiting, today = (section(page, name).bounding_box() for name in ("Working now", "Waiting on you", "Today"))
    assert working and waiting and today
    assert today["x"] >= working["x"] + working["width"] and waiting["y"] > working["y"], "two columns at 1280"
    assert abs(waiting["width"] - working["width"]) < 2, "Waiting runs across the column"
    beside_from = 820
    """Home's own width at which Today moves beside the others (06's critic pins it)."""
    room = page.evaluate("innerWidth - document.querySelector('.home').getBoundingClientRect().width")
    for home_width, beside in ((beside_from - 1, False), (beside_from, True)):
        page.set_viewport_size({"width": round(home_width + room), "height": 900})
        page.wait_for_timeout(50)
        assert round(page.locator(".home").bounding_box()["width"]) == home_width  # type: ignore[index]
        working, today = (section(page, name).bounding_box() for name in ("Working now", "Today"))
        assert working and today
        assert (today["x"] >= working["x"] + working["width"]) == beside, (home_width, "beside" if beside else "under", working, today)


def check_narrow_home_reads_working_waiting_today(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads())
    page = s.page
    page.set_viewport_size({"width": 400, "height": 900})
    page.wait_for_timeout(50)
    working, waiting, today = (section(page, name).bounding_box() for name in ("Working now", "Waiting on you", "Today"))
    assert working and waiting and today and working["y"] < waiting["y"] < today["y"]
    number, plot = page.locator(".feature .lead .numeral").bounding_box(), page.locator(".feature .ridge").bounding_box()
    assert number and plot and plot["y"] >= number["y"] + number["height"], "the ridge under the number"
    cards = [card.bounding_box() for card in page.locator(".thread-card:not(.feature)").all()]
    assert all(cards) and cards[1]["y"] >= cards[0]["y"] + cards[0]["height"], "one card a row"  # type: ignore[index]


def check_keyboard_reaches_every_card_and_action_in_reading_order(site: Callable[..., Site]) -> None:
    s = stubbed(site, threads(), home=asking(question("thread-z", "Plan the beds", None)))
    page = s.page
    stops = page.evaluate("""[...document.querySelectorAll('#app a[href], #app button:not([disabled]), #app input, #app [tabindex="0"]')]
        .filter(el => el.offsetParent && !el.closest('[hidden]')).map(el => el.dataset.k ?? el.getAttribute('href') ?? el.textContent)""")
    page.locator("#bar [data-k=title]").focus()
    reached = []
    for _ in range(len(stops) + 5):
        page.keyboard.press("Tab")
        at = page.evaluate("""(() => { const el = document.activeElement; return document.getElementById('app').contains(el)
            ? el.dataset.k ?? el.getAttribute('href') ?? el.textContent : null; })()""")
        if at is None and reached:
            break
        if at is not None:
            reached.append(at)
    assert reached == stops, (reached, stops)
    for card in ("thread-a", "thread-b", "thread-c"):
        assert any(f"thread-{card[-1]}" in str(stop) for stop in reached), card


def check_every_state_looks_right(site: Callable[..., Site], shots: Path) -> None:
    """Night and day, at 400, 560 and 1280 px: it fits, no text lies over
    text, and axe finds nothing serious."""
    worlds: list[tuple[str, list[dict] | None, Callable[[Path], None], ModuleType, Callable[[dict], object] | None]] = [
        ("frame", threads(), normal, ui_world, None),
        ("asking", threads("waiting"), normal, ui_world,
         asking(question("thread-a", "Retry failed card payments", "Refund the whole order, or only the failed item?"))),
        ("quiet", [], ui_world.quiet, ui_world, None),
        ("failed", threads(), ui_world.break_lock, ui_world, None),
        ("off", threads()[:1], ui_world.drop_interface, ui_world, None),
        ("much", threads(), much, ui_world, None),
        ("shop", None, shop, page_world, None),
    ]
    for name, rows, change, base, home in worlds:
        for scheme in ("light", "dark"):
            s = stubbed(site, rows, change, base, home, color_scheme=scheme)
            for width in WIDTHS:
                s.page.set_viewport_size({"width": width, "height": 900})
                s.page.wait_for_timeout(50)
                fits(s.page, name)
                no_text_over_text(s.page, f"{name} {scheme} {width}")
                s.page.screenshot(path=shots / f"home-{name}-{'day' if scheme == 'light' else 'night'}-{width}.png", full_page=True)
            no_findings(s.page)
            s.close()


def check_the_waiting_route_looks_right(site: Callable[..., Site], shots: Path) -> None:
    for scheme in ("light", "dark"):
        s = stubbed(site, threads(), much, color_scheme=scheme, home=asking(question("thread-z", "Plan the beds", "Water at dawn?")))
        go(s.page, "#/waiting")
        for width in WIDTHS:
            s.page.set_viewport_size({"width": width, "height": 900})
            s.page.wait_for_timeout(50)
            fits(s.page, "waiting")
            s.page.screenshot(path=shots / f"waiting-{'day' if scheme == 'light' else 'night'}-{width}.png", full_page=True)
        no_findings(s.page)
        s.close()


# --- what Home still shows from 0.17 ----------------------------------------------------


def odd_last(vault: Path) -> None:
    """`much`, with every line of the day in Today, and the project whose
    path needs encoding blocked, so Waiting on you links it."""
    much(vault)
    ui_world.write(vault, "01-Projects/Bits & bolts #2/Bits & bolts #2.md", ui_world.project("active", "Waiting for the bolts", "- [ ] Sort **bolts**\n"))
    threadpage.save_settings(vault, "personal", {"today_lines": 50})


def check_note_text_is_text(site: Callable[..., Site]) -> None:
    s = stubbed(site, [], odd_last)
    assert s.page.locator("img").count() == 0
    says(s, "today", f"{EVIL} and the bakery with code and bold")


def check_long_text_is_cut_and_opens(site: Callable[..., Site]) -> None:
    s = stubbed(site, [], much)
    needs = s.page.locator("#needs")
    more = needs.get_by_role("button", name="More", exact=True)
    cut = more.count()
    assert cut >= 1 and needs.locator(".item", has_text="Compared three ways").get_by_role("button", name="More").count() == 1
    more.first.click()
    assert (more.count(), needs.get_by_role("button", name="Less", exact=True).count()) == (cut - 1, 1)


def check_only_commands_for_this_machine_are_copied(site: Callable[..., Site]) -> None:
    s = site(normal)
    for words, buttons in (("Skills failed on this machine", 1), ("Settings failed on desk-pc", 0),
                           ("attic has never reported", 0), ("old-pc has stopped reporting", 0)):
        item = s.page.locator("#needs .item", has_text=words)
        assert item.locator("code").count() == 1 and item.get_by_role("button", name="Copy command").count() == buttons, words


def check_links_name_existing_notes(site: Callable[..., Site]) -> None:
    s = stubbed(site, [], odd_last)
    paths = s.page.eval_on_selector_all("#app a[href^='#/note/'], #app a[href^='#/project/']",
                                        "links => links.map(link => decodeURIComponent(link.hash.split('/').slice(2).join('/')))")
    assert paths and all((s.vault / path).is_file() for path in paths), paths
    assert any("Bits & bolts #2" in path for path in paths), paths


def check_a_command_is_copied(site: Callable[..., Site]) -> None:
    s = site(normal, permissions=["clipboard-read", "clipboard-write"])
    s.page.get_by_role("button", name="Copy command").first.click()
    s.page.get_by_role("button", name="Copied").wait_for()
    assert s.page.evaluate("navigator.clipboard.readText()") == "erudition bootstrap"


def check_coming_back_shows_new_lines_in_place(site: Callable[..., Site]) -> None:
    """The check sends the event a browser fires for a tab that is shown
    again: headless Chromium never hides a tab."""
    s = stubbed(site, threads(), much)
    s.page.evaluate("scrollTo(0, 300)")
    note = s.vault / "Daily/2026-03-10.md"
    note.write_text(note.read_text(encoding="utf-8").replace("\n## Log (pending)", "- [[Bakery]] Back again (manual) ^back\n\n## Log (pending)", 1),
                    encoding="utf-8")
    come_back(s.page)
    section(s.page, "Today").locator(".timeline li", has_text="Back again").wait_for()
    assert s.page.evaluate("scrollY") == 300


def check_a_refresh_keeps_focus(site: Callable[..., Site]) -> None:
    s = site(normal)
    s.page.get_by_role("button", name="Refresh").focus()
    with s.page.expect_response("**/api/refresh"):
        s.page.keyboard.press("Enter")
    s.page.wait_for_timeout(300)
    assert s.page.evaluate("document.activeElement.dataset.k") == "refresh"


def check_two_accounts_side_by_side(site: Callable[..., Site], shots: Path) -> None:
    for scheme in ("light", "dark"):
        s = site(ui_world.with_acme, color_scheme=scheme)
        theirs = s.open(s.new_link("acme"))
        text = squeeze(theirs.locator("#app").inner_text())
        for shown in ("Bakery is blocked", "Planned the holiday menu", "Skills failed on desk-pc"):
            assert shown in text, f"{shown!r} is not in {text}"
        for hidden in ("Garden", "personal:", "not linked", "attic", "old-pc", "shared/recipes"):
            assert hidden not in text, hidden
        assert theirs.get_by_role("button", name="Copy command").count() == 0
        s.page.reload()
        s.page.wait_for_selector("#needs .item")
        assert "Garden" in s.page.locator("#app").inner_text(), s.page.locator("#app").inner_text()
        no_findings(theirs)
        for width in WIDTHS:
            theirs.set_viewport_size({"width": width, "height": 900})
            fits(theirs, "acme's home")
            theirs.screenshot(path=shots / f"home-acme-{'day' if scheme == 'light' else 'night'}-{width}.png", full_page=True)


def check_today_s_lines_have_the_rows_width_beside_their_dot(site: Callable[..., Site]) -> None:
    """Today with and without times, at every width: each line's text
    starts right of the dot and takes the rest of the row."""
    timed = ui_world.LOG["2026-03-10"] + "- [[Garden]] 08:15 Watered the beds (manual)\n"
    for change in (normal, lambda vault: ui_world.daily(vault, "2026-03-10", timed, ui_world.DRAFTS["2026-03-10"])):
        s = stubbed(site, [], change)
        for width in WIDTHS:
            s.page.set_viewport_size({"width": width, "height": 900})
            lines = s.page.evaluate("""() => [...document.querySelectorAll('#today .timeline > li')].map(li => {
                const row = li.getBoundingClientRect(), text = li.querySelector(':scope > div').getBoundingClientRect();
                return [li.innerText, parseFloat(getComputedStyle(li, '::before').left) + row.left + 9, text.left, text.right, row.right]; })""")
            assert lines
            for said, dot, left, right, end in lines:
                assert left >= dot and right >= end - 1, (width, said, dot, left, right, end)
        s.close()


def check_the_sync_line(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/")
    page.locator("#sync").get_by_text("Synced 09:").wait_for(timeout=10_000)
    ui_world.write(s.vault, ACCESS_LIST, (s.vault / ACCESS_LIST).read_text(encoding="utf-8") + "\n# one more line\n")
    page.get_by_role("button", name="Sync now").click()
    page.get_by_text(f"Not synced: the list of machines and accounts ({ACCESS_LIST}) changed here and waits for your word.").wait_for(timeout=15_000)
    with page.expect_request("**/api/sync") as asked:
        page.get_by_role("button", name="Sync now").click()
    assert json.loads(asked.value.post_data or "")["push_access"]
    page.locator("#sync").get_by_text("Synced 09:").wait_for(timeout=15_000)
    assert "# one more line" in page_world.git(s.vault, "show", f"origin/main:{ACCESS_LIST}")
    theirs = s.beside("thread-bakery", "acme")
    answers(theirs, "/api/thread", lambda said: said.update(sync={"state": "failed", "at": None}))
    poll(theirs)
    theirs.get_by_text("Not synced.", exact=True).wait_for(timeout=8_000)


def check_home_loads_all_of_itself_again(site: Callable[..., Site]) -> None:
    """The thread's transcript grows, as a thread's does: Refresh, and a
    tab shown again, show the new size."""
    s, page = working(site)
    go(page, "#/")
    page.locator(".feature").get_by_text("53%").wait_for()
    log = agent(s, 150_000)
    page.get_by_role("button", name="Refresh").click()
    page.locator(".feature").get_by_text("90%").wait_for(timeout=3_000)
    agent(s, 100_000, log=log)
    come_back(page)
    page.locator(".feature").get_by_text("60%").wait_for(timeout=3_000)


# --- the drafts -----------------------------------------------------------------------


def check_approve_edit_and_discard(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Planned the holiday menu").get_by_role("button", name="Edit").click()
    assert s.page.evaluate("document.activeElement.value") == "Planned the holiday menu"
    s.page.keyboard.press("ControlOrMeta+a")
    s.page.keyboard.type("Planned the spring menu")
    s.page.get_by_label("Outcome").fill("Two questions")
    s.page.get_by_role("button", name="Save and approve").click()
    draft(s, "Labelled the photos").get_by_role("button", name="Discard").click()
    assert band_count(s.page, "Waiting") == "7" and s.page.title() == "(7) Erudition"
    assert inner_texts(s.page.locator(".toast")) == ["Approved.\nUndo", "Discarded.\nUndo"]
    assert D1 in waiting_in(s, MARCH_5), "sent before the undo time was over"
    until(lambda: not waiting_in(s, MARCH_5) and not waiting_in(s, MARCH_10) and len(verdicts.read(s.vault)[0]) == 2)
    assert "- [[Bakery]] Planned the spring menu → Two questions (auto:session, acme) ^d1" in log_of(s, MARCH_5)
    assert "^d2" not in log_of(s, MARCH_10)
    assert {r.id: r.verdict for r in verdicts.read(s.vault)[0]} == {"d1": "edited", "d2": "discarded"}, "the two are sent apart, in either order"


def check_an_untouched_edit_is_an_approval(site: Callable[..., Site]) -> None:
    """The fields show links without their brackets; saving them untouched
    must keep the links."""
    line = "- [[Garden]] Labelled the [[Bakery|shop]] photos → 41 photos (auto:session) ^d2"
    s = site(lambda vault: ui_world.daily(vault, "2026-03-10", "", f"{line}\n"))
    draft(s, "Labelled").get_by_role("button", name="Edit").click()
    assert s.page.get_by_label("What happened").input_value() == "Labelled the shop photos"
    s.page.keyboard.press("Enter")
    answered(s)
    assert line in log_of(s, MARCH_10) and verdicts.read(s.vault)[0][0].verdict == "approved"


def check_an_empty_text_is_not_saved(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Edit").click()
    s.page.keyboard.press("ControlOrMeta+a")
    s.page.keyboard.press("Backspace")
    s.page.keyboard.press("Enter")
    s.page.get_by_text("Say what happened.").wait_for()
    s.page.keyboard.press("Escape")
    s.page.get_by_role("button", name="Drop it").click()
    assert draft(s, "Labelled the photos").count() == 1 and s.page.locator(".toast").count() == 0


# macOS moves to the start of a field with Cmd+Left; its Home key scrolls the page.
LINE_START = "Meta+ArrowLeft" if sys.platform == "darwin" else "Home"


def check_typing_survives_a_refresh(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Edit").click()
    s.page.keyboard.press(LINE_START)
    s.page.keyboard.type("We ")
    with s.page.expect_response("**/api/home"):
        come_back(s.page)
    s.page.wait_for_timeout(300)
    s.page.keyboard.type("all ")
    assert s.page.get_by_label("What happened").input_value() == "We all Labelled the photos"


def check_two_ticked_at_once(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    for box in s.page.locator("#needs").get_by_role("checkbox").all():
        box.check()
    assert squeeze(s.page.locator(".bulk").inner_text()) == "2 selected: Approve Discard"
    s.page.locator(".bulk").get_by_role("button", name="Approve").click()
    assert s.page.locator(".toast").inner_text() == "Approved 2 drafts.\nUndo" and s.page.locator(".bulk").count() == 0
    answered(s)
    assert D1 in log_of(s, MARCH_5) and D2 in log_of(s, MARCH_10)


def check_discard_means_the_drafts_that_are_ticked(site: Callable[..., Site]) -> None:
    s = one_of_two_ticked_is_handled_elsewhere(site, "Discard")
    assert not focused(s.page).startswith("bulk"), focused(s.page)


def one_of_two_ticked_is_handled_elsewhere(site: Callable[..., Site], button: str) -> Site:
    """The focus is on `button` below the two ticked drafts when `d2` goes."""
    s = reviewing(site)
    for box in s.page.locator("#needs").get_by_role("checkbox").all():
        box.check()
    bulk = s.page.locator(".bulk")
    bulk.get_by_role("button", name=button).focus()
    interface = load_interface(s.vault, load_manifest(s.vault))
    pending.resolve_pending(s.vault, interface, ["d2"], today=ui_world.NOW.date())
    until(lambda: s.page.wait_for_timeout(50) or squeeze(bulk.inner_text()) == "1 selected: Approve Discard")
    return s


def check_the_two_buttons_mean_the_drafts_that_are_ticked(site: Callable[..., Site]) -> None:
    """One of the two ticked is handled elsewhere: the focus doesn't stay on
    the button that meant both."""
    s = one_of_two_ticked_is_handled_elsewhere(site, "Approve")
    assert not focused(s.page).startswith("bulk"), focused(s.page)
    bulk = s.page.locator(".bulk")
    asked: list[dict] = []
    s.page.on("request", lambda request: asked.append(request.post_data_json) if request.url.endswith("/api/drafts") else None)
    bulk.get_by_role("button", name="Approve").click()
    answered(s)
    assert D1 in log_of(s, MARCH_5) and len(asked) == 1 and "d2" not in json.dumps(asked), asked


def check_undo_changes_nothing(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    before = [(s.vault / rel).read_bytes() for rel in (MARCH_5, MARCH_10)]
    draft(s, "Planned").get_by_role("button", name="Approve").click()
    draft(s, "Labelled").get_by_role("button", name="Discard").click()
    with s.page.expect_response("**/api/home"):
        come_back(s.page)
    s.page.wait_for_timeout(300)
    assert draft(s, "Labelled").count() == draft(s, "Planned").count() == 0, "a refresh brought a waiting draft back"
    for _ in range(2):
        s.page.get_by_role("button", name="Undo").first.click()
    assert draft(s, "Labelled").count() == draft(s, "Planned").count() == 1
    s.page.wait_for_timeout(7000)
    assert [(s.vault / rel).read_bytes() for rel in (MARCH_5, MARCH_10)] == before


def check_closing_the_tab_saves_what_waits(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    s.page.wait_for_timeout(2000)
    close_tab(s.page)
    until(lambda: D2 in log_of(s, MARCH_10), within=3)
    assert s.ended(15) and s.process.returncode == 0


def check_closing_the_tab_while_a_draft_is_being_saved_saves_it(site: Callable[..., Site]) -> None:
    """The undo time is over and the tab still asks whose server it is, so
    the approval hasn't left it when it closes."""
    s = reviewing(site)
    held: list[object] = []
    s.page.route("**/api/hello", held.append)
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    until(lambda: s.page.wait_for_timeout(50) or s.page.locator(".toast", has_text="Saving").count() == 1)
    until(lambda: s.page.wait_for_timeout(50) or bool(held))
    assert D2 not in log_of(s, MARCH_10)
    close_tab(s.page)
    until(lambda: D2 in log_of(s, MARCH_10), within=3)
    assert log_of(s, MARCH_10).count("^d2") == 1


def check_a_changed_draft_comes_back(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    note = s.vault / MARCH_10
    note.write_text(note.read_text(encoding="utf-8").replace("41 photos", "42 photos"), encoding="utf-8")
    answered(s)
    back = draft(s, "42 photos")
    back.wait_for()
    assert "This draft changed. Read it again." in back.inner_text() and "42 photos" not in log_of(s, MARCH_10)


def check_a_draft_handled_elsewhere_is_said(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    interface = load_interface(s.vault, load_manifest(s.vault))
    pending.resolve_pending(s.vault, interface, ["d2"], today=ui_world.NOW.date())
    s.page.locator(".toast", has_text="Already handled elsewhere: “Labelled the photos”.").wait_for(timeout=12_000)
    assert draft(s, "Labelled").count() == 0 and log_of(s, MARCH_10).count("^d2") == 1


def check_a_busy_vault_gives_the_draft_back(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    with logline.vault_lock(s.vault):
        s.page.get_by_text("Not saved: another program is writing to the vault; try again.").wait_for(timeout=25_000)
    assert draft(s, "Labelled").count() == 1 and D2 in waiting_in(s, MARCH_10)


def check_a_draft_that_changed_under_an_open_edit_isnt_discarded_unread(site: Callable[..., Site]) -> None:
    """The edit goes on showing the words that it was opened with."""
    s = reviewing(site)
    note = s.vault / MARCH_10
    draft(s, "Labelled").get_by_role("button", name="Edit").click()
    with s.page.expect_response("**/api/home*"):
        note.write_text(note.read_text(encoding="utf-8").replace("41 photos", "42 photos"), encoding="utf-8")
    s.page.wait_for_timeout(300)
    s.page.get_by_role("checkbox", name="Select the draft: Labelled").check()
    s.page.locator(".bulk").get_by_role("button", name="Discard").click()
    answered(s)
    back = draft(s, "42 photos")
    back.get_by_text("This draft changed. Read it again.").wait_for()
    assert "42 photos" in waiting_in(s, MARCH_10)
    back.get_by_role("button", name="Discard").click()
    answered(s)
    assert "42 photos" not in note.read_text(encoding="utf-8")


def check_a_stopped_server_gives_the_draft_back(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    s.stop()
    s.page.get_by_text("Not saved: Erudition doesn't answer.").wait_for(timeout=12_000)
    assert s.page.locator("#gone").is_visible() and draft(s, "Labelled").count() == 1
    s.trouble[:] = [text for text in s.trouble if "ERR_CONNECTION_REFUSED" not in text]


def check_typed_text_comes_back_with_its_draft(site: Callable[..., Site]) -> None:
    """On Undo, and when the draft changed before it was sent; saving it again
    then puts it over the text that was shown."""
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Edit").click()
    s.page.get_by_label("What happened").fill("My words")
    s.page.keyboard.press("Enter")
    s.page.get_by_role("button", name="Undo").click()
    assert s.page.get_by_label("What happened").input_value() == "My words"
    s.page.keyboard.press("Enter")
    note = s.vault / MARCH_10
    note.write_text(note.read_text(encoding="utf-8").replace("41 photos", "42 photos"), encoding="utf-8")
    answered(s)
    s.page.get_by_text("This draft changed. Read it again.").wait_for()
    s.page.get_by_text("Labelled the photos → 42 photos").wait_for()
    assert s.page.get_by_label("What happened").input_value() == "My words" and "My words" not in note.read_text(encoding="utf-8")
    s.page.get_by_role("button", name="Save and approve").click()
    answered(s)
    until(lambda: "My words → 41 photos" in log_of(s, MARCH_10))


# --- v18/02: every tile's label on one line --------------------------------


LABEL_LINES = """() => [...document.querySelectorAll('#bar dl.counts dt')].map(dt => {
  const shown = dt.querySelector('[aria-hidden=true]') ?? dt, range = document.createRange();
  range.selectNodeContents(shown);
  return [shown.innerText, new Set([...range.getClientRects()].map(box => Math.round(box.top))).size];
})"""


def check_every_tiles_label_fits_one_line(site: Callable[..., Site]) -> None:
    """The plan's S3: a label that wraps reads as two labels."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    views = ["#/", f"#/project/{BAKERY}", "#/memories", "#/health", "#/log",
             *(f"#/settings/{tab}" for tab in ("appearance", "home", "context", "access", "machines", "about"))]
    for width in (1280, 560):
        page.set_viewport_size({"width": width, "height": 900})
        for appearance in ("light", "dark"):
            page.emulate_media(color_scheme=appearance)
            for at in views:
                go(page, at)
                page.locator("#bar dl.counts dt").first.wait_for()
                soon(page, lambda: page.locator("#bar dl.counts dt").count() >= 2)
                lines = page.evaluate(LABEL_LINES)
                assert all(count == 1 for _, count in lines), (width, appearance, at, lines)


def check_a_tile_shows_a_short_label_and_reads_its_full_name(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    go(page, "#/")
    first = page.locator("#bar .counts > div").first
    first.locator("dd").wait_for()
    assert first.locator("dt [aria-hidden=true]").text_content() == "Working"
    assert first.locator("dt .unseen").text_content() == "Threads working" and first.get_attribute("title") == "Threads working"
    assert page.locator("#bar").get_by_text("Threads working").count() == 1
    shown = [dt.text_content() for dt in page.locator("#bar dt [aria-hidden=true]").all()]
    assert shown == ["Working", "Waiting", "Open", "Logged"], shown
    go(page, f"#/project/{BAKERY}")
    soon(page, lambda: page.locator("#bar dt [aria-hidden=true]").count() == 3)
    shown = page.evaluate("[...document.querySelectorAll('#bar dt')].map(dt => (dt.querySelector('[aria-hidden=true]') ?? dt).textContent)")
    assert shown == ["Open", "Waiting", "Threads", "Touched"], shown
    names = [dt.text_content() for dt in page.locator("#bar dt .unseen").all()]
    assert names == ["Open objectives", "Waiting on you", "Last touched"], names
    no_findings(page)


# --- v18/04: red off decoration --------------------------------------------


def check_a_waiting_cards_index_is_muted_and_its_kind_keeps_its_colour(site: Callable[..., Site]) -> None:
    """DIRECTION.md: red marks what waits on you, not its number."""
    s = stubbed(site, threads(), home=asking(question("thread-x", "Plan the beds", None)))
    page = s.page
    page.locator(".item.question .kind .n").first.wait_for()
    muted, accent = role_color(page, "--text-muted"), role_color(page, "--accent")
    numbers = page.locator(".item .kind .n").evaluate_all("all => all.map(n => getComputedStyle(n).color)")
    assert numbers and set(numbers) == {muted}, (numbers, muted)
    assert style(page.locator(".item.question .kind").first, "color") == accent


def check_an_account_tag_sits_on_the_neutral_surface(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    for appearance in ("light", "dark"):
        page.emulate_media(color_scheme=appearance)
        go(page, "#/")
        page.locator("#app .tag").first.wait_for()
        probe = page.evaluate("""() => { const i = document.createElement('i'); i.style.background = 'var(--code-bg)'; document.body.append(i);
          const said = getComputedStyle(i).backgroundColor; i.remove(); return said; }""")
        grounds = page.locator("#app .tag").evaluate_all("all => all.map(tag => getComputedStyle(tag).backgroundColor)")
        assert set(grounds) == {probe}, (appearance, grounds, probe)


def fills_up(s: Site, log: page_world.Transcript, tokens: int) -> None:
    log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 4_000, tokens)
    threadpage.bind(s.vault, "thread-sowing", str(log.save(s.vault.parent / "home" / ".claude")))


def check_the_panel_keeps_its_thread_while_a_person_is_in_it(site: Callable[..., Site]) -> None:
    """Another thread becomes the fullest. What is typed about compacting
    stays in view with its own button, and is what that button sends. Once
    the person has left the panel it shows the fullest thread."""
    s = site(shop, page_world)
    page, sent = s.page, []
    page.route("**/api/compact", lambda route: (sent.append(route.request.post_data_json), route.fulfill(json={"asked": True})))
    settled(page)
    panel, text = page.locator("#working .feature"), page.get_by_label("What the compaction should keep, if anything")
    ours = "Order form and prices"
    assert panel.get_attribute("aria-label") == f"The fullest thread: {ours}"
    text.click()
    page.keyboard.type("keep the prices")
    page.keyboard.press("Tab")
    log = sowing(s)
    fills_up(s, log, 140_000)
    page.locator("#working .cards").get_by_role("link", name="Sow the winter seeds").wait_for(timeout=2 * WITHIN)
    assert panel.locator("h3").inner_text() == ours and panel.get_attribute("aria-label") == ours
    assert text.input_value() == "keep the prices" and page.evaluate("document.activeElement.textContent") == "Compact"
    page.keyboard.press("Enter")
    soon(page, lambda: len(sent) == 1)
    assert sent == [{"thread": SHOP, "instructions": "keep the prices"}]

    fills_up(s, log, 141_000)
    page.wait_for_timeout(WITHIN + 500)
    assert panel.locator("h3").inner_text() == ours, "it went on to another thread under the focus"
    page.get_by_role("link", name="Whole log").focus()
    page.locator("#working .feature h3", has_text="Sow the winter seeds").wait_for(timeout=WITHIN)
    assert panel.get_attribute("aria-label") == "The fullest thread: Sow the winter seeds"


def check_a_compaction_is_seen_in_a_thread_that_isnt_the_fullest_any_more(site: Callable[..., Site]) -> None:
    """It makes the thread small, so the answer that brings it gives the
    ridge of another one. The panel keeps the thread under the focus."""
    s = site(shop, page_world)
    page = s.page
    page.route("**/api/compact", lambda route: route.fulfill(json={"asked": True}))
    fills_up(s, sowing(s), 60_000)
    settled(page)
    panel = page.locator("#working .feature")
    assert panel.locator("h3").inner_text() == "Order form and prices"
    panel.get_by_role("button", name="Compact", exact=True).focus()
    page.keyboard.press("Enter")
    panel.get_by_text("Compaction asked").wait_for()
    log = talk(s.vault)
    log.compaction(167_000, 24_000)
    save(s.vault, log)
    panel.get_by_text("Compacted", exact=True).wait_for(timeout=2 * WITHIN)
    assert panel.locator("h3").inner_text() == "Order form and prices"


def check_only_a_thread_of_the_viewers_own_offers_compact(site: Callable[..., Site], shots: Path) -> None:
    """The server refuses it for another account's. What was typed while a
    thread offered it stays to copy, readable on the panel."""
    s = site(shop, page_world)
    page, changes, keep = s.page, {}, "What the compaction should keep, if anything"
    stub(s.context, "/api/active", lambda said: said.update(threads=[{**row, **changes} for row in said["threads"] if row["thread"] == "thread-bakery"], grouped=[]))
    page.reload()
    settled(page)
    panel = page.locator("#working .feature")
    panel.get_by_role("link", name="Open thread").wait_for()
    assert panel.locator("h3").inner_text() == "Order form" and panel.get_by_role("button", name="Compact").count() == page.get_by_label(keep).count() == 0
    page.screenshot(path=shots / "home-thread-of-another-account.png")

    theirs = s.open(s.new_link("acme"))
    settled(theirs)
    theirs.locator("#working .feature").get_by_role("button", name="Compact", exact=True).wait_for()
    theirs.get_by_label(keep).fill("keep the prices")
    theirs.get_by_role("link", name="Whole log").focus()
    changes["compact"] = False
    with theirs.expect_response(re.compile("/api/active")):
        poll(theirs)
    theirs.locator("#working .feature").get_by_text("This is gone. Your text is still here to copy.").wait_for()
    for scheme in ("light", "dark"):
        theirs.emulate_media(color_scheme=scheme)
        theirs.screenshot(path=shots / f"home-text-for-a-compaction-to-copy-{scheme}.png")
        no_findings(theirs)
    assert theirs.get_by_label(keep).input_value() == "keep the prices" and theirs.get_by_role("button", name="Compact", exact=True).count() == 0


def check_text_about_compacting_stays_when_its_thread_is_gone(site: Callable[..., Site]) -> None:
    """Typed, left, and then the thread is off the list. The text goes with
    a person's own Escape or deletion only."""
    rows = threads()
    s = site(normal, ui_world)
    page, given = s.page, {"threads": rows}
    stub(s.context, "/api/active", lambda said: said.update(threads=copy.deepcopy(given["threads"]), problems=[]))
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    settled(page)
    panel, text = page.locator("#working .feature"), page.get_by_label("What the compaction should keep, if anything")
    ours = panel.locator("h3").inner_text()
    text.fill("keep the prices")
    page.get_by_role("link", name="Whole log").focus()
    given["threads"] = rows[1:]
    with page.expect_response(re.compile("/api/active")):
        poll(page)
    page.wait_for_timeout(300)
    assert inner_texts(page.locator("#working .cards h3")) == [one["title"] for one in rows[1:]]
    assert panel.locator("h3").inner_text() == ours and text.input_value() == "keep the prices"
    assert "Not running any more" in panel.text_content()
    text.fill("")
    page.get_by_role("link", name="Whole log").focus()
    page.locator("#working .feature h3", has_text=rows[1]["title"]).wait_for()


def check_the_focus_never_goes_to_a_control_that_acts_on_something_else(site: Callable[..., Site]) -> None:
    """A draft is handled elsewhere while its Approve has the focus. The next
    Enter was meant for it, so it does nothing to the draft before."""
    s = site(shop, page_world)
    page, sent = s.page, []
    page.route("**/api/drafts", lambda route: (sent.append(route.request.post_data_json), route.continue_()))
    settled(page)
    draft = page.locator("#needs .item", has_text="Labelled the photos")
    draft.get_by_role("button", name="Approve").focus()
    line = "- [[Garden]] Labelled the photos \u2192 41 photos (auto:session) ^d2\n"
    note = s.vault / MARCH_10
    assert line in note.read_text(encoding="utf-8")
    note.write_text(note.read_text(encoding="utf-8").replace(line, ""), encoding="utf-8", newline="\n")
    draft.wait_for(state="detached", timeout=WITHIN)
    assert focused(page) != "BODY" and page.evaluate("document.activeElement.matches('a, h1, h2, summary, [aria-expanded]')"), focused(page)
    page.keyboard.press("Enter")
    page.wait_for_timeout(500)
    assert page.locator(".toast").count() == 0 and sent == []


# --- the groups of T3 Code (v22/07) ----------------------------------------------------------

BREAD = {"id": "g-bread", "name": "Bread week"}
BAKED = {"thread-dough": ("Mix the dough", "Shop-Site", 80_000, "07:30"), "thread-crust": ("Score the crust", "Shop-Site", 40_000, "07:40"),
         "thread-beds": ("Feed the starter", "Garden", 30_000, "07:20"), "thread-old": ("Order the flour", "Shop-Site", 20_000, None)}
"""What the group of `baking` holds beside `SHOP`: title, folder, tokens and
when it was written, None for the day before."""


def baked(vault: Path, thread: str, tokens: int | None = None) -> page_world.Transcript:
    named, folder, size, at = BAKED[thread]
    log = page_world.Transcript(f"66666666-2222-4333-8444-{list(BAKED).index(thread):012}", vault.parent / "code" / folder)
    log.prompt(named)
    log.title(named)
    log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 4_000, tokens or size)
    day, minute = ("2026-03-10", at) if at else ("2026-03-09", "07:00")
    log.lines = [re.sub(r"2026-03-10T07:\d\d", f"{day}T{minute}", line) for line in log.lines]
    threadpage.bind(vault, thread, str(log.save(vault.parent / "home" / ".claude")))
    return log


def t3_groups(vault: Path, **groups: dict | None) -> None:
    """T3 Code has these threads in these groups from now on."""
    page_world.t3_says(vault.parent / "bin", {name.replace("_", "-"): {"folder": str(vault.parent / "code/Shop-Site"), "group": group}
                                              for name, group in groups.items()})


def baking(vault: Path) -> None:
    """`shop`, whose Garden note names its repo, with four more threads. T3
    Code has all but the fullest one, `SHOP`, in the group Bread week, and one
    of them isn't on Home."""
    shop(vault)
    note = vault / "01-Projects/Garden/Garden.md"
    note.write_text(note.read_text(encoding="utf-8").replace("type: project\n", "type: project\nrepo: Garden\n"), encoding="utf-8")
    for thread in BAKED:
        baked(vault, thread)
    t3_groups(vault, thread_shop=None, thread_dough=BREAD, thread_crust=BREAD, thread_beds=BREAD, thread_old=BREAD)


def group(page: Page, name: str = "Bread week") -> Locator:
    return page.locator("#app .group", has=page.locator(".group-name", has_text=re.compile(rf"^{re.escape(name)}$")))


def folds(page: Page, name: str = "Bread week") -> Locator:
    return page.locator("#app").get_by_role("button", name=name, exact=True)


def is_unfolded(page: Page, name: str = "Bread week") -> bool:
    return folds(page, name).get_attribute("aria-expanded") == "true"


def in_ui_settings(vault: Path, account: str = "personal") -> list[str]:
    path = vault / ".erudition/ui-settings.json"
    return json.loads(path.read_text(encoding="utf-8")).get(account, {}).get("open_groups", []) if path.exists() else []


def check_a_groups_threads_are_one_card_that_opens(site: Callable[..., Site]) -> None:
    """With the server's own rows, by mouse and by keyboard. The cards follow
    the button, and the one that isn't on Home has a line of its own."""
    s = site(baking, page_world)
    page = s.page
    folds(page).wait_for(timeout=8_000)
    cards = page.locator("#working > .cards > .thread-card")
    soon(page, lambda: "4 THREADS" in group(page).inner_text().upper())
    text = squeeze(group(page).inner_text()).upper()
    assert text == "B G 4 THREADS BREAD WEEK MIX THE DOUGH 48% 80K OF 167K IDLE SINCE 08:40", text
    assert "SCORE THE CRUST" not in text and page.locator("#working .cards").get_by_role("link", name="Score the crust").count() == 0
    order = inner_texts(cards.locator(".card-title"))
    assert order[0] == "Bread week", order
    box = group(page).bounding_box()
    assert box
    page.mouse.click(box["x"] + box["width"] - 12, box["y"] + box["height"] - 12)
    soon(page, lambda: is_unfolded(page))
    assert focused(page) == "group g-bread"
    assert inner_texts(group(page).locator("h4")) == ["Mix the dough", "Score the crust", "Feed the starter"]
    stops = []
    for _ in range(4):
        page.keyboard.press("Tab")
        stops.append(focused(page))
    assert stops == ["card thread-dough", "card thread-crust", "card thread-beds", "others g-bread"], stops
    assert page.evaluate("[document.activeElement.textContent, document.activeElement.ariaExpanded]") == ["1 more open", "false"]
    page.keyboard.press("Enter")
    line = group(page).locator(".others li")
    assert squeeze(line.inner_text()).upper() == "ORDER THE FLOUR BAKERY · IDLE SINCE 9 MAR, 08:00", line.inner_text()
    assert focused(page) == "others g-bread" and line.get_by_role("link").get_attribute("href") == "#/thread/thread-old"
    folds(page).focus()
    page.keyboard.press("Space")
    soon(page, lambda: not is_unfolded(page))
    assert focused(page) == "group g-bread" and group(page).locator("a").count() == 0


def check_an_open_group_is_remembered_and_its_others_are_folded_again(site: Callable[..., Site]) -> None:
    """Over another view, a reload and a new server, for this account only."""
    s = site(baking, page_world)
    page = s.page
    folds(page).click()
    soon(page, lambda: in_ui_settings(s.vault) == ["g-bread"])
    page.get_by_role("button", name="1 more open").click()
    group(page).get_by_role("link", name="Order the flour").wait_for()
    go(page, "#/health")
    go(page, "#/")
    assert is_unfolded(page) and group(page).get_by_role("link", name="Order the flour").count() == 0
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    folds(page).wait_for(timeout=8_000)
    assert is_unfolded(page)
    s.kill()
    s.start()
    page = s.open(s.link)
    folds(page).wait_for(timeout=8_000)
    assert is_unfolded(page)
    folds(page).click()
    soon(page, lambda: in_ui_settings(s.vault) == [])
    s.trouble.clear()


def check_the_panels_thread_stands_in_its_open_group_as_a_line(site: Callable[..., Site]) -> None:
    """The fullest thread is in a group. Folded, the group is another card,
    which stays folded while the panel's title has the focus, by the keyboard
    and after a way back: that title is no card of the group's."""
    s = site(baking, page_world)
    t3_groups(s.vault, thread_shop=BREAD, thread_dough=BREAD, thread_crust=BREAD)
    s = _started_again(s)
    page = s.page
    folds(page).wait_for(timeout=8_000)
    soon(page, lambda: "3 THREADS" in group(page).inner_text().upper())
    title = page.locator("#working .feature h3 a")
    assert title.inner_text() == "Order form and prices"
    title.press("Enter")
    page.wait_for_url("**/#/thread/thread-shop")
    page.go_back()
    settled(page)
    assert (focused(page), is_unfolded(page)) == ("card thread-shop", False), (focused(page), is_unfolded(page))
    folds(page).click()
    line = group(page).locator(".shown-above")
    line.wait_for()
    assert squeeze(line.inner_text()).upper() == "ORDER FORM AND PRICES SHOWN ABOVE", line.inner_text()
    assert inner_texts(group(page).locator("h4")) == ["Mix the dough", "Score the crust"]
    assert page.locator("[data-k='card thread-shop']").count() == 1, "the panel alone links to it"


def _started_again(s: Site) -> Site:
    """The page of a server that hears T3 Code for the first time."""
    s.kill()
    s.start()
    s.page.close()
    s.page = s.open(s.link)
    s.trouble.clear()
    return s


def check_a_groups_card_says_what_its_threads_do_under_its_whole_name(site: Callable[..., Site]) -> None:
    """The most urgent state and how many are in each, a project's letter only
    beside another one, and a name that has no room on the screen whole in the
    text and in its tip."""
    long = ("Bread week and all " * 11)[:200].strip()
    rows = [row(name, title, share, state, ridge=None, turns=None, frees=None) for name, title, share, state in (
        ("thread-b", "Import the old tickets", 0.36, "working"), ("thread-c", "Weekly digest", 0.22, "working"), ("thread-d", "Shelf labels", 0.12, "idle"),
        ("thread-e", "Oven times", 0.1, "waiting"), ("thread-f", "Flour prices", 0.08, "working"))]
    given = grouped([*threads()[:1], *rows], {"works": (long, ["thread-b", "thread-c", "thread-d"]), "waits": ("Ovens", ["thread-e", "thread-f"])})
    page = stubbed(site, given["threads"], grouped=given["grouped"]).page
    texts = [squeeze(text).upper() for text in inner_texts(page.locator("#app .group"))]
    assert len(texts) == 2 and texts[0].startswith("3 THREADS · 2 WORKING BREAD WEEK AND ALL") and texts[0].endswith(" WORKING"), texts
    assert texts[1].startswith("2 THREADS · 1 WORKING · 1 WAITING ON YOU OVENS OVEN TIMES") and texts[1].endswith(" WAITING ON YOU"), texts
    name = page.locator("#app .group-name").first
    assert name.text_content() == name.get_attribute("title") == long
    assert name.locator("bdi").evaluate("el => el.scrollWidth > el.clientWidth") and name.bounding_box()["height"] < 30  # type: ignore[index]


def check_a_group_folded_in_another_tab_stays_open_round_the_focus(site: Callable[..., Site]) -> None:
    """Also when that is on the button of who else is open, or on one of their
    links, which is no card of the group's."""
    given = grouped(threads(), {"g": ("Bread week", ["thread-b", "thread-c"])}, {"g": 2}, ["g"])
    page = stubbed(site, given["threads"], grouped=given["grouped"]).page
    others = page.locator("[data-k='others g']")
    others.click()
    for held in ("others g", "card g-more-1", "card thread-c"):
        page.locator(f"[data-k='{held}']").focus()
        given["grouped"][0]["is_open"] = False
        poll(page)
        page.wait_for_timeout(400)
        assert is_unfolded(page) and focused(page) == held, held
        page.locator("[data-k=title]").focus()
        soon(page, lambda: not is_unfolded(page))
        given["grouped"][0]["is_open"] = True
        poll(page)
        soon(page, lambda: is_unfolded(page))
        settled(page)


def check_a_thread_that_waits_in_a_folded_group_keeps_its_line(site: Callable[..., Site]) -> None:
    rows = threads()
    rows[1]["state"] = "waiting"
    given = grouped(rows, {"g": ("Bread week", ["thread-b", "thread-c"])})
    s = stubbed(site, given["threads"], home=asking(question("thread-b", "Import the old tickets", "Which year first?")), grouped=given["grouped"])
    page = s.page
    assert "2 THREADS · 1 WAITING ON YOU" in squeeze(group(page).inner_text()).upper()
    needs = page.locator("#needs .item.question", has_text="Which year first?")
    assert needs.count() == 1 and needs.get_by_role("link", name="Open in T3 Code").count() == 1
    folds(page).click()
    soon(page, lambda: is_unfolded(page))
    assert needs.count() == 1 and "WAITING ON YOUR ANSWER" in group(page).locator(".cards").inner_text().upper()
    given = grouped(threads("waiting"), {"g": ("Bread week", ["thread-a", "thread-c"])}, opened=["g"])
    s = stubbed(site, given["threads"], home=asking(question("thread-a", "Retry failed card payments", None)), grouped=given["grouped"])
    assert squeeze(group(s.page).locator(".shown-above").inner_text()).upper() == "RETRY FAILED CARD PAYMENTS SHOWN ABOVE WAITING ON YOU"
    assert "Only the thread above waits on you." not in s.page.locator("#needs").inner_text(), "the vault's own items wait too"


def check_text_and_focus_stay_when_a_group_forms_round_their_thread(site: Callable[..., Site]) -> None:
    """The text about compacting is typed in the panel while its thread joins
    a group, and the focus is on a card while a group forms round it: that
    group is open for as long as the focus stays in it, and nothing is
    remembered. The threads work, so T3 Code is asked about each of them all
    the time."""
    s = site(baking, page_world)
    (s.vault.parent / "bin/t3-status").write_text("running", encoding="utf-8")
    t3_groups(s.vault, thread_shop=None, thread_dough=None, thread_crust=None, thread_beds=None)
    s = _started_again(s)
    page = s.page
    settled(page)
    text = page.get_by_label("What the compaction should keep, if anything")
    text.click()
    page.keyboard.type("keep the pri")
    t3_groups(s.vault, thread_shop=BREAD, thread_dough=BREAD, thread_crust=None, thread_beds=None)
    page.clock.fast_forward(1_000)
    page.keyboard.type("ces")
    page.wait_for_timeout(18_000)
    page.keyboard.type(" and the dates")
    assert text.input_value() == "keep the prices and the dates" and page.locator("#working .feature h3").inner_text() == "Order form and prices"
    text.fill("")
    page.locator("[data-k='card thread-crust']").focus()
    folds(page).wait_for(timeout=20_000)
    t3_groups(s.vault, thread_shop=BREAD, thread_dough=BREAD, thread_crust=BREAD, thread_beds=None)
    page.locator(".group .where", has_text="3 threads").wait_for(timeout=25_000)
    assert focused(page) == "card thread-crust" and is_unfolded(page), focused(page)
    assert in_ui_settings(s.vault) == []
    page.get_by_role("link", name="Whole log").focus()
    soon(page, lambda: not is_unfolded(page))
    assert focused(page) == "whole log"


def check_a_group_whose_last_thread_leaves_while_it_is_open_goes(site: Callable[..., Site]) -> None:
    given = grouped(threads(), {"g": ("Bread week", ["thread-b", "thread-c"])}, opened=["g"])
    s = stubbed(site, given["threads"], grouped=given["grouped"])
    page = s.page
    assert is_unfolded(page)
    page.locator("[data-k='card thread-c']").focus()
    given["grouped"][:] = grouped(threads(), {"g": ("Bread week", ["thread-c"])}, opened=["g"])["grouped"]
    poll(page)
    soon(page, lambda: page.locator("#app .group").count() == 0)
    assert focused(page) == "card thread-c"
    card = page.locator("#working > .cards > .thread-card").nth(1)
    assert squeeze(card.inner_text()).upper().startswith("G GARDEN · MY-LAPTOP · BREAD WEEK WEEKLY DIGEST"), card.inner_text()
    given["grouped"].clear()
    poll(page)
    soon(page, lambda: "BREAD WEEK" not in page.locator("#working").inner_text().upper())
    assert focused(page) == "card thread-c"


CUT = "el => el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight"


def lines_of(one: Locator) -> int:
    return round(one.evaluate("el => el.getBoundingClientRect().height / parseFloat(getComputedStyle(el).lineHeight)"))


def check_a_lone_thread_of_a_group_is_its_card_with_the_groups_name(site: Callable[..., Site]) -> None:
    """In the panel too. A long one is cut, and whole in its tip and for a
    screen reader."""
    long = "Bread week and everything that belongs to it " * 8
    given = grouped(threads(), {"a": (long.strip(), ["thread-a"]), "b": ("", ["thread-b"])})
    s = stubbed(site, given["threads"], grouped=given["grouped"])
    page = s.page
    assert page.locator("#app .group").count() == 0 and page.locator("#working .cards .thread-card").count() == 2
    named = page.locator("#working .feature .in-group")
    assert named.text_content() == named.get_attribute("title") == long.strip()
    assert named.evaluate(CUT) and lines_of(named) == 3
    assert squeeze(page.locator("#working .cards .where").first.inner_text()).upper() == "A ATLAS · MY-LAPTOP · UNNAMED GROUP"


def check_a_fold_counts_at_once_and_says_when_it_isnt_remembered(site: Callable[..., Site]) -> None:
    """An answer that was on its way before the press turns nothing back, and
    neither does a server that can't write. Where no answer came it may be
    saved: the page says neither."""
    given = grouped(threads(), {"g": ("Bread week", ["thread-b", "thread-c"])})
    s = stubbed(site, given["threads"], grouped=given["grouped"])
    page, sent = s.page, []
    page.route("**/api/fold-group", lambda route: (sent.append(route.request.post_data_json), route.fulfill(json={"ok": True})))
    folds(page).click()
    soon(page, lambda: is_unfolded(page) and sent == [{"group": "g", "open": True}])
    poll(page)
    page.wait_for_timeout(300)
    assert is_unfolded(page), "a document made before the save folded it again"
    given["grouped"][0]["is_open"] = True
    poll(page)
    page.wait_for_timeout(300)
    given["grouped"][0]["is_open"] = False
    poll(page)
    soon(page, lambda: not is_unfolded(page))
    page.unroute("**/api/fold-group")
    page.route("**/api/fold-group", lambda route: route.fulfill(status=503, json={"error": "The vault is busy."}))
    folds(page).click()
    toast(page, "The group is open in this tab only: The vault is busy.")
    poll(page)
    page.wait_for_timeout(300)
    assert is_unfolded(page)
    page.unroute("**/api/fold-group")
    page.route("**/api/fold-group", lambda route: route.abort())
    folds(page).click()
    toast(page, "No answer came, so it isn't known whether the group stays folded.")
    assert not is_unfolded(page)
    s.trouble[:] = [text for text in s.trouble if "503" not in text and "ERR_FAILED" not in text]


def check_a_group_pressed_in_one_tab_follows_the_other_tab_afterwards(site: Callable[..., Site]) -> None:
    """Also one that was opened and folded at once: the server's word is then
    the same as before, and no document of it comes."""
    s = site(baking, page_world)
    page, other = s.page, s.open(s.new_link())
    for one in (page, other):
        folds(one).wait_for(timeout=8_000)
    for presses in (1, 2):
        for _ in range(presses):
            folds(page).click()
        stands = is_unfolded(page)
        soon(page, lambda: in_ui_settings(s.vault) == (["g-bread"] if stands else []))
        soon(other, lambda: is_unfolded(other) == stands)
        folds(other).click()
        soon(page, lambda: is_unfolded(page) != stands)
        soon(page, lambda: in_ui_settings(s.vault) == ([] if stands else ["g-bread"]))
        page.wait_for_timeout(3_000)
        assert is_unfolded(page) == is_unfolded(other) != stands


def many(count: int, state: str = "idle") -> list[dict]:
    return [row(f"many-{n}", f"Loaf number {n + 1}", round(0.9 - n * 0.025, 3), state if n else "working", turns=None, frees=None,
                letter="BGA"[n % 3], name=("Bakery", "Garden", "Atlas")[n % 3]) for n in range(count)]


def grouped(rows: list[dict], groups: dict[str, tuple[str, list[str]]], more: dict[str, int] | None = None, opened: list[str] | None = None,
            project: str | None = None) -> dict:
    """What `/api/active` says of `rows` in these groups, made by the server's
    own code: each group's name and threads, and how many `more` are open."""
    others = {f"{id}-more-{n}": {"thread": f"{id}-more-{n}", "title": f"Quiet loaf {n + 1}" + ", and what became of it over the winter" * (n % 2),
                                 "project": rows[n % len(rows)]["project"], "since": f"2026-03-0{9 - n % 5}T07:40:00.000Z"}
              for id, count in (more or {}).items() for n in range(count)}
    known = [threadgroups.Known(thread, id, name, True, True) for id, (name, threads) in groups.items()
             for thread in (*threads, *(other for other in others if other.startswith(f"{id}-more-")))]
    rows = sorted(rows, key=lambda one: -(one["share"] or 0))
    return {"threads": rows, "grouped": threadgroups.shown(rows, known, others.get, opened or [], project)}


GROUP_STATES: dict[str, tuple[dict, Callable[[dict], object] | None]] = {
    "folded": (grouped(threads(), {"g": ("Bread week", ["thread-b", "thread-c"])}, {"g": 2}), None),
    "open": (grouped(threads(), {"g": ("Bread week", ["thread-b", "thread-c"])}, {"g": 3}, ["g"]), None),
    "panel": (grouped([*threads("waiting"), *many(30)[8:12]], {"g": ("Bread week", ["thread-a", "thread-c", "many-9"])}, {"g": 1}, ["g"]),
              asking(question("thread-a", "Retry failed card payments", "Refund the whole order, or only the failed item?"))),
    "only": (grouped(many(6), {"g": ("Bread week", ["many-0", "many-2", "many-4"]), "h": ("Garden", ["many-1", "many-3", "many-5"])}), None),
    "one": (grouped(threads(), {"g": ("Bread week", ["thread-a"]), "h": ("Bread week", ["thread-b"])}), None),
    "two": (grouped(threads(), {"g": ("Bread week", ["thread-a", "thread-b"])}, None, ["g"]), None),
    "thirty": (grouped(many(30), {"g": ("Bread week", [f"many-{n}" for n in range(30)])}, {"g": 12}, ["g"]), None),
    "waiting": (grouped(many(4, "waiting")[1:], {"g": ("Bread week", ["many-1", "many-2", "many-3"])}),
                asking(*(question(f"many-{n}", f"Loaf number {n + 1}", "Rye or wheat?") for n in (1, 2, 3)))),
    "names": (grouped(many(8), {"long": (("Bread week and all " * 11)[:200], ["many-0", "many-1", "many-6"]), "emoji": ("🍞🥐🥖", ["many-2", "many-3"]),
                                "none": ("", ["many-4", "many-5"])}), None),
    "names-open": (grouped(many(8), {"long": ("Bread" * 40, ["many-0", "many-1", "many-6"]), "emoji": ("🍞🥐🥖", ["many-2", "many-3"]), "none": ("", ["many-4", "many-5"])},
                           {"emoji": 2}, ["long", "emoji"]), None),
}


def check_every_state_of_a_group_looks_right(site: Callable[..., Site], shots: Path) -> None:
    """Night and day, at 1280, 560 and 400 px: it fits, no text lies over
    text, axe finds nothing serious, and a name stays on one line."""
    for name, (given, home) in GROUP_STATES.items():
        for scheme in ("light", "dark"):
            s = stubbed(site, given["threads"], home=home, grouped=given["grouped"], color_scheme=scheme)
            for more in s.page.locator("[data-k^='others ']").all():
                more.click()
            s.page.locator("[data-k=title]").focus()
            for width in WIDTHS:
                s.page.set_viewport_size({"width": width, "height": 900})
                s.page.wait_for_timeout(50)
                fits(s.page, name)
                no_text_over_text(s.page, f"group {name} {scheme} {width}")
                tall = s.page.locator(".group-name").evaluate_all("all => all.filter(el => el.getBoundingClientRect().height > 30).map(el => el.textContent)")
                assert not tall, (name, width, tall)
                s.page.screenshot(path=shots / f"group-{name}-{'day' if scheme == 'light' else 'night'}-{width}.png", full_page=True)
            no_findings(s.page)
            s.close()


# --- small faults of the band and the groups (v25/06) --------------------------------------

BAND_WORDS = """() => {
  const end = document.getElementById('bar').getBoundingClientRect().right;
  const parts = [...document.querySelectorAll('#bar :is(h1, .crumbs, .menu, dt > [aria-hidden=true], dt:not(:has([aria-hidden=true])), dd)')].filter(el => el.checkVisibility());
  const words = parts.map(el => {
    const text = document.createRange(), line = el.getBoundingClientRect();
    text.selectNodeContents(el);
    const {left, right} = text.getBoundingClientRect();
    return {said: el.innerText, left, right, top: line.top, bottom: line.bottom};
  });
  const over = words.flatMap((one, i) => words.slice(i + 1).filter(other => one.left < other.right && other.left < one.right && one.top < other.bottom && other.top < one.bottom)
    .map(other => `${one.said} / ${other.said}`));
  return {count: words.length, wrong: [...over, ...words.filter(one => one.right > end).map(one => `${one.said} leaves the band`)]};
}"""
"""The words and figures of the band that lie over each other or leave it. How
wide one is comes from its letters, how high from its line: the letters of the
display face stand in a box that is higher."""


def check_no_figure_of_the_band_reaches_into_the_next(site: Callable[..., Site]) -> None:
    """Home's and a project's, with figures of up to four digits and a day.
    Under 900 px the sidebar is a sheet: the band is measured without it and
    behind it."""
    def many(home: dict) -> None:
        home["rail"]["counts"]["log_today"] = 1234
        home["rail"]["projects"][0].update(done=0, total=4321)
        home["waiting"]["total"] = 2345

    s = stubbed(site, threads(), base=page_world, home=many)
    page = s.page
    stub(s.context, "/api/project", lambda said: said["counts"].update(objectives_done=0, objectives_total=4321, waiting=2345, threads=1234, last_touched="2026-02-28"))
    wrong = {}
    for at in ("#/", f"#/project/{BAKERY}"):
        go(page, at)
        soon(page, lambda: "2345" in page.locator("#bar").inner_text() and "1234" in page.locator("#bar").inner_text())
        for width in (400, 700, 900, 1000, 1280, 1920):
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(50)
            fits(page, f"{at} at {width}")
            said = [page.evaluate(BAND_WORDS)]
            if width < 900:
                page.locator("#bar .menu").click()
                page.locator("#rail").wait_for()
                said.append(page.evaluate(BAND_WORDS))
                page.keyboard.press("Escape")
                page.locator("#rail").wait_for(state="hidden")
            assert all(one["count"] >= 9 for one in said), said
            wrong |= {f"{at} at {width}": one["wrong"] for one in said if one["wrong"]}
    assert not wrong, wrong


def check_a_vaults_long_name_leaves_the_band_its_width(site: Callable[..., Site]) -> None:
    """Settings names the vault among its counts: a long name goes on in the
    next line, and the page doesn't scroll sideways for it."""
    for name in ("my-vault-with-everything-in-it", "my vault with everything in it since the first year", "v" * 62):
        s = stubbed(site, threads(), base=page_world, home=lambda home, name=name: home["rail"]["account"].update(vault=name))
        go(s.page, "#/settings")
        soon(s.page, lambda s=s, name=name: name in s.page.locator("#bar dd").first.inner_text())
        for width in (400, 700, 900, 1000, 1100, 1280, 1440, 1920):
            s.page.set_viewport_size({"width": width, "height": 900})
            s.page.wait_for_timeout(50)
            fits(s.page, f"a vault's name of {len(name)} letters at {width}")
        s.close()


GROUP_NAMED = f"""() => {{
  const el = document.querySelector('#working .feature .in-group');
  return {{said: el.textContent, isCut: ({CUT})(el), lines: Math.round(el.getBoundingClientRect().height / parseFloat(getComputedStyle(el).lineHeight))}};
}}"""
"""In one go: the panel can be drawn anew between two questions, and what it held before has no size."""


def check_a_groups_name_stands_whole_in_the_panel(site: Callable[..., Site]) -> None:
    """Up to 60 characters, on a second line where one is too short, and on a
    third only where its words break badly."""
    names = {"Bread week and the winter menu": 2, "Bread week, the winter menu, and what the new oven is for us": 2, "B" * 60: 2,
             "Straightforwardnesses internationalisation straightforwardly": 3}
    assert sorted(map(len, names)) == [30, 60, 60, 60]
    cut = []
    for name, most in names.items():
        given = grouped(threads(), {"a": (name, ["thread-a"])})
        s = stubbed(site, given["threads"], grouped=given["grouped"])
        for width in (400, 560, 700, 760, 820, 900, 960, 1024, 1100, 1280, 1440, 1600, 1920):
            s.page.set_viewport_size({"width": width, "height": 900})
            s.page.wait_for_timeout(50)
            fits(s.page, name)
            no_text_over_text(s.page, f"{name} at {width}")
            named = s.page.evaluate(GROUP_NAMED)
            assert named["said"] == name and named["lines"] >= 1, named
            if named["isCut"] or named["lines"] > most:
                cut.append(f"{name} at {width}: {named['lines']} lines")
        s.close()
    assert not cut, "\n".join(cut)


def fullest_said(page: Page) -> str:
    """The thread that a folded group names, and how full the card says it is."""
    return squeeze(f"{group(page).locator('.fullest').inner_text()} {group(page).locator('.numeral').inner_text()}")


def check_a_folded_group_that_waits_names_the_thread_that_waits(site: Callable[..., Site]) -> None:
    """The fullest of them when several do, also when Home's panel shows it,
    and the fullest of all when none does."""
    said = {}
    for states, says in (({"thread-c": "waiting"}, "Weekly digest 22%"), ({"thread-c": "waiting", "thread-d": "waiting"}, "Weekly digest 22%"),
                         ({"thread-a": "waiting", "thread-c": "waiting"}, "Retry failed card payments 87%"), ({"thread-d": "working"}, "Import the old tickets 36%")):
        rows = [*threads(), row("thread-d", "Shelf labels", 0.12, "idle", turns=None, frees=None)]
        for one in rows:
            one["state"] = states.get(one["thread"], "idle")
        given = grouped(rows, {"g": ("Bread week", ["thread-b", "thread-c", "thread-d", *(["thread-a"] if "thread-a" in states else [])])})
        s = stubbed(site, given["threads"], grouped=given["grouped"])
        if fullest_said(s.page) != says:
            said[says] = fullest_said(s.page)
        s.close()
    assert not said, said


def check_back_from_one_of_the_others_leads_to_its_name_in_the_open_list(site: Callable[..., Site]) -> None:
    """With the keyboard alone, on Home and on a project's page. A thread that
    began to work meanwhile is a card by then, which takes the focus. A new
    visit begins with the list folded."""
    given = grouped(threads(), {"g": ("Bread week", ["thread-b", "thread-c"])}, {"g": 3}, ["g"])
    s = stubbed(site, given["threads"], grouped=given["grouped"])
    page, others = s.page, s.page.locator("[data-k='others g']")

    def opens_the_second() -> None:
        others.focus()
        if others.get_attribute("aria-expanded") == "false":
            page.keyboard.press("Enter")
        for _ in range(2):
            page.keyboard.press("Tab")
        assert focused(page) == "card g-more-1", focused(page)
        page.keyboard.press("Enter")
        page.wait_for_url("**/#/thread/g-more-1")
        settled(page)

    opens_the_second()
    page.go_back()
    settled(page)
    assert (others.get_attribute("aria-expanded"), focused(page)) == ("true", "card g-more-1"), (others.get_attribute("aria-expanded"), focused(page))
    opens_the_second()
    began = grouped([*threads(), row("g-more-1", "Quiet loaf 2", 0.05, turns=None, frees=None)], {"g": ("Bread week", ["thread-b", "thread-c", "g-more-1"])}, {"g": 1}, ["g"])
    s.context.unroute_all(behavior="ignoreErrors")
    stub(s.context, "/api/active", lambda said: said.update(threads=copy.deepcopy(began["threads"]), grouped=copy.deepcopy(began["grouped"]), problems=[]))
    page.go_back()
    settled(page)
    soon(page, lambda: group(page).locator(".thread-card [data-k='card g-more-1']").count() == 1)
    assert focused(page) == "card g-more-1", focused(page)
    go(page, "#/health")
    go(page, "#/")
    assert others.get_attribute("aria-expanded") == "false"
    not_found(s)
    s.close()

    s = site(baking, page_world)
    page = s.page
    go(page, f"#/project/{BAKERY}")
    folds(page).wait_for(timeout=8_000)
    if not is_unfolded(page):
        folds(page).click()
    page.locator("[data-k='others g-bread']").focus()
    for key in ("Enter", "Tab"):
        page.keyboard.press(key)
    assert focused(page) == "card thread-old", focused(page)
    page.keyboard.press("Enter")
    page.wait_for_url("**/#/thread/thread-old")
    settled(page)
    page.go_back()
    settled(page)
    assert focused(page) == "card thread-old" and group(page).get_by_role("link", name="Order the flour").count() == 1, focused(page)
