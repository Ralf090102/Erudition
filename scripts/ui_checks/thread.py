"""The thread page's checks (v17/07): the panel of how full it is, what fills it group by group, the servers' switches, compacting, the states, objectives and the story.

Run by scripts/ui_check.py, which gives every name used here."""

from __future__ import annotations

import itertools
import math
import random

from ui_check import *  # noqa: F403
from ui_checks import views
from ui_checks.home import no_text_over_text
from ui_checks.machines import DESK, LAPTOP, goes_to, two
from ui_checks.shell import ROOM, kilo, local, settled, with_room
from ui_checks.views import peek_of, peeks


def numeral(page: Page, share: str) -> Locator:
    """The panel's large share, once it reads `share`."""
    return page.locator(".thread-panel .numeral").filter(has_text=re.compile(rf"^{re.escape(share)}$"))


def thread_doc(page: Page, thread: str) -> dict:
    """What the server says of `thread` to this tab now."""
    return page.evaluate("""thread => fetch('/api/thread', {method: 'POST', body: JSON.stringify({thread}),
        headers: {'X-Erudition-Key': sessionStorage.getItem('key'), 'Content-Type': 'application/json'}}).then(answer => answer.json())""", thread)


def check_the_panel_says_how_full(site: Callable[..., Site]) -> None:
    """The share in large numerals, the tokens over where it compacts, the
    five parts of the bar in the panel's colours, then what is free and the
    hatched reserve, all apart and readable on the panel (D6, R3); axe finds
    nothing night and day at every width."""
    s = site(normal, page_world)
    for scheme in ("light", "dark"):
        page = s.beside(GARDEN)
        page.emulate_media(color_scheme=scheme)
        page.locator(KNOWN).wait_for(timeout=12_000)
        panel = page.locator(".thread-panel")
        assert panel.locator(".numeral").inner_text() == "34%" and "accent" not in (panel.locator(".numeral").get_attribute("class") or "")
        assert squeeze(panel.locator(".of").inner_text()) == "57K OF 167K ABOUT 221 TURNS LEFT COMPACTED ONCE", panel.locator(".of").inner_text()
        drawn = page.evaluate("""[...document.querySelectorAll('.thread-panel .bar > i')].map(part => [part, part.getBoundingClientRect()])
            .map(([part, box]) => [part.dataset.part, getComputedStyle(part).backgroundColor, box.left, box.right])""")
        assert [name for name, *_ in drawn] == ["conversation", "tools", "servers", "memory", "system", "free", "reserve"], drawn
        assert all(after[2] - before[3] >= 1.9 for before, after in zip(drawn, drawn[1:], strict=False)), drawn
        used = (drawn[4][3] - drawn[0][2]) / (drawn[-1][3] - drawn[0][2])
        assert abs(used - 56_500 / 200_000) < 0.02, f"{used:.0%} of the bar is filled"
        ground = luminance(style(panel, "backgroundColor"))
        lights = [luminance(color) for name, color, *_ in drawn[:5]]
        assert all(contrast(light, ground) >= 3 for light in lights), lights
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(50)
            no_findings(page)
        page.close()


def check_fullness_in_words(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    now: dict = {}
    page = s.beside(SHOP)
    page.locator(KNOWN).wait_for(timeout=12_000)
    answers(page, "/api/split", lambda said: said.update(split=None))
    answers(page, "/api/thread", lambda said: (said["context"].update(now), said.update(near=now.get("share", 0) and now["share"] >= 0.8)))
    panel = page.locator(".thread-panel")
    for change, number, words in (
        ({"tokens": 150_000, "share": 0.8982, "compactions": 2, "split": None, "groups": None}, "90%", "150K OF 167K COMPACTED TWICE"),
        ({"tokens": 182_000, "share": None, "limit": None, "window": None, "compactions": 0, "split": None, "groups": None}, "182k", "TOKENS IN USE"),
        ({"tokens": 182_000, "share": 0.4946, "limit": 368_000, "window": 1_000_000, "compactions": 3, "split": None, "groups": None}, "49%", "182K OF 368K COMPACTED 3 TIMES"),
    ):
        now.clear()
        now.update(change)
        poll(page)
        soon(page, lambda number=number: panel.locator(".numeral").inner_text() == number)
        assert squeeze(panel.locator(".of").inner_text()).startswith(words.split(" COMPACTED")[0]) and squeeze(panel.locator(".of").inner_text()).endswith(words.split(" ")[-1]), panel.locator(".of").inner_text()
        assert page.locator(".thread-panel .bar > .unknown").count() == 1 and page.locator(".thread-panel .bar > .system").count() == 0
        assert ("accent" in (panel.locator(".numeral").get_attribute("class") or "")) == (number == "90%"), number
    assert "Compacts by itself at 368k." in panel.inner_text()


def check_the_thread_refreshes_only_on_a_change(site: Callable[..., Site]) -> None:
    """With nothing changed the thread is neither drawn nor asked for; a note
    it writes is one load, or two when the note is seen before the
    transcript, and one split."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(KNOWN).wait_for(timeout=12_000)
    page.wait_for_timeout(6_000)
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url.rpartition("/")[2]))
    page.evaluate("window.drawn = 0; new MutationObserver(() => window.drawn++).observe(document.querySelector('#app'), {childList: true})")
    page.wait_for_timeout(11_000)
    assert page.evaluate("drawn") == 0 and set(asked) <= {"changes", "hello", "look"}, (page.evaluate("drawn"), asked)
    log = talk(s.vault)
    log.tool("mcp__my-notes__write_note", {"path": "01-Projects/Bakery/Prices.md", "content": "# Prices"}, "Written: 01-Projects/Bakery/Prices.md", 99_000)
    save(s.vault, log)
    page.get_by_text("Wrote Prices").wait_for(timeout=8_000)
    numeral(page, "59%").wait_for()
    page.wait_for_timeout(500)
    page.locator(KNOWN).wait_for(timeout=2 * WITHIN)
    assert asked.count("split") == 1 and asked.count("thread") <= 2 and page.locator(KNOWN).count() == 1, asked


def check_the_story(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".change").wait_for()
    rows = [squeeze(text) for text in inner_texts(page.locator("#story .story > li"))]
    for row, words in zip(rows, ("Bakery Logged: Fixed the order form → Live", "Read Bakery", "Changed Oven", "Compacted From 100% to 14%",
                                 "Read 4 notes", "The thread started"), strict=True):
        assert row.split(" ", 1)[1].startswith(words), rows
    change = page.locator(".change")
    assert change.locator("ins").count() == 1 and "# Oven" not in change.inner_text(), "the lines that stayed the same are shown"
    change.get_by_role("button", name="Show all 2 changes").click()
    assert change.locator("ins").count() == 2
    page.locator("summary", has_text="Read 4 notes").click()
    assert inner_texts(page.locator("#story details a")) == ["Beds", "Garden", "Oven", "Bakery"]
    many = [{"kind": "logged", "at": f"2026-03-{9 - i // 30:02}T10:{59 - i % 30}:00Z", "project": "Bakery", "what": f"Line {i}", "outcome": ""}
            for i in range(70)]
    answers(page, "/api/thread", lambda said: said.update(story={"events": many, "more": True, "commands": [], "commands_more": 0}))
    poll(page)
    page.get_by_text("Line 29").wait_for(timeout=8_000)
    assert page.locator("#story .story > li").count() == 30 and page.locator("#story h3").first.inner_text() == "Yesterday"
    page.get_by_role("button", name="Show more").click()
    page.get_by_role("button", name="Show more").click()
    assert page.locator("#story .story > li").count() == 70 and page.get_by_text("What happened before this isn't listed.").count() == 1


def check_the_storys_commands(site: Callable[..., Site], shots: Path) -> None:
    """Behind "Show commands", in their place by time: a command ends the
    run of reads around it (v19/04). The choice outlives a reload."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".change").wait_for()
    toggle = page.locator("#story .section-head").get_by_role("button", name=re.compile("commands"))
    assert toggle.count() == 0, "a toggle with no command to show"
    log = talk(s.vault)
    log.tool("mcp__my-notes__read_note", {"path": BAKERY}, "x", 89_000)
    log.tool("Bash", {"command": "make build\nmake test"}, "built", 89_100)
    log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x", 89_200)
    log.tool("Bash", {"command": "./open.sh --now"}, "no such oven", 89_300, error=True)
    save(s.vault, log)
    rows = page.locator("#story .story > li")

    def told() -> list[str]:
        return [squeeze(text).split(" ", 1)[1] for text in inner_texts(rows)]

    toggle.wait_for(timeout=8_000)
    closed = told()
    assert closed[0].startswith("Read 2 notes") and not [row for row in closed if "make" in row or "open.sh" in row], closed
    toggle.click()
    assert told() == ["./open.sh --now failed", "Read Oven", "make build…", "Read Bakery", *closed[1:]], told()
    times = inner_texts(page.locator("#story .story > li > .at"))
    assert times == sorted(times, reverse=True), times
    assert inner_texts(rows.locator("code")) == ["./open.sh --now", "make build…"]
    colour = "el => getComputedStyle(el).color"
    assert rows.get_by_text("failed", exact=True).evaluate(colour) == rows.locator(".at").first.evaluate(colour)
    for scheme in ("light", "dark"):
        page.emulate_media(color_scheme=scheme)
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(50)
            no_findings(page)
            fits(page, f"the commands at {width}")
            page.locator("#story").screenshot(path=shots / f"commands-{scheme}-{width}.png")
    page.reload()
    page.get_by_role("button", name="Hide commands").wait_for()
    assert rows.locator("code").count() == 2
    page.get_by_role("button", name="Hide commands").click()
    assert told() == closed and toggle.text_content() == "Show commands"
    page.reload()
    page.locator(".change").wait_for()
    assert told() == closed


def check_commands_hide_no_event(site: Callable[..., Site]) -> None:
    """The events cut to 30 are the same with the commands shown; a command
    older than the oldest of them waits for "Show more"."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".change").wait_for()
    events = [{"kind": "logged", "at": f"2026-03-{9 - i // 30:02}T10:{59 - i % 30}:00Z", "project": "Bakery", "what": f"Line {i}", "outcome": ""}
              for i in range(70)]
    ran = [{"kind": "command", "at": at, "said": said, "failed": False} for at, said in (
        ("2026-03-09T10:59:30Z", "make newest"), ("2026-03-09T10:45:30Z", "make near"), ("2026-03-09T05:00:00Z", "make older"),
        ("2026-03-01T05:00:00Z", "make oldest"))]
    story = {"events": events, "more": False, "commands": ran, "commands_more": 50}
    answers(page, "/api/thread", lambda said: said.update(story=story))
    poll(page)
    page.get_by_text("Line 29").wait_for(timeout=8_000)
    rows, codes = page.locator("#story .story > li"), page.locator("#story code")
    shown = inner_texts(rows)
    page.get_by_role("button", name="Show commands").click()
    assert [row for row in inner_texts(rows) if "make" not in row] == shown and len(shown) == 30
    assert inner_texts(codes) == ["make newest", "make near"] and page.get_by_text("earlier commands").count() == 0
    page.get_by_role("button", name="Show more").click()
    assert inner_texts(codes) == ["make newest", "make near", "make older"]
    page.get_by_role("button", name="Show more").click()
    assert inner_texts(codes) == [one["said"] for one in ran] and rows.count() == 74
    assert page.locator("#story > *").last.inner_text() == "50 earlier commands"
    page.get_by_role("button", name="Hide commands").click()
    assert page.get_by_text("earlier commands").count() == 0 and rows.count() == 70
    page.get_by_role("button", name="Show commands").click()
    story.update(events=[], commands=ran[:1], commands_more=0)
    poll(page)
    soon(page, lambda: inner_texts(codes) == ["make newest"] and rows.count() == 1)
    page.get_by_role("button", name="Hide commands").click()
    assert rows.count() == 0 and page.get_by_text("Nothing yet. Notes this thread reads or changes show here.").count() == 1


def every_look(page: Page, name: str, shots: Path) -> None:
    """The Story by day and by night, at every width."""
    for scheme in ("light", "dark"):
        page.emulate_media(color_scheme=scheme)
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(50)
            no_findings(page)
            fits(page, f"{name} at {width}")
            page.locator("#story").screenshot(path=shots / f"{name}-{scheme}-{width}.png")
    page.emulate_media(color_scheme="light")


def check_the_story_names_the_files_a_command_read(site: Callable[..., Site], shots: Path) -> None:
    """A note of the vault keeps its link. A file outside it has its folder
    beside it and no link. One that was only searched says so, and a run
    counts both kinds (v21/04)."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".change").wait_for()
    before = [squeeze(text) for text in inner_texts(page.locator("#story .story > li"))]
    long = "specs/v2/tickets/a-ticket-with-a-rather-long-name/" + "words-without-a-space-" * 3 + ".md"
    log, repo = talk(s.vault), s.vault.parent / "code/Shop-Site"
    for commands, line in ((["cat README.md"], "One"), (["grep -n oven specs/v2/plan.md"], "Two"), ([f"head -5 '{s.vault / OVEN}'"], "Three"),
                           (["cat specs/v2/plan.md", "cat specs/v2/plan.md", "grep x specs/v2/plan.md", "rg x specs/v2/notes.md",
                             f"cat '{s.vault / OVEN}'", f"cat '{long}'"], "Four"),
                           ([f"grep x '{s.vault / OVEN}'", f"grep x '{s.vault / BAKERY}'"], "Five"),
                           ([f"cat '{s.vault / OVEN}'", f"cat '{s.vault / BAKERY}'", f"grep x '{s.vault / BEDS}'"], "Six")):
        for command in commands:
            log.tool("Bash", {"command": command}, "text", 89_000)
        log.tool("mcp__my-notes__append_log_line", {"project": "Bakery", "what": line, "outcome": ""}, "Logged to x", 89_000)
    log.tool("Grep", {"pattern": "x", "path": str(repo / "docs/prices.md")}, "3", 89_100)
    save(s.vault, log)
    page.locator("#story li", has_text="prices.md").wait_for(timeout=8_000)
    rows = page.locator("#story .story > li")
    told = [squeeze(text) for text in inner_texts(rows)]
    assert told[-len(before):] == before, "the rows of before say something else"
    new = [row.split(" ", 1)[1] for row in told[:-len(before)] if "Logged" not in row]
    assert new == ["Searched prices.md \u00b7 docs", "Read 2 notes, searched 1", "Searched 2 notes", "Read 3 files, searched 1", "Read Oven",
                   "Searched plan.md \u00b7 specs/v2", "Read README.md \u00b7 Shop-Site"], new
    for file, folder in (("README.md", "Shop-Site"), ("prices.md", "docs")):
        row = page.locator("#story .story > li", has_text=file)
        assert row.get_by_role("link").count() == 0, f"{file} has a link"
        assert style(row.get_by_text(folder), "color") == style(row.locator(".at"), "color") != style(row.locator("p"), "color")
    page.locator("summary", has_text="Read 3 files, searched 1").click()
    run = page.locator("#story details[open]")
    assert [squeeze(text) for text in inner_texts(run.locator("li"))] == [
        long.rpartition("/")[2] + " \u00b7 \u2026/tickets/a-ticket-with-a-rather-long-name", "Oven",
        "notes.md \u00b7 specs/v2 \u00b7 searched", "plan.md \u00b7 specs/v2"], inner_texts(run.locator("li"))
    assert inner_texts(run.get_by_role("link")) == ["Oven"]
    every_look(page, "reads", shots)
    peeks(page, run.get_by_role("link", name="Oven"), "Oven", "It stays hot for an hour.")


LEFT_TO_RIGHT = """line => {
  const walk = document.createTreeWalker(line, NodeFilter.SHOW_TEXT), range = document.createRange(), lefts = [];
  while (walk.nextNode()) { range.selectNodeContents(walk.currentNode); lefts.push(range.getBoundingClientRect().left); }
  return lefts.every((left, at) => !at || left > lefts[at - 1]);
}"""


def check_a_name_turns_nothing_around_it(site: Callable[..., Site], shots: Path) -> None:
    """A name written from right to left, or with a mark that turns what
    follows it, stands for itself in a row of the Story: its folder and the
    words after it stay behind it, in their own direction (v21/04)."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.set_viewport_size({"width": 1280, "height": 900})
    page.locator(".change").wait_for()
    turned, hebrew = "\u202e", "\u05d2\u05df"
    names = [("read", f"/x/{turned}plan.md", {"folder": "specs/v2"}), ("logged", "", {"project": "Bakery", "what": f"{turned}One", "outcome": "Live"}),
             ("read", f"/x/{hebrew}.md", {"folder": f"{turned}{hebrew}/2026"}), ("read", f"/x/{turned}b.md", {"folder": f"{turned}specs", "searched": True}),
             ("read", f"{turned}Oven.md", {"searched": True}), ("read", "Beds.md", {}),
             ("setting", "", {"item_kind": "skill", "item": f"{turned}tidy", "state": "name-only"})]
    events = [{"kind": kind, "at": f"2026-03-09T10:{59 - n}:00Z", "path": path, **more} for n, (kind, path, more) in enumerate(names)]
    ran = [{"kind": "command", "at": "2026-03-09T10:20:00Z", "said": f"./{turned}open.sh", "failed": True}]
    answers(page, "/api/thread", lambda said: said.update(story={"events": events, "more": False, "commands": ran, "commands_more": 0, "routine": 0}))
    page.locator("#story li", has_text="plan.md").wait_for(timeout=8_000)
    page.get_by_role("button", name="Show commands").click()
    page.locator("#story summary").click()
    page.locator("#story").screenshot(path=shots / "names-that-turn.png")
    lines = page.locator("#story .story p, #story details li")
    assert lines.count() == 9, inner_texts(lines)
    turned_around = lines.evaluate_all(f"lines => lines.filter(line => !({LEFT_TO_RIGHT})(line)).map(line => line.innerText)")
    assert turned_around == [], turned_around


def check_the_routine_commands(site: Callable[..., Site], shots: Path) -> None:
    """A button at the end of the open list says how many there are and
    brings them, muted, to their places by time. It says so while it asks and
    when it can't, and then asks again by itself too. A closed list never
    asks; both choices outlive a reload (v21/04)."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".change").wait_for()
    asked, held = [], []
    page.on("request", lambda request: asked.append(1) if request.url.endswith("/api/routine") else None)
    page.route("**/api/routine", held.append)
    log = talk(s.vault)
    for command, failed in (("ls -la", False), ("make build", False), ("grep x menu.py", True), ("cat menu.py | head", False), ("./open.sh", True)):
        log.tool("Bash", {"command": command}, "Exit code 1" if failed else "ok", 89_000, error=failed)
    save(s.vault, log)
    rows = page.locator("#story .story > li")
    toggle = page.locator("#story .section-head").get_by_role("button", name=re.compile("commands"))
    routine, last = page.locator("#story").get_by_role("button", name=re.compile("routine command")), page.locator("#story > *").last
    aloud = page.locator("#story .routine [role=status]")

    def told() -> list[str]:
        return [squeeze(text).split(" ", 1)[1] for text in inner_texts(rows)]

    toggle.wait_for(timeout=8_000)
    closed = told()
    assert routine.count() == 0 and "routine" not in page.locator("#story").inner_text()
    toggle.click()
    assert told() == ["./open.sh failed", "make build", *closed]
    assert inner_texts(routine) == ["3 routine commands"] and "3 routine commands" in last.inner_text() and not asked
    assert routine.get_attribute("aria-expanded") == "false" and inner_texts(aloud) == [""], "nothing to announce yet, and no place to do it"

    routine.focus()
    page.keyboard.press("Enter")
    soon(page, lambda: inner_texts(aloud) == ["Loading"])
    assert routine.get_attribute("aria-expanded") == "true"
    assert told() == ["./open.sh failed", "make build", *closed] and inner_texts(routine) == ["Hide routine commands"]
    page.locator("#story").screenshot(path=shots / "routine-loading.png")
    failure = {"status": 500, "json": {"error": "Something went wrong"}}
    held.pop().fulfill(**failure)
    page.unroute("**/api/routine")
    page.route("**/api/routine", lambda route: route.fulfill(**failure))
    page.get_by_text("The routine commands couldn't be loaded.").wait_for()
    assert "Something went wrong" in aloud.inner_text() and inner_texts(routine) == ["Hide routine commands"] and "Loading" not in last.inner_text()
    every_look(page, "routine-failed", shots)
    page.unroute("**/api/routine")
    page.route("**/api/routine", held.append)
    page.locator("#story").get_by_role("button", name="Try again").click()
    soon(page, lambda: len(held) == 1 and inner_texts(aloud) == ["Loading"])
    s.trouble[:] = [text for text in s.trouble if "500" not in text]
    held.pop().continue_()
    page.unroute("**/api/routine")
    whole = ["./open.sh failed", "cat menu.py | head", "grep x menu.py", "make build", "ls -la", *closed]
    soon(page, lambda: told() == whole)
    times = inner_texts(rows.locator("> .at"))
    assert times == sorted(times, reverse=True), times
    assert page.get_by_text("couldn't be loaded").count() == 0 and inner_texts(routine) == ["Hide routine commands"]
    muted, plain = style(rows.first.locator(".at"), "color"), style(rows.first.locator("code"), "color")
    assert [style(rows.nth(n).locator("code"), "color") for n in range(5)] == [plain, muted, muted, plain, muted] and muted != plain
    every_look(page, "routine", shots)

    page.route("**/api/routine", held.append)
    log.tool("Bash", {"command": "wc -l menu.py"}, "ok", 89_100)
    save(s.vault, log)
    soon(page, lambda: held)
    page.get_by_role("button", name="Show all 2 changes").click()
    page.get_by_role("button", name="Show less").click()
    assert told() == whole and inner_texts(aloud) == [""], "the page says what it does by itself"
    held.pop().fulfill(status=500, json={"error": "Something went wrong"})
    page.get_by_text("The routine commands couldn't be loaded.").wait_for()
    s.trouble[:] = [text for text in s.trouble if "500" not in text]
    page.locator("#story").get_by_role("button", name="Try again").click()
    soon(page, lambda: inner_texts(aloud) == ["Loading"])
    assert told() == whole and routine.get_attribute("aria-expanded") == "true", "the older list left while a newer one is asked for"
    page.locator("#story").screenshot(path=shots / "routine-loading-again.png")
    held.pop().continue_()
    page.unroute("**/api/routine")
    soon(page, lambda: told() == ["wc -l menu.py", *whole] and inner_texts(aloud) == [""])
    page.reload()
    page.locator(".change").wait_for()
    soon(page, lambda: told() == ["wc -l menu.py", *whole])
    routine.focus()
    page.keyboard.press("Enter")
    assert told() == ["./open.sh failed", "make build", *closed] and inner_texts(routine) == ["4 routine commands"]
    assert page.evaluate("document.activeElement.textContent") == "4 routine commands"
    routine.click()
    page.get_by_role("button", name="Hide commands").click()
    asked.clear()
    assert told() == closed and routine.count() == 0
    log.tool("Bash", {"command": "pwd"}, "ok", 89_200)
    save(s.vault, log)
    page.reload()
    page.locator(".change").wait_for()
    assert told() == closed and toggle.text_content() == "Show commands" and not asked
    toggle.click()
    soon(page, lambda: told() == ["pwd", "wc -l menu.py", *whole])


def check_a_story_of_only_routine_commands_or_only_reads(site: Callable[..., Site], shots: Path) -> None:
    """Routine commands alone give the way to them, with or without an event.
    Those cut off are counted, and one older than the oldest event shown
    waits with it. A thread of reads has no such button (v21/04)."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".change").wait_for()
    events = [{"kind": "logged", "at": f"2026-03-{9 - i // 30:02}T10:{59 - i % 30}:00Z", "project": "Bakery", "what": f"Line {i}", "outcome": ""}
              for i in range(40)]
    ran = [{"kind": "command", "at": at, "said": said, "failed": False, "routine": True} for at, said in (
        ("2026-03-09T10:45:30Z", "ls near"), ("2026-03-01T05:00:00Z", "ls old"))]
    story = {"events": events, "more": False, "commands": [], "commands_more": 0, "routine": 1}
    answers(page, "/api/thread", lambda said: said.update(story={**story}))
    answers(page, "/api/routine", lambda said: said.update(commands=ran, more=300))
    poll(page)
    page.get_by_text("Line 29").wait_for(timeout=8_000)
    rows, codes = page.locator("#story .story > li"), page.locator("#story code")
    page.get_by_role("button", name="Show commands").click()
    assert rows.count() == 30 and page.get_by_role("button", name="1 routine command", exact=True).count() == 1
    page.get_by_role("button", name="1 routine command").click()
    soon(page, lambda: inner_texts(codes) == ["ls near"])
    assert page.get_by_text("earlier routine commands").count() == 0
    page.get_by_role("button", name="Show more").click()
    assert inner_texts(codes) == ["ls near", "ls old"] and page.get_by_text("300 earlier routine commands").count() == 1
    story.update(events=[], routine=302)
    poll(page)
    soon(page, lambda: rows.count() == 2)
    page.get_by_role("button", name="Hide routine commands").click()
    assert page.get_by_role("button", name="302 routine commands").count() == 1 and rows.count() == 0
    assert page.get_by_text("Nothing yet. Notes this thread reads or changes show here.").count() == 1
    every_look(page, "only-routine", shots)
    story.update(events=[{"kind": "read", "at": "2026-03-09T10:45:30Z", "path": "/x/specs/plan.md", "folder": "specs"}], routine=0)
    poll(page)
    page.locator("#story li", has_text="Read plan.md").wait_for(timeout=8_000)
    assert page.locator("#story").get_by_role("button").count() == 0 and squeeze(page.locator("#story").inner_text()).endswith("Read plan.md \u00b7 specs")
    every_look(page, "only-reads", shots)


def check_what_a_summary_does_not_name(site: Callable[..., Site], shots: Path) -> None:
    """A compaction says how many notes and files its summary doesn't name,
    once there is a summary and when there are any. The line opens on them,
    the largest first, each as the Story names it with its tokens at the right
    edge, whose unit a screen reader hears at each and a line below says.
    They are asked for when it is opened, and again while it stands open
    and the thread goes on (v21/13), or by itself after the server failed."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".change").wait_for()
    asked, held = [], []
    page.on("request", lambda request: asked.append(1) if request.url.endswith("/api/unnamed") else None)
    page.route("**/api/unnamed", held.append)
    log, repo = talk(s.vault), s.vault.parent / "code/Shop-Site"
    long = "specs/v2/tickets/a-ticket-with-a-rather-long-name/" + "words-without-a-space-" * 3 + ".md"
    for file, chars in (("menu.py", 8_000), (long, 2_000), ("specs/v2/plan.md", 400), ("README.md", 800)):
        log.tool("Read", {"file_path": str(repo / file)}, "x" * chars, 89_000)
    log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 48_000, 89_000)
    log.compaction(160_000, 20_000)
    save(s.vault, log)
    compactions = page.locator("#story .story > li", has_text="Compacted")
    line = page.locator("#story summary", has_text="named in the summary")
    compactions.nth(1).wait_for(timeout=8_000)
    assert line.count() == 0, "a summary that hasn't come"
    log.add("user", isCompactSummary=True, message={"role": "user", "content": "The plan is good. README.md says how."})
    save(s.vault, log)
    line.wait_for(timeout=8_000)
    assert inner_texts(line) == ["5 notes and files aren't named in the summary"] and "summary" not in compactions.last.inner_text()
    assert not asked

    rows, aloud = page.locator("#story .unnamed li"), page.locator("#story .unnamed [role=status]")
    line.focus()
    page.keyboard.press("Enter")
    soon(page, lambda: len(held) == 1 and inner_texts(aloud) == ["Loading"])
    page.locator("#story").screenshot(path=shots / "unnamed-loading.png")
    failure = {"status": 500, "json": {"error": "Something went wrong"}}
    held.pop().fulfill(**failure)
    page.unroute("**/api/unnamed")
    page.route("**/api/unnamed", lambda route: route.fulfill(**failure))
    page.get_by_text("The list couldn't be loaded.").wait_for()
    assert "Something went wrong" in aloud.inner_text() and rows.count() == 0 and focused(page) == line.get_attribute("data-k")
    every_look(page, "unnamed-failed", shots)
    page.unroute("**/api/unnamed")
    page.route("**/api/unnamed", held.append)
    page.locator("#story .unnamed").get_by_role("button", name="Try again").click()
    soon(page, lambda: len(held) == 1 and inner_texts(aloud) == ["Loading"])
    s.trouble[:] = [text for text in s.trouble if "500" not in text]
    asked.clear()
    held.pop().continue_()
    page.unroute("**/api/unnamed")
    whole = ["Oven 12k tokens \u2248", "Bakery 6k tokens \u2248", "menu.py \u00b7 Shop-Site 2k tokens \u2248",
             long.rpartition("/")[2] + " \u00b7 \u2026/tickets/a-ticket-with-a-rather-long-name 500 tokens \u2248", "plan.md \u00b7 specs/v2 100 tokens \u2248"]
    soon(page, lambda: [squeeze(text) for text in inner_texts(rows)] == whole)
    assert inner_texts(aloud) == [""]
    key = page.locator("#story .unnamed p", has_text="In tokens. \u2248: Erudition's estimate.")
    assert key.is_visible() and rows.locator(".mark").first.get_attribute("title") == "Erudition's estimate"
    assert inner_texts(rows.get_by_role("link")) == ["Oven", "Bakery"]
    row = rows.filter(has_text="menu.py")
    muted, plain = style(page.locator("#story .story .at").first, "color"), style(row, "color")
    assert muted != plain and [style(row.get_by_text(text), "color") for text in ("Shop-Site", "2k", "\u2248")] == [muted, plain, muted]
    ends = page.locator("#story .unnamed, #story .unnamed .line, #story .unnamed .mark")
    right = "all => all.map(one => Math.round(one.getBoundingClientRect().right))"
    assert ends.count() == 11 and len(set(ends.evaluate_all(right))) == 1, ends.evaluate_all(right)
    every_look(page, "unnamed", shots)
    peeks(page, rows.get_by_role("link", name="Oven"), "Oven", "It stays hot for an hour.")
    page.wait_for_timeout(6_000)
    assert not asked, "asked again for a thread that stands still"

    log.tool("Read", {"file_path": str(repo / "menu.py")}, "x", 90_000)
    save(s.vault, log)
    page.get_by_text("read again since").wait_for(timeout=8_000)
    assert squeeze(rows.nth(2).inner_text()) == "menu.py \u00b7 Shop-Site \u00b7 read again since 2k tokens \u2248" and page.get_by_text("read again since").count() == 1
    assert style(page.get_by_text("read again since"), "color") == muted and len(asked) == 1
    every_look(page, "unnamed-again", shots)
    line.click()
    log.tool("Read", {"file_path": str(repo / "README.md")}, "x", 90_100)
    save(s.vault, log)
    page.locator("#story li", has_text="Read README.md").wait_for(timeout=8_000)
    assert len(asked) == 1 and page.locator("#story details[open]").count() == 0, "a closed list was asked for"

    said = {"unnamed": 1}
    answers(page, "/api/thread", lambda document: [event.update(said) for event in document["story"]["events"] if "unnamed" in event])
    answers(page, "/api/unnamed", lambda answer: answer.update(items=answer["items"][:1], more=7))
    poll(page)
    page.get_by_text("1 note or file isn't named in the summary", exact=True).wait_for(timeout=8_000)
    line.click()
    page.get_by_text("7 more not listed").wait_for()
    assert ends.count() == 3 and len(set(ends.evaluate_all(right))) == 1, "a list of short names stands apart from the edge"
    page.locator("#story").screenshot(path=shots / "unnamed-more.png")
    said["unnamed"] = 0
    poll(page)
    line.wait_for(state="detached", timeout=8_000)
    assert compactions.count() == 2


def check_a_daily_that_cant_be_read_is_told_beside_a_thread(site: Callable[..., Site], shots: Path) -> None:
    """Its item is no draft: the page drew it as one and broke. What was
    typed for a draft isn't called gone while nobody can say so."""
    s = site(shop, page_world)
    for at in ("", "#/", "#/waiting", "#/project/01-Projects/Bakery/Bakery.md"):
        page = s.beside("thread-shop")
        answers(page, "/api/project", lambda answer: answer["waiting"].update(items=[item for item in answer["waiting"]["items"] if item["kind"] == "draft"]))
        go(page, at) if at else None
        page.locator("[data-k^='edit d']").first.click()
        page.get_by_label("What happened").fill("Typed for it")
        page.get_by_label("What happened").blur()
        errors: list[str] = []
        page.on("pageerror", lambda error, errors=errors: errors.append(str(error)))
        unread = {"kind": "error", "title": "Couldn't read a Daily note that may hold drafts", "detail": "Another program holds it.", "account": "", "note": None}
        answers(page, "/api/thread", lambda answer, unread=unread: answer.update(drafts=[unread]))
        answers(page, "/api/home", lambda answer, unread=unread: [
            answer[part].update(items=[item for item in answer[part]["items"] if item["kind"] != "draft"] + [unread]) for part in ("needs_you", "waiting")])
        answers(page, "/api/project", lambda answer, unread=unread: answer["waiting"].update(items=[unread]))
        poll(page)
        page.get_by_text("Couldn't read a Daily note that may hold drafts").first.wait_for(timeout=8_000)
        assert page.get_by_label("What happened").input_value() == "Typed for it"
        assert not page.get_by_text("This is gone").count() and not errors, errors
        page.screenshot(path=shots / f"unread-daily-{len(at)}.png")
        close_tab(page)


def stays_unknown(page: Page) -> None:
    """No server tells of such a thread, and that isn't the news that it is gone."""
    for _ in range(3):
        with page.expect_response("**/api/changes"):
            page.clock.fast_forward(1_000)
        settled(page)
    assert page.get_by_text("Erudition doesn't know what runs in this thread.").count() == 1
    assert page.get_by_text("couldn't be loaded").count() == 0


def check_a_thread_without_a_story_says_why(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside("thread-nobody")
    page.get_by_text("Erudition doesn't know what runs in this thread.").wait_for()
    assert page.locator("#needs").count() == 1, "the drafts are known all the same"
    stays_unknown(page)
    assert page.locator("#needs").count() == 1
    threadpage.bind(s.vault, "thread-new", str(s.vault.parent / "home/.claude/projects/-code/44444444-2222-4333-8444-555555555555.jsonl"))
    new = s.beside("thread-new")
    new.get_by_text("This thread has just started.").wait_for()
    go(s.page, "#/thread")
    s.page.get_by_text("This tab was opened without a thread.").wait_for()
    answers(page, "/api/thread", lambda said: said.update(problems=[{"part": "story", "message": "disk full"}]))
    page.clock.fast_forward(10_000)
    page.get_by_text("The story couldn't be read. disk full").wait_for(timeout=4_000)


def check_objectives_tick_and_undo(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".objective").first.wait_for()
    assert inner_texts(page.locator(".objective label:visible")) == ["Holiday menu page", "Ask for prices", "Flour"]
    objective(page, "Holiday menu").get_by_role("checkbox").check()
    page.locator(".toast", has_text="Ticked.").wait_for()
    assert f"- [x] Holiday menu page ✅ {ui_world.NOW.date().isoformat()}" in note_of(s)
    page.get_by_role("button", name="Undo").click()
    soon(page, lambda: "- [ ] Holiday menu page\n" in note_of(s) and not objective(page, "Holiday menu").get_by_role("checkbox").is_checked())
    page.get_by_role("link", name="Open project").click()
    title(page, "Bakery")
    assert page.url.endswith(f"#/project/{BAKERY}"), page.url
    objective(page, "Order form").wait_for()
    assert inner_texts(page.locator(".objective label")) == ["Holiday menu page", "Ask for prices", "Flour", "Photos of the cakes", "A second oven", "Order form"]
    assert page.get_by_role("heading", name="Objectives").count() == 1 and page.get_by_text("Holiday menu page").count() == 1
    objective(page, "Order form").get_by_role("checkbox").uncheck()
    page.get_by_text("Unticked.").wait_for()
    assert "- [ ] Order form\n" in note_of(s)


def check_objectives_are_added_reworded_and_moved(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("Ask the baker")
    page.keyboard.press("Enter")
    objective(page, "Ask the baker").wait_for()
    assert note_of(s).index("Ask the baker") < note_of(s).index("### Later")
    objective(page, "Ask the baker").get_by_role("button", name="Change").click()
    page.get_by_role("button", name="Reword").click()
    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.type("Ask both bakers")
    page.keyboard.press("Enter")
    page.get_by_text("Reworded.").wait_for()
    objective(page, "Ask both bakers").get_by_role("button", name="Change").click()
    page.get_by_role("button", name="Move to Later").click()
    page.get_by_text("Moved to Later.").wait_for()
    assert note_of(s).index("Ask both bakers") > note_of(s).index("### Later")
    page.locator(".toast", has_text="Moved").get_by_role("button", name="Undo").click()
    soon(page, lambda: note_of(s).index("Ask both bakers") < note_of(s).index("### Later"))


def check_a_changed_objective_is_shown_not_overwritten(site: Callable[..., Site]) -> None:
    """The polling is held, so the page still shows the old line when the
    person acts on it."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".objective").first.wait_for()
    page.route("**/api/thread", lambda route: None)
    objective(page, "Holiday menu").get_by_role("button", name="Change").click()
    page.get_by_role("button", name="Reword").click()
    page.keyboard.press("End")
    page.keyboard.type(" soon")
    write_objectives(s.vault, "Holiday menu page", "Winter menu page")
    page.keyboard.press("Enter")
    page.get_by_text("This changed meanwhile.").wait_for()
    assert objective(page, "Winter menu page").count() == 1 and "soon" not in note_of(s)
    assert page.get_by_label("Objective", exact=True).input_value() == "Holiday menu page soon", "what was typed is lost"
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    assert "soon" not in note_of(s), "a second Enter wrote it over another line"
    page.get_by_role("button", name="Cancel").or_(page.get_by_role("button", name="Close")).click()
    write_objectives(s.vault, "Winter menu page", "Summer menu page")
    objective(page, "Winter menu page").get_by_role("checkbox").click()
    page.get_by_text("This changed meanwhile.").wait_for()
    assert not objective(page, "Summer menu page").get_by_role("checkbox").is_checked() and "- [ ] Summer menu page" in note_of(s)


def check_a_server_that_stops_mid_edit_loses_no_text(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("Write this down")
    s.process.kill()
    s.process.wait(10)
    page.keyboard.press("Enter")
    page.get_by_text("Not saved: Erudition doesn't answer.").wait_for()
    assert page.get_by_label("New objective").input_value() == "Write this down"
    assert "comes back by itself." in page.locator("#gone").inner_text()
    s.trouble[:] = [text for text in s.trouble if not re.search("ERR_(CONNECTION|EMPTY)_", text)]


def check_a_reword_never_lands_on_another_objective(site: Callable[..., Site]) -> None:
    s, page = working(site)
    reword(page, "First", "First, in my words")
    write_objectives(s.vault, "- [ ] First\n", "")
    for _ in range(2):
        page.keyboard.press("Enter")
        page.get_by_text("This changed meanwhile.").wait_for()
        page.wait_for_timeout(300)
    assert "- [ ] Second\n- [ ] Third\n" in note_of(s) and "my words" not in note_of(s)
    assert page.get_by_label("Objective", exact=True).input_value() == "First, in my words"
    page.get_by_role("button", name="Add as a new objective").click()
    objective(page, "First, in my words").wait_for()
    assert "- [ ] Second\n- [ ] Third\n" in note_of(s) and "- [ ] First, in my words\n" in note_of(s) and page.locator(".edit").count() == 0


def check_an_open_reword_follows_its_objective(site: Callable[..., Site]) -> None:
    """A line above it, then a tick of it by the agent."""
    s, page = working(site)
    reword(page, "First", "First, in my words")
    page.get_by_role("button", name="Cancel").focus()
    drawn_after(page, lambda: write_objectives(s.vault, "- [ ] First\n", "- [ ] Zero\n- [x] First ✅ 2026-03-10\n"))
    assert objective(page, "Zero").count() == 1 and objective(page, "Zero").locator("form").count() == 0
    assert page.locator(".objective", has=page.locator("form")).locator("label").inner_text() == "First"
    page.get_by_role("button", name="Save").click()
    page.get_by_text("Reworded.").wait_for()
    assert "- [ ] Zero\n- [x] First, in my words ✅ 2026-03-10\n- [ ] Second" in note_of(s)


def check_a_reword_that_was_only_opened_leaves_nothing_of_a_note_that_is_gone(site: Callable[..., Site]) -> None:
    """Nothing was typed, so there is nothing to copy: the note's own line
    isn't shown once the note is gone, or no longer the viewer's to read."""
    s, page = working(site)
    page.get_by_role("button", name="Change: First").click()
    page.get_by_role("button", name="Reword").click()
    page.get_by_role("button", name="Cancel").focus()
    drawn_after(page, (s.vault / BAKERY).unlink)
    objective(page, "Third").wait_for(state="hidden")
    assert page.get_by_text("This is gone.").count() == 0 and page.locator(".edit").count() == 0


def check_a_reword_that_was_only_opened_goes_with_its_line(site: Callable[..., Site]) -> None:
    """The note stands, the line is gone: nothing was typed, so nothing is
    offered as lost. What was typed is, and so is the answer to a "Save"."""
    s, page = working(site)
    changed = page.get_by_text("This changed meanwhile.")
    page.get_by_role("button", name="Change: First").click()
    page.get_by_role("button", name="Reword").click()
    page.get_by_role("button", name="Cancel").focus()
    drawn_after(page, lambda: write_objectives(s.vault, "- [ ] First\n", ""))
    objective(page, "First").wait_for(state="hidden")
    assert changed.count() == 0 and page.locator(".edit").count() == 0
    reword(page, "Second", "Second, in my words")
    page.get_by_role("button", name="Cancel").focus()
    drawn_after(page, lambda: write_objectives(s.vault, "- [ ] Second\n", ""))
    changed.wait_for()
    assert page.get_by_label("Objective", exact=True).input_value() == "Second, in my words"
    page.get_by_role("button", name="Close").click()
    page.get_by_role("button", name="Change: Third").click()
    page.get_by_role("button", name="Reword").click()
    write_objectives(s.vault, "- [ ] Third\n", "- [ ] Fourth\n")
    page.keyboard.press("Enter")
    changed.wait_for()
    assert "- [ ] Fourth\n" in note_of(s) and "Third" not in note_of(s)


def check_typed_text_outlives_its_draft(site: Callable[..., Site]) -> None:
    s, page = working(site)
    page.locator("#needs").get_by_role("button", name="Edit").nth(1).click()
    page.keyboard.press("End")
    page.keyboard.type(", in my words")
    typed = page.get_by_label("What happened").input_value()
    day = s.vault / MARCH_10
    fresh = "".join(f"- [[Bakery]] New draft {i} (auto:session) ^n{i}\n" for i in range(4))
    page.locator("#needs").get_by_role("button", name="Cancel").focus()
    drawn_after(page, lambda: day.write_text(day.read_text(encoding="utf-8").replace("## Log (pending)\n", f"## Log (pending)\n{fresh}"), encoding="utf-8"))
    assert page.locator("#needs .item").count() == 4 and page.get_by_role("button", name="Show all (6)").count() == 1
    assert page.get_by_label("What happened").input_value() == typed, "cut off by the drafts above it"
    interface = load_interface(s.vault, load_manifest(s.vault))
    drawn_after(page, lambda: pending.resolve_pending(s.vault, interface, ["d1", "d2"], today=ui_world.NOW.date()))
    page.get_by_text("This is gone. Your text is still here to copy.").wait_for()
    assert page.get_by_label("What happened").input_value() == typed and page.get_by_role("button", name="Save and approve").count() == 0
    go(page, "#/")
    assert page.get_by_label("What happened").input_value() == typed
    page.locator("#needs").get_by_role("button", name="Close").click()
    assert page.locator(".edit").count() == 0


def check_a_save_leaves_newer_text_open(site: Callable[..., Site]) -> None:
    """Typed while the save was on its way, or in another editor."""
    s, page = working(site)
    held: list[Route] = []
    page.route("**/api/objectives", held.append)
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("One")
    page.keyboard.press("Enter")
    page.keyboard.type(" and more")
    soon(page, lambda: bool(held))
    held[0].continue_()
    page.unroute("**/api/objectives")
    objective(page, "One").wait_for()
    assert page.get_by_label("New objective").input_value() == "One and more" and "- [ ] One\n" in note_of(s)
    page.get_by_role("button", name="Cancel").click()
    objective(page, "Second").get_by_role("checkbox").check()
    page.locator(".toast", has_text="Ticked.").wait_for()
    reword(page, "First", "First, in my words")
    page.locator(".toast", has_text="Ticked.").get_by_role("button", name="Undo").click()
    soon(page, lambda: "- [ ] Second\n" in note_of(s))
    page.wait_for_timeout(200)
    assert page.get_by_label("Objective", exact=True).input_value() == "First, in my words"
    page.get_by_role("button", name="Cancel").click()

    go(page, "#/memories")
    memory(page, "Garden tools").locator("summary").click()
    page.get_by_role("button", name="Edit").click()
    page.route("**/api/memories/change", held.append)
    head = "---\nname: Garden tools\ndescription: Where they are.\n---\n\n"
    page.locator("textarea").fill(f"{head}Saved words\n")
    page.get_by_role("button", name="Save").click()
    page.locator("textarea").fill(f"{head}Newer words\n")
    soon(page, lambda: len(held) == 2)
    held[1].continue_()
    page.unroute("**/api/memories/change")
    page.get_by_text("Saved.").wait_for()
    assert page.locator("textarea").input_value() == f"{head}Newer words\n"
    page.get_by_role("button", name="Save").click()
    page.locator(".edit").wait_for(state="detached")
    page.locator(".lines", has_text="Newer words").wait_for()


def check_several_editors_stay_open_and_escape_asks(site: Callable[..., Site]) -> None:
    s, page = working(site)
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("A new one")
    reword(page, "First", "First, in my words")
    assert page.get_by_label("New objective").input_value() == "A new one"
    page.keyboard.press("Escape")
    assert page.get_by_text("Drop what you typed?").count() == 1 and focused(page).startswith("keep")
    page.keyboard.press("Enter")
    assert page.get_by_label("Objective", exact=True).input_value() == "First, in my words"
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Drop it").click()
    assert page.locator(".edit").count() == 1 and "First\n" in note_of(s)
    assert focused(page).startswith("menu") and focused(page).endswith("First")
    page.get_by_role("button", name="Change: First").click()
    page.get_by_role("button", name="Reword").click()
    page.keyboard.press("Escape")
    assert page.locator(".edit").count() == 1, "an untouched text asks nothing"
    go(page, "#/memories")
    for at in (0, 1):
        page.locator(".memory summary").nth(at).click()
        page.locator(".memory").nth(at).get_by_role("button", name="Edit").click()
        page.locator("textarea").nth(at).fill(f"Mine {at}")
    assert [area.input_value() for area in page.locator("textarea").all()] == ["Mine 0", "Mine 1"]
    assert not s.trouble
    page.evaluate("setTimeout(() => location.reload())")
    soon(page, lambda: s.trouble == ["a dialog opened"])
    assert page.locator("textarea").first.input_value() == "Mine 0"
    s.trouble.clear()


def check_news_waits_for_the_person(site: Callable[..., Site]) -> None:
    """Selected text, a button held down, a field with its own undo and its
    caret, and a word an input method composes: all while the agent works."""
    s, page = working(site)
    log = agent(s, 89_000)
    numeral(page, "53%").wait_for()
    page.evaluate("getSelection().selectAllChildren(document.querySelector('.decided'))")
    chosen = page.evaluate("String(getSelection())")
    drawn_after(page, lambda: agent(s, 95_000, log=log))
    assert chosen and page.evaluate("String(getSelection())") == chosen
    page.evaluate("getSelection().removeAllRanges()")
    numeral(page, "57%").wait_for(timeout=1_000)

    closed = page.locator("#fills .groups > li:has(> .line .twisty[aria-expanded=false])").first.get_attribute("data-group")
    twisty = page.locator(f"#fills .groups > li[data-group={closed}] > .line .twisty")
    box = twisty.bounding_box()
    assert box and twisty.get_attribute("aria-expanded") == "false"
    page.mouse.move(box["x"] + 5, box["y"] + 5)
    page.mouse.down()
    drawn_after(page, lambda: agent(s, 100_000, log=log))
    page.mouse.up()
    soon(page, lambda: twisty.get_attribute("aria-expanded") == "true")
    numeral(page, "60%").wait_for(timeout=1_000)

    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("abc")
    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.press("Backspace")
    drawn_after(page, lambda: agent(s, 107_000, log=log))
    page.keyboard.press("ControlOrMeta+z")
    field = page.get_by_label("New objective")
    assert field.input_value() == "abc", "the redraw took the field's own undo"
    page.keyboard.press("ControlOrMeta+a")
    ime = page.context.new_cdp_session(page)
    ime.send("Input.imeSetComposition", {"selectionStart": 3, "selectionEnd": 3, "text": "かなか"})
    drawn_after(page, lambda: agent(s, 115_000, log=log))
    page.evaluate("import('/state.js').then(state => state.draw())")
    ime.send("Input.insertText", {"text": "仮名か"})
    assert field.input_value() == "仮名か"
    page.get_by_role("button", name="Cancel").focus()
    numeral(page, "69%").wait_for(timeout=1_000)


def check_the_keyboard_keeps_its_place(site: Callable[..., Site]) -> None:
    s, page = working(site)
    page.locator(".objective input").first.focus()
    page.keyboard.press("Space")
    page.get_by_text("Ticked.").wait_for()
    page.wait_for_timeout(200)
    assert focused(page).startswith("objective") and "First" in focused(page)
    reword(page, "Second", "Second, better")
    page.keyboard.press("Enter")
    page.get_by_text("Reworded.").wait_for()
    page.wait_for_timeout(200)
    assert focused(page).startswith("menu") and focused(page).endswith("Second, better")
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Move to Later").press("Enter")
    page.get_by_text("Moved to Later.").wait_for()
    page.wait_for_timeout(200)
    assert page.evaluate("document.activeElement.closest('.toast')?.textContent") == "Moved to Later.Undo"
    page.keyboard.press("Enter")
    soon(page, lambda: note_of(s).index("Second, better") < note_of(s).index("### Later"))
    page.wait_for_timeout(300)
    assert focused(page).startswith("menu") and focused(page).endswith("Second, better")

    many = [{"kind": "changed", "at": f"2026-03-09T10:{59 - i}:00Z", "path": f"N{i}.md", "created": False, "parts": []} for i in range(40)]
    answers(page, "/api/thread", lambda said: said.update(story={"events": many, "more": False, "commands": [], "commands_more": 0}))
    poll(page)
    more = page.get_by_role("button", name="Show more")
    page.get_by_text("N29").wait_for(timeout=8_000)
    more.press("Enter")
    assert more.count() == 0 and focused(page) == "story changed 2026-03-09T10:30:00Z N29.md", "the next Tab doesn't lead to what was just shown"
    page.keyboard.press("Tab")
    assert focused(page) == "story changed 2026-03-09T10:29:00Z N30.md"

    go(page, "#/memories")
    page.locator(".memory summary").first.click()
    page.get_by_role("button", name="Delete").press("Enter")
    page.get_by_role("button", name="Delete", exact=True).press("Enter")
    page.get_by_text("Deleted.").wait_for()
    page.wait_for_timeout(300)
    assert page.evaluate("document.activeElement.closest('.toast')?.textContent") == "Deleted.Undo"
    page.locator(".toast", has_text="Deleted.").wait_for(state="detached", timeout=8_000)
    assert focused(page) == "title", "the focus went with the message"


def check_two_equal_messages_are_two(site: Callable[..., Site]) -> None:
    s, page = working(site)
    for words in ("First", "Second"):
        objective(page, words).get_by_role("checkbox").click()
        soon(page, lambda words=words: f"- [x] {words}" in note_of(s))
    page.locator(".toast").nth(1).wait_for()
    page.locator(".toast button").nth(1).focus()
    page.evaluate("import('/state.js').then(state => state.draw())")
    page.wait_for_timeout(100)
    page.keyboard.press("Enter")
    soon(page, lambda: "- [ ] Second\n" in note_of(s))
    assert "- [x] First" in note_of(s)


def check_open_reads_stay_open_when_one_more_is_read(site: Callable[..., Site]) -> None:
    s, page = working(site)
    log = agent(s, 90_000, log=agent(s, 89_000, OVEN))
    page.locator("summary", has_text="Read 2 notes").click(timeout=8_000)
    agent(s, 91_000, "01-Projects/Garden/Garden.md", log)
    group = page.locator("summary", has_text="Read 3 notes")
    group.wait_for(timeout=8_000)
    assert group.evaluate("el => el.parentElement.open")


def check_the_parts_of_a_full_context_add_up(site: Callable[..., Site]) -> None:
    """Over its limit, the groups take the whole bar and nothing is free;
    with no limit known there is no Free row."""
    s, page = working(site)
    groups = {"conversation": 300_000, "tools": 20_000, "servers": 30_000, "memory": 9_000, "system": 11_000}
    now = {"tokens": 370_000, "limit": 350_000, "share": 1, "window": 1_000_000, "groups": groups}
    answers(page, "/api/thread", lambda said: said["context"].update(now))
    poll(page)
    soon(page, lambda: page.locator(".thread-panel .numeral").inner_text() == "100%")
    shares = [int(text.rstrip("%")) for text in inner_texts(page.locator(".thread-panel .legend-row .share"))]
    free = page.locator("#fills .free .line")
    assert sum(shares) in (99, 100, 101) and free.get_attribute("data-tokens") == "0" and "0%" in free.inner_text(), shares
    now.update(limit=None, share=None, tokens=370_000)
    poll(page)
    soon(page, lambda: page.locator("#fills .free").count() == 0)
    assert page.locator(".thread-panel .bar > .free").count() == 0


def check_the_legend_and_the_list_give_each_group_one_share(site: Callable[..., Site]) -> None:
    """F2, R4: a group reads the same share in the legend and in the list,
    a share of where the thread compacts (167k), and its tokens are the
    server's for that group; the groups come largest first, then what is
    free before it compacts, with no colour."""
    s, page = filled_in(site)
    doc = thread_doc(page, GARDEN)
    want = {"conversation": "1%", "tools": "25%", "servers": "2%", "memory": "4%", "system": "2%"}
    for group, share in want.items():
        legend = page.locator(f".thread-panel .legend-row li[data-group={group}] .share").inner_text()
        line = page.locator(f"#fills .groups > li[data-group={group}] > .line")
        assert legend == line.locator(".share").inner_text() == share, (group, legend, line.inner_text())
        assert int(line.get_attribute("data-tokens") or -1) == doc["context"]["groups"][group], (group, line.get_attribute("data-tokens"))
    assert rows(page) == ["Tool results", "Memory and notes", "Connected servers", "System", "Conversation", "Free before it compacts"], rows(page)
    free = page.locator("#fills .groups > li.free > .line")
    assert free.get_attribute("data-tokens") == str(167_000 - 56_500) and free.locator(".share").inner_text() == "66%"
    assert free.locator(".swatch").count() == 0
    labels = [squeeze(text) for text in inner_texts(page.locator("#fills .groups > li[data-group] > .line .name"))]
    assert set(labels) == {"Conversation", "Tool results", "Connected servers", "Memory and notes", "System"}, labels


def check_each_parent_is_the_sum_of_what_it_shows(site: Callable[..., Site]) -> None:
    """F3: with every row open, each parent's tokens are its shown
    children's plus "N more" plus "the rest", at every level, and each
    group's are the server's."""
    def many(said: dict) -> None:
        tools = [{"name": "Read", "kind": "tool", "tokens": 2_000 - i * 100, "source": "estimate", "times": 1, "fill_group": "tools",
                  "target": f"src/module_{i}.py", "target_kind": "path"} for i in range(12)]
        small = [{"name": "Grep", "kind": "tool", "tokens": 100 + i, "source": "estimate", "times": 1, "fill_group": "tools"} for i in range(3)]
        said["context"]["messages"]["items"] = tools + small + said["context"]["messages"]["items"]
        if said["context"]["groups"]:
            said["context"]["groups"]["tools"] += sum(item["tokens"] for item in tools + small)

    s, page = filled_in(site, before=lambda s: answers(s.context, "/api/thread", many))
    for _ in range(40):
        closed = page.locator("#fills .twisty[aria-expanded=false]")
        if not closed.count():
            break
        closed.first.click()
    else:
        raise AssertionError("the rows never all opened")
    assert page.get_by_role("button", name="5 more").count() == 1, "no row is folded under N more"
    wrong = page.evaluate("""[...document.querySelectorAll('#fills li:has(> .tree)')].map(li => {
        const own = Number(li.querySelector(':scope > .line').dataset.tokens);
        const kids = [...li.querySelectorAll(':scope > .tree > li > .line')].reduce((sum, line) => sum + Number(line.dataset.tokens || 0), 0);
        return [li.querySelector(':scope > .line .name')?.textContent, own, kids];
    }).filter(([, own, kids]) => own !== kids)""")
    assert not wrong, wrong
    groups = thread_doc(page, GARDEN)["context"]["groups"]
    for group, size in groups.items():
        assert page.locator(f"#fills .groups > li[data-group={group}] > .line").get_attribute("data-tokens") == str(size), group


def check_what_fills_it_item_by_item(site: Callable[..., Site], shots: Path) -> None:
    """The five groups in a person's words, their items under them, each
    number's mark, and the key under the list (R4)."""
    for scheme in ("light", "dark"):
        s, page = filled_in(site, scheme)
        fills = page.locator("#fills")
        assert squeeze(fills.locator(".groups > li").first.locator("> .line").inner_text()) == "Tool results 42k 25% \u2248"
        assert rows(page, "#fills .groups > li[data-group=tools] > .tree") == ["Not in the transcript", "The rest (2)"]
        key = fills.locator(".key")
        assert key.inner_text() == "No mark: exact. reported: as the program reported it. \u2248: Erudition's estimate.", key.inner_text()
        opens(page, "Connected servers")
        assert rows(page, "#fills .groups > li[data-group=servers] > .tree") == ["my-notes", "my__tracker", "weather"]
        opens(page, "my-notes")
        assert page.get_by_text("write_note", exact=True).is_visible()
        opens(page, "my-notes")
        assert page.get_by_text("write_note", exact=True).count() == 0, "my-notes didn't fold"
        opens(page, "Memory and notes")
        assert rows(page, "#fills .groups > li[data-group=memory] > .tree") == ["Vault notes", "Memory files", "Skills"]
        assert fills.locator("li[data-group=memory] .said").inner_text() == "Beds.md read 9 times, \u22484k"
        opens(page, "Vault notes")
        assert fills.get_by_text("01-Projects/Garden/Beds.md", exact=True).is_visible()
        opens(page, "Conversation")
        assert rows(page, "#fills .groups > li[data-group=conversation] > .tree") == ["Replies", "Your prompts"]
        opens(page, "Replies")
        assert fills.get_by_text("Reply \u00b7 append_log_line", exact=True).is_visible()
        opens(page, "System")
        no_findings(page)
        shots_at(page, shots, f"fills-{scheme}")
        s.close()


def check_a_server_says_how_it_is_used_and_switches_at_the_second_level(site: Callable[..., Site]) -> None:
    """F3, R5: each server stands right under Connected servers with its
    switch, the calls of its tools still in the context, or "unused here";
    one the settings can't turn off alone has no switch."""
    s, page = opened_setup(site)
    servers = "#fills .groups > li[data-group=servers] > .tree > li"
    switches = page.locator("#fills [role=switch]")
    assert switches.count() == 2, switches.count()
    for toggle in switches.all():
        assert toggle.evaluate(f"el => el.closest('li').matches('{servers}')"), toggle.get_attribute("aria-label")
    said = {squeeze(line.inner_text()) for line in page.locator(f"{servers} > .line").all()}
    assert said == {"my-notes 9 calls 2k reported", "my__tracker unused here 1k reported", "weather unused here 483 reported"}, said
    assert switch(page, "my__tracker").count() == 0


def check_two_servers_with_a_tool_of_one_name_count_their_own_calls(site: Callable[..., Site]) -> None:
    """The weather server's tool is renamed `read_note`, as my-notes' is: the
    calls are told apart by the whole tool name the items carry, so
    my-notes keeps its 9 calls (07's critic)."""
    def rename(document: dict) -> None:
        split = (document.get("context") or {}).get("split") or document.get("split")
        for part in (split or {}).get("parts", []):
            for server in part.get("items") or []:
                if server.get("key") == "weather":
                    server["items"][0].update(name="read_note", key="mcp__weather__read_note")

    s, page = opened_setup(site, before=lambda s: [answers(s.context, path, rename) for path in ("/api/thread", "/api/split")])
    servers = "#fills .groups > li[data-group=servers] > .tree > li"
    said = {squeeze(line.inner_text()) for line in page.locator(f"{servers} > .line").all()}
    assert "my-notes 9 calls 2k reported" in said, said


def check_a_long_list_shows_eight_then_more(site: Callable[..., Site], shots: Path) -> None:
    """Twelve tool results over 0.5 % of the base and three under it; "N
    more" says what it holds."""
    def many(said: dict) -> None:
        tools = [{"name": "Read", "kind": "tool", "tokens": 5_000 - i * 200, "source": "estimate", "times": 1, "fill_group": "tools",
                  "target": f"src/a-rather-long-folder-name/module_{i}_with_a_long_name.py", "target_kind": "path"} for i in range(12)]
        small = [{"name": "Grep", "kind": "tool", "tokens": 100 + i, "source": "estimate", "times": 1, "fill_group": "tools"} for i in range(3)]
        said["context"]["messages"]["items"] = tools + small + said["context"]["messages"]["items"]
        if said["context"]["groups"]:
            said["context"]["groups"]["tools"] += sum(item["tokens"] for item in tools + small)

    s, page = filled_in(site, before=lambda s: answers(s.context, "/api/thread", many))
    level = "#fills .groups > li[data-group=tools] > .tree"
    assert len(rows(page, level)) == 9 and rows(page, level)[-1] == "The rest (5)", rows(page, level)
    more = page.get_by_role("button", name="5 more")
    assert more.is_visible()
    assert page.locator(f"{level} > li.more .num").inner_text() == "16k"
    name = page.locator(f"{level} .name").nth(1)
    shots_at(page, shots, "fills-many", (400,))
    assert name.locator(".head").evaluate("el => el.scrollWidth > el.clientWidth"), "a long name isn't cut at 400 px"
    assert name.evaluate("el => el.querySelector('.tail').clientWidth > 3 * el.querySelector('.head').clientWidth"), "a long name's file name isn't first"
    assert name.get_attribute("title") == "Read \u00b7 src/a-rather-long-folder-name/module_0_with_a_long_name.py"
    more.click()
    assert len(rows(page, level)) == 14 and page.get_by_role("button", name="Fewer").is_visible()
    opens(page, "The rest (5)")
    assert page.get_by_text("Grep", exact=True).count() == 3
    no_findings(page)


def check_each_state_of_what_fills_it(site: Callable[..., Site], shots: Path) -> None:
    # No split yet: the program is still being asked.
    s, page = filled_in(site, before=lambda s: s.context.route("**/api/split", lambda route: None), wait=".thread-panel .bar > .unknown", settled=False)
    setup = page.locator("#fills .groups > li", has_text="Servers, memory files and system")
    assert squeeze(setup.inner_text()) == "Servers, memory files and system asking\u2026", setup.inner_text()
    assert page.locator(".thread-panel").get_by_text("Asking what fills it\u2026").count() == 1
    assert rows(page)[0] == "Servers, memory files and system" and {"Conversation", "Tool results"} <= set(rows(page)), rows(page)
    shots_at(page, shots, "fills-asking", (400,))
    s.close()
    # The split failed: the set-up is what the rest leaves.
    s, page = filled_in(site, before=lambda s: answers(s.context, "/api/split", lambda said: said.update(split=None)), wait=".thread-panel .bar > .unknown", settled=False)
    page.get_by_text("What fills it isn't known right now.").wait_for()
    setup = page.locator("#fills .groups > li", has_text="Servers, memory files and system")
    assert re.fullmatch(r"Servers, memory files and system \d+k? \d+% \u2248", squeeze(setup.inner_text())), setup.inner_text()
    shots_at(page, shots, "fills-failed", (400,))
    s.close()

    # A program that names no items: the bar and the legend's names only.
    def plain(said: dict) -> None:
        context = said["context"]
        context.update(messages=None, top=[], groups=None, notes={"items": [], "more": 0}, repeats={"items": [], "more": 0}, never_used={"items": [], "more": 0})
        if context["split"]:
            context["split"]["parts"] = [{key: value for key, value in part.items() if key not in ("items", "more")} for part in context["split"]["parts"]]

    def no_items(s: Site) -> None:
        answers(s.context, "/api/thread", plain)
        answers(s.context, "/api/split", lambda said: said.update(split=None))
    s, page = filled_in(site, before=no_items, wait=".thread-panel .bar > .unknown", settled=False)
    page.locator(".thread-panel").get_by_text("What fills it isn't known right now.").wait_for()
    assert page.locator("#fills .groups, #fills .key").count() == 0
    assert page.locator(".thread-panel .legend-row li").count() == 5
    shots_at(page, shots, "fills-no-items", (400,))
    s.close()

    # Just compacted: no step since.
    def compacted(said: dict) -> None:
        said["context"].update(messages={"items": [], "more": 0, "unplaced": 0, "steps": []}, top=[], notes={"items": [], "more": 0},
                               repeats={"items": [], "more": 0}, never_used={"items": [], "more": 0})
    s, page = filled_in(site, before=lambda s: answers(s.context, "/api/thread", compacted))
    page.get_by_text("Just compacted: the summary, \u2248").wait_for()
    said = page.locator("#fills").inner_text()
    assert re.search(r"^Just compacted: the summary, \u2248\d+k?\.$", said, re.M), said
    shots_at(page, shots, "fills-compacted", (400,))
    no_findings(page)


def check_a_thread_that_stopped_to_ask_shows_the_question_first(site: Callable[..., Site], shots: Path) -> None:
    """T5: the question card stands above the panel, with the question when
    the server gives it, else the fallback sentence; its one filled button
    opens the thread in T3 Code, and without a link there is no button."""
    asked: dict = {"question": "Which colour for the beds?"}
    link = "https://app.t3.codes/threads/env-page/thread-garden"

    def waiting(said: dict) -> None:
        said.update(thread_state="waiting", waiting=dict(asked), link=asked.get("link", link))
    for scheme in ("light", "dark"):
        s, page = filled_in(site, scheme, before=lambda s: answers(s.context, "/api/thread", waiting))
        card = page.locator(".thread > .question")
        card.wait_for()
        order = page.evaluate("[...document.querySelector('.thread').children].map(el => el.className)")
        assert order.index("card question") < order.index("sheet"), order
        assert card.locator(".asked").inner_text() == "Which colour for the beds?"
        button = card.get_by_role("link", name="Open in T3 Code")
        assert button.get_attribute("href") == link
        fill = themes.palette(themes.BUILT_IN["ridge"], scheme)["accentFill"]  # type: ignore[arg-type]
        assert style(button, "backgroundColor") == rgb(fill)
        assert squeeze(page.locator(".thread-top .doing").inner_text()) == "WAITING ON YOUR ANSWER"
        no_findings(page)
        shots_at(page, shots, f"thread-waiting-{scheme}", (400,))
        s.close()
    asked["question"] = None
    s, page = filled_in(site, before=lambda s: answers(s.context, "/api/thread", waiting))
    page.locator(".question .asked").get_by_text("Plan the beds is waiting on your answer.").wait_for()
    asked["link"] = None
    poll(page)
    page.get_by_text("Answer it in T3 Code.").wait_for(timeout=8_000)
    assert page.locator(".question a").count() == 0


def check_a_thread_the_account_may_not_see_shows_nothing_of_it(site: Callable[..., Site]) -> None:
    s = site(normal, page_world)
    page = s.beside(GARDEN, "acme")
    page.get_by_text("Erudition doesn't know what runs in this thread.").wait_for()
    assert page.locator(".thread-panel, #fills, #story").count() == 0
    assert "Plan the beds" not in (page.locator("#app").text_content() or "")
    stays_unknown(page)


def check_the_breakdown_opens_as_the_setting_says(site: Callable[..., Site]) -> None:
    """`breakdown_open`: the largest group (the default), all, or none."""
    for said, opened in (("largest", ["Tool results"]), ("all", ["Tool results", "Memory and notes", "Connected servers", "System", "Conversation"]), ("none", [])):
        s = site(lambda vault, said=said: threadpage.save_settings(vault, "personal", {"breakdown_open": said}), page_world)
        page = s.beside(GARDEN)
        page.locator(KNOWN).wait_for(timeout=12_000)
        page.locator("#fills .free").wait_for(timeout=12_000)
        shown = inner_texts(page.locator("#fills .groups > li > .line .twisty[aria-expanded=true] .name"))
        assert shown == opened, (said, shown)
        if opened:
            opens(page, opened[0])
            assert page.locator("#fills .groups > li > .line .twisty[aria-expanded=true]").count() == len(opened) - 1
        s.close()


def check_wide_the_panel_and_the_breakdown_stand_side_by_side(site: Callable[..., Site]) -> None:
    s, page = filled_in(site)
    words = {}
    for width in (400, 560, 1280):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(100)
        fits(page, f"the thread at {width}")
        panel, fills = page.locator(".thread-panel").bounding_box(), page.locator("#fills").bounding_box()
        assert panel and fills
        beside = fills["x"] >= panel["x"] + panel["width"]
        assert beside == (width == 1280), (width, panel, fills)
        words[width] = squeeze(page.locator(".thread").inner_text())
    assert words[400] == words[1280]


def check_the_ridge_on_the_page_is_the_interactive_one(site: Callable[..., Site], shots: Path) -> None:
    """R6, F12: how it grew is 04's ridge; its marks and its end take the
    focus by keyboard and show a tip, which goes with Escape and with the
    focus. The check moves by keyboard only: it doesn't depend on hover."""
    s, page = filled_in(site)
    ridge = page.locator(".thread-panel .ridge")
    assert (ridge.locator("svg").get_attribute("aria-label") or "").startswith("How the context grew: now 57k of 167k")
    for _ in range(80):
        page.keyboard.press("Tab")
        if page.evaluate("!!document.activeElement.closest('.thread-panel .ridge')"):
            break
    else:
        raise AssertionError("no point of the ridge takes the focus")
    tip = ridge.locator(".tip")
    assert tip.is_visible() and tip.locator(".head").inner_text(), tip.inner_text()
    marks = ridge.locator(".at").count()
    assert marks == 5, marks
    kinds = ridge.evaluate("box => [...box.querySelectorAll('g.label')].map(g => g.getAttribute('class'))")
    assert "label mark" not in kinds and len(kinds) <= 3 and ridge.locator("circle.mark").count() == 4, kinds
    alt = ridge.locator("svg").get_attribute("aria-label") or ""
    assert "; the costliest steps: " in alt and "Beds.md" in alt and "/" not in alt.split("the costliest steps: ")[1], alt
    for spot in range(marks):
        ridge.locator(".at").nth(spot).focus()
        if "Beds.md" in tip.inner_text():
            break
    else:
        raise AssertionError("no step's tip names Beds.md")
    ridge.locator(".at").first.focus()
    page.keyboard.press("Escape")
    assert not tip.is_visible()
    page.keyboard.press("Tab")
    assert tip.is_visible() and page.evaluate("!!document.activeElement.closest('.ridge')")
    page.set_viewport_size({"width": 400, "height": 900})
    page.screenshot(path=shots / "thread-ridge-tip-400.png", full_page=True)
    while page.evaluate("!!document.activeElement.closest('.ridge')"):
        page.keyboard.press("Tab")
    assert not tip.is_visible()


def check_a_server_turns_off_with_undo_and_back_on(site: Callable[..., Site], shots: Path) -> None:
    for scheme in ("light", "dark"):
        server_off_and_on(*opened_setup(site, scheme), shots, scheme)


def check_a_skill_is_set_to_name_only_and_the_story_says_so(site: Callable[..., Site], shots: Path) -> None:
    s, page = opened_setup(site)
    tidy = control(page, "tidy, skill")
    tidy.get_by_role("button", name="Name only").click()
    toast(page, f"Name only {LIVE}")
    assert settings_json(s)["skillOverrides"] == {"tidy": "name-only"} and pressed(tidy) == ["Name only"]
    page.locator("#story").get_by_text("Set skill tidy to name only").wait_for(timeout=12_000)
    page.get_by_role("button", name="Turn back on tidy").click()
    page.locator("#story").get_by_text("Turned back on skill tidy").wait_for(timeout=12_000)
    assert settings_json(s).get("skillOverrides", {}) == {} and pressed(tidy) == ["On"]
    page.set_viewport_size({"width": 400, "height": 900})
    page.locator("#story").scroll_into_view_if_needed()
    page.screenshot(path=shots / "setting-story-400.png", full_page=True)


def calendar(said: dict) -> None:
    """A second unused server, calendar, in the thread's answer."""
    context = said["context"]
    server = {"name": "calendar", "tokens": 800, "source": "reported", "key": "calendar", "fill_group": "servers",
              "items": [{"name": "events", "tokens": 800, "source": "reported", "key": "mcp__calendar__events", "fill_group": "servers"}], "more": 0}
    for part in (context.get("split") or {}).get("parts", []):
        if part["name"] == "MCP tools" and all(item["name"] != "calendar" for item in part["items"]):
            part["items"].append(server)
            part["tokens"] += 800
    if context.get("groups"):
        context["groups"]["servers"] += 800
    if all(item["name"] != "calendar" for item in context["never_used"]["items"]):
        context["never_used"]["items"].append({"name": "calendar", "tokens": 800, "source": "reported", "key": "calendar", "kind": "server"})


def with_calendar(s: Site) -> None:
    answers(s.context, "/api/thread", calendar)
    answers(s.context, "/api/split", lambda said: calendar({"context": {"split": said["split"], "never_used": {"items": []}}}) if said.get("split") else None)


def check_turn_off_the_unused_servers_and_undo(site: Callable[..., Site], shots: Path) -> None:
    """R5: one button turns off every server loaded and never used since the
    last compaction that may be turned off (weather and calendar, not
    my__tracker), says what it frees, and one Undo turns them all back on,
    in the account's settings file."""
    s, page = opened_setup(site, before=with_calendar)
    switch(page, "calendar").wait_for()
    button = page.get_by_role("button", name="Turn off the 2 unused \u00b7 frees 1k")
    button.click()
    said = toast(page, "2 servers off for this account from each thread's next turn.")
    deny = settings_json(s)["permissions"]["deny"]
    assert "mcp__weather" in deny and "mcp__calendar" in deny and "mcp__my-notes" not in deny, deny
    soon(page, lambda: not checked(switch(page, "weather")) and not checked(switch(page, "calendar")))
    assert button.count() == 0 and checked(switch(page, "my-notes"))
    page.set_viewport_size({"width": 400, "height": 900})
    page.screenshot(path=shots / "thread-unused-off-400.png", full_page=True)
    said.get_by_role("button", name="Undo").click()
    soon(page, lambda: checked(switch(page, "weather")) and checked(switch(page, "calendar")))
    assert "mcp__weather" not in json.dumps(settings_json(s)) and "mcp__calendar" not in json.dumps(settings_json(s))
    page.get_by_role("button", name="Turn off the 2 unused \u00b7 frees 1k").wait_for()


def check_turning_off_the_unused_keeps_the_focus_and_stops_at_a_refusal(site: Callable[..., Site]) -> None:
    """By keyboard: the bulk button keeps the focus while it works. The
    second change is refused: the first stays off with its own Undo, the
    refusal is said, and the button, now for the one left, still has the
    focus (07's critic)."""
    def refuse_calendar(route: Route) -> None:
        if json.loads(route.request.post_data or "{}").get("key") == "calendar":
            route.fulfill(json={"refused": "The settings file changed while it was being written"})
        else:
            route.continue_()

    s, page = opened_setup(site, before=with_calendar)
    page.route("**/api/context-setting", refuse_calendar)
    button = page.get_by_role("button", name="Turn off the 2 unused \u00b7 frees 1k")
    button.focus()
    page.keyboard.press("Enter")
    assert focused(page) == "turn off unused", focused(page)
    toast(page, "The settings file changed while it was being written.")
    toast(page, "1 server off for this account")
    soon(page, lambda: not checked(switch(page, "weather")))
    assert checked(switch(page, "calendar"))
    assert "mcp__weather" in settings_json(s)["permissions"]["deny"] and "mcp__calendar" not in json.dumps(settings_json(s))
    page.get_by_role("button", name="Turn off the unused one \u00b7 frees 800").wait_for()
    assert focused(page) == "turn off unused calendar", focused(page)


def check_a_refusal_moves_no_focus_in_another_thread(site: Callable[..., Site]) -> None:
    """The person has opened a thread with the same unused servers when the
    refusal comes: its button, which acts, doesn't get the focus."""
    s, page = opened_setup(site, before=with_calendar)
    held: list[Route] = []
    page.route("**/api/context-setting", held.append)
    page.get_by_role("button", name="Turn off the 2 unused \u00b7 frees 1k").focus()
    page.keyboard.press("Enter")
    soon(page, lambda: len(held) == 1)

    def as_garden(route: Route) -> None:
        got = route.fetch(post_data=json.dumps({"thread": GARDEN}))
        said = json.loads(got.text().replace(GARDEN, SHOP))
        calendar(said)
        route.fulfill(response=got, json=said)

    page.route("**/api/thread", as_garden)
    page.route("**/api/context-settings?*", lambda route: route.continue_(url=route.request.url.replace(SHOP, GARDEN)))
    answers(page, "/api/changes", lambda said: [said["tags"].pop(topic, None) for topic in (f"thread:{SHOP}", f"settings:{SHOP}")])
    go(page, f"#/thread/{SHOP}")
    page.get_by_role("button", name="Turn off the 2 unused \u00b7 frees 1k").wait_for(timeout=8_000)
    before = focused(page)
    held[0].fulfill(json={"refused": "The settings file changed while it was being written"})
    toast(page, "The settings file changed while it was being written.")
    page.wait_for_timeout(300)
    assert focused(page) == before and not before.startswith("turn off unused"), (before, focused(page))


def check_a_refusal_moves_no_focus_in_another_view(site: Callable[..., Site]) -> None:
    """Home was opened meanwhile. The thread is still the tab's, but its
    button isn't on the page."""
    s, page = opened_setup(site, before=with_calendar)
    held: list[Route] = []
    page.route("**/api/context-setting", held.append)
    page.get_by_role("button", name="Turn off the 2 unused \u00b7 frees 1k").focus()
    page.keyboard.press("Enter")
    soon(page, lambda: len(held) == 1)
    go(page, "#/")
    page.evaluate("document.activeElement.blur()")
    held[0].fulfill(json={"refused": "The settings file changed while it was being written"})
    toast(page, "The settings file changed while it was being written.")
    page.wait_for_timeout(300)
    assert page.evaluate("document.activeElement === document.body"), focused(page)


def check_turning_off_the_unused_means_the_servers_that_are_shown(site: Callable[..., Site]) -> None:
    """News puts another server in the place of one that is unused: the
    button's words are the same, the focus doesn't go to it, and its press
    turns off the two that are shown."""
    names = ["calendar"]

    def renamed(said: dict) -> None:
        text = json.dumps(said).replace("calendar", names[-1])
        said.clear()
        said.update(json.loads(text))

    s, page = opened_setup(site, before=lambda s: answers(s.context, "/api/thread", lambda said: (calendar(said), renamed(said))))
    button = page.get_by_role("button", name="Turn off the 2 unused \u00b7 frees 1k")
    button.focus()
    names.append("diary")
    poll(page)
    switch(page, "diary").wait_for(timeout=2 * WITHIN)
    assert switch(page, "calendar").count() == 0 and not focused(page).startswith("turn off unused"), focused(page)
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.post_data_json["key"]) if request.url.endswith("/api/context-setting") else None)
    button.click()
    toast(page, "2 servers off for this account")
    assert sorted(asked) == ["diary", "weather"], asked


def check_a_server_named_with_a_double_underscore_has_no_control(site: Callable[..., Site]) -> None:
    """No deny entry names `my__tracker` alone (v16 A1), so the page offers
    nothing that would be refused, nor counts it among the unused it turns off."""
    s, page = opened_setup(site)
    line = page.locator("#fills .line", has=page.locator(".name", has_text=re.compile(r"^my__tracker$"))).first
    line.wait_for()
    assert switch(page, "my__tracker").count() == 0 and line.locator("xpath=following-sibling::*[1]").count() == 0
    page.get_by_role("button", name="Turn off the unused one \u00b7 frees 483").wait_for()


def check_what_erudition_needs_has_no_control(site: Callable[..., Site], shots: Path) -> None:
    def needs(said: dict) -> None:
        if said.get("settings"):
            said["settings"]["protected"]["servers"].append("my-notes")
            said["settings"]["protected"]["skills"].append("tidy")
    s, page = opened_setup(site, before=lambda s: answers(s.context, "/api/context-settings", needs))
    for name in ("my-notes", "tidy"):
        line = page.locator("#fills .line", has=page.locator(".name", has_text=re.compile(rf"^{name}$"))).first
        setting = line.locator("xpath=following-sibling::*[1]")
        assert setting.get_attribute("class") == "setting small muted" and setting.inner_text() == "Erudition needs this", setting.inner_text()
    assert switch(page, "my-notes").count() == control(page, "tidy, skill").count() == 0
    shots_at(page, shots, "setting-needed", (400,))


def check_what_the_setup_sets_says_so_without_a_control(site: Callable[..., Site], shots: Path) -> None:
    def set_by_setup(said: dict) -> None:
        if said.get("settings"):
            said["settings"]["protected"]["set_off"] = {"servers": ["weather"], "skills": ["tidy"]}
            said["settings"]["servers"]["weather"] = "off"
            said["settings"]["skills"]["tidy"] = "name-only"
    s, page = filled_in(site, before=lambda s: answers(s.context, "/api/context-settings", set_by_setup))
    opens(page, "Connected servers")
    opens(page, "Memory and notes")
    opens(page, "Skills")
    switch(page, "my-notes").wait_for(timeout=8_000)
    for name, words in (("weather", "Off by your setup"), ("tidy", "Name only by your setup")):
        line = page.locator("#fills .line", has=page.locator(".name", has_text=re.compile(rf"^{name}$"))).first
        setting = line.locator("xpath=following-sibling::*[1]")
        assert setting.inner_text() == words, setting.inner_text()
    assert switch(page, "weather").count() == control(page, "tidy, skill").count() == 0
    assert page.get_by_role("button", name=re.compile("^Turn off the")).count() == 0
    no_findings(page)
    shots_at(page, shots, "setting-set-by-setup", (400,))


def check_a_refused_change_goes_back_and_says_why(site: Callable[..., Site]) -> None:
    s, page = opened_setup(site)
    page.route("**/api/context-setting", lambda route: route.fulfill(json={"refused": "changed elsewhere"}))
    weather = switch(page, "weather")
    weather.click()
    toast(page, "Changed elsewhere, try again.")
    assert checked(weather) and settings_json(s) == {}
    page.unroute("**/api/context-setting")
    page.route("**/api/context-setting", lambda route: route.fulfill(json={"refused": "settings.json isn't valid JSON"}))
    control(page, "tidy, skill").get_by_role("button", name="Off").click()
    said = toast(page, "Settings.json isn't valid JSON.")
    assert said.get_by_role("button").count() == 0 and pressed(control(page, "tidy, skill")) == ["On"]
    no_findings(page)


def check_settings_change_by_keyboard_only(site: Callable[..., Site]) -> None:
    s, page = opened_setup(site)
    page.locator("[data-k=title]").focus()
    for _ in range(160):
        page.keyboard.press("Tab")
        if focused(page) == "switch server weather":
            break
    else:
        raise AssertionError("the weather server's switch takes no focus")
    page.keyboard.press("Enter")
    toast(page, f"Off {LIVE}")
    soon(page, lambda: not checked(switch(page, "weather")))
    assert focused(page) == "switch server weather", focused(page)
    page.keyboard.press("Space")
    toast(page, f"On {LIVE}")
    soon(page, lambda: checked(switch(page, "weather")))
    assert "mcp__weather" not in json.dumps(settings_json(s))


def check_a_page_without_settings_shows_no_controls(site: Callable[..., Site]) -> None:
    s, page = filled_in(site, before=lambda s: answers(s.context, "/api/context-settings", lambda said: said.update(settings=None)))
    opens(page, "Connected servers")
    page.wait_for_timeout(600)
    assert page.locator("#fills .setting, #fills [role=switch], #fills .unused-all, #fills .changed").count() == 0


def check_compact_now(site: Callable[..., Site], shots: Path) -> None:
    s = site(normal, page_world)
    page = s.beside(GARDEN)
    form = page.locator("form.compact")
    form.wait_for()
    box, button = form.get_by_role("textbox", name="What the compaction should keep, if anything"), form.get_by_role("button", name="Compact", exact=True)
    assert box.get_attribute("maxlength") == "500"
    held: list[Route] = []
    page.route("**/api/compact", lambda route: held.append(route))
    box.fill("keep the bed sizes")
    button.click()
    soon(page, lambda: len(held) == 1)
    assert button.get_attribute("aria-disabled") == "true" and form.get_by_text("Asking T3 Code\u2026").is_visible()
    button.click(force=True)
    box.press("Enter")
    page.wait_for_timeout(300)
    assert len(held) == 1, "a second compaction was asked while one was out"
    held[0].continue_()
    page.unroute("**/api/compact")
    form.get_by_text("Compaction asked").wait_for()
    assert sent(s) == [{"thread": GARDEN, "text": "/compact keep the bed sizes"}], sent(s)
    assert button.get_attribute("aria-disabled") == "true" and box.input_value() == ""
    button.click(force=True)
    page.wait_for_timeout(300)
    assert len(sent(s)) == 1
    page.set_viewport_size({"width": 400, "height": 900})
    fits(page, "compaction asked")
    page.screenshot(path=shots / "compact-asked-400.png")
    page.clock.fast_forward("05:01")
    form.get_by_text("No compaction seen").wait_for()
    assert button.get_attribute("aria-disabled") is None
    page.screenshot(path=shots / "compact-none-400.png")
    s.close()

    s = site(normal, page_world, color_scheme="dark")
    page = s.beside(GARDEN)
    form = page.locator("form.compact")
    form.get_by_role("button", name="Compact", exact=True).click()
    form.get_by_text("Compaction asked").wait_for()
    answers(page, "/api/thread", lambda said: said["context"].update(compactions=said["context"]["compactions"] + 1))
    poll(page)
    form.get_by_text("Compacted", exact=True).wait_for(timeout=12_000)
    assert form.get_by_role("button", name="Compact", exact=True).get_attribute("aria-disabled") is None
    page.set_viewport_size({"width": 400, "height": 900})
    no_findings(page)
    page.screenshot(path=shots / "compact-done-400-dark.png")
    (s.vault.parent / "bin/t3-pending").write_text("1")
    form.get_by_role("button", name="Compact", exact=True).click()
    form.get_by_text("The thread is waiting on a question.", exact=True).wait_for()
    assert len(sent(s)) == 1 and form.get_by_role("button", name="Compact", exact=True).get_attribute("aria-disabled") is None
    page.screenshot(path=shots / "compact-refused-400-dark.png")


def check_compact_stands_beside_what_it_frees(site: Callable[..., Site]) -> None:
    """D7: "Compacting now frees about N." stands on the Compact button's
    row in the panel, at every width, and the button is a plain one."""
    s, page = filled_in(site)
    form = page.locator(".thread-panel form.compact")
    frees = form.locator(".frees-about")
    assert frees.inner_text() == "Compacting now frees about 32k." and "Compacts by itself at 167k." in form.inner_text()
    button = form.get_by_role("button", name="Compact", exact=True)
    assert "main" not in (button.get_attribute("class") or "")
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(50)
        said, pressed_at = frees.bounding_box(), button.bounding_box()
        assert said and pressed_at
        assert said["y"] < pressed_at["y"] + pressed_at["height"] and pressed_at["y"] < said["y"] + said["height"], (width, said, pressed_at)
        assert pressed_at["x"] >= said["x"] + said["width"], (width, said, pressed_at)


def check_compact_now_that_t3_code_was_slow_to_take_keeps_watching(site: Callable[..., Site], shots: Path) -> None:
    s = site(normal, page_world)
    page = s.beside(GARDEN)
    form = page.locator("form.compact")
    form.wait_for()
    asks: list[Route] = []

    def slow(route: Route) -> None:
        asks.append(route)
        route.fulfill(json={"asked": True, "unsure": True})
    page.route("**/api/compact", slow)
    button = form.get_by_role("button", name="Compact", exact=True)
    button.click()
    form.get_by_text("T3 Code took long to answer; the compaction may still come").wait_for()
    assert button.get_attribute("aria-disabled") == "true"
    button.click(force=True)
    page.wait_for_timeout(300)
    assert len(asks) == 1, "a second compaction was asked while one may still come"
    page.set_viewport_size({"width": 400, "height": 900})
    no_findings(page)
    page.screenshot(path=shots / "compact-unsure-400.png")
    answers(page, "/api/thread", lambda said: said["context"].update(compactions=said["context"]["compactions"] + 1))
    poll(page)
    form.get_by_text("Compacted", exact=True).wait_for(timeout=12_000)
    assert button.get_attribute("aria-disabled") is None
    s.close()


def check_compact_now_is_only_on_the_accounts_own_thread(site: Callable[..., Site]) -> None:
    s = site(normal, page_world)
    page = s.beside("thread-bakery")
    page.locator(KNOWN).wait_for(timeout=12_000)
    assert page.locator("form.compact").count() == 0
    page = s.beside("thread-bakery", "acme")
    page.locator("form.compact").wait_for()


def check_a_long_path_keeps_its_file_name(site: Callable[..., Site], shots: Path) -> None:
    s, page = filled_in(site)
    opens(page, "Memory and notes")
    opens(page, "Memory files")
    page.set_viewport_size({"width": 400, "height": 900})
    page.wait_for_timeout(50)
    name = page.locator("#fills .name.cut", has=page.locator(".tail", has_text="/CLAUDE.md")).first
    full = str(s.vault.parent / "code/Shop-Site/CLAUDE.md")
    assert name.get_attribute("title") == full and name.text_content() == full, name.get_attribute("title")
    assert name.locator(".head").evaluate("el => el.scrollWidth > el.clientWidth"), "the path isn't cut"
    assert name.locator(".tail").evaluate("el => el.scrollWidth <= el.clientWidth && el.getBoundingClientRect().width > 0")
    shots_at(page, shots, "fills-path", (400,))


def check_midnight_names_the_day(site: Callable[..., Site]) -> None:
    s, page = working(site)
    page.wait_for_timeout(6_000)
    assert page.locator("#story h3").count() == 0
    page.context.clock.fast_forward(16 * 3_600_000)
    page.locator("#story h3", has_text="Yesterday").wait_for(timeout=15_000)


def check_equal_headings_and_equal_objectives(site: Callable[..., Site]) -> None:
    s, page = working(site)
    write_objectives(s.vault, "### Later\n", "### Phase\n- [ ] One\n- [ ] Twin\n\n### Phase\n- [ ] Two\n- [ ] Twin\n\n### Later\n")
    objective(page, "Two").wait_for(timeout=8_000)
    assert objective(page, "One").count() == objective(page, "Two").count() == 1 and objective(page, "Twin").count() == 2
    twice = page.get_by_text("This objective is there twice; change one of them in Obsidian.")
    objective(page, "Twin").nth(1).get_by_role("checkbox").click()
    twice.wait_for()
    assert page.get_by_text("This changed meanwhile.").count() == 0 and not objective(page, "Twin").nth(1).get_by_role("checkbox").is_checked()
    go(page, "#/")
    go(page, "#/thread")
    objective(page, "Twin").first.get_by_role("button", name="Change").click()
    page.get_by_role("button", name="Reword").click()
    assert twice.count() == 1 and page.locator(".edit").count() == 0


def check_another_thread_without_a_server_says_why(site: Callable[..., Site]) -> None:
    s, page = working(site)
    page.route("**/api/**", lambda route: route.abort())
    page.evaluate("location.hash = '#/thread/thread-garden'")
    page.get_by_text("This thread couldn't be loaded.").wait_for(timeout=3_000)
    assert "Erudition doesn't answer." in page.locator("#app").inner_text()
    page.unroute("**/api/**")
    page.get_by_role("button", name="Try again").click()
    title(page, "Plan the beds")
    s.trouble[:] = [text for text in s.trouble if "ERR_FAILED" not in text]


def check_compact_counts_from_when_it_is_pressed(site: Callable[..., Site]) -> None:
    """The thread compacted on its own while the box held the focus (and the
    page held its redraws for the typing): the compaction asked for after
    it isn't taken for done by that one. The answers are changed in the
    browser, standing in for a thread that compacted and goes on working."""
    s = site(normal, page_world)
    page = s.beside(GARDEN)
    form = page.locator("form.compact")
    form.wait_for()
    box = form.get_by_role("textbox", name="What the compaction should keep, if anything")
    box.click()
    page.keyboard.type("keep the bed sizes")
    form.evaluate("el => { el.dataset.held = 'yes'; }")
    turns = iter(range(1, 1_000))

    def compacted_and_working(said: dict) -> None:
        context = said["context"]
        context.update(compactions=context["compactions"] + 1, tokens=context["tokens"] + next(turns))
    answers(page, "/api/thread", compacted_and_working)
    for _ in range(2):
        with page.expect_response("**/api/thread", timeout=12_000):
            poll(page)
    page.wait_for_timeout(200)
    assert form.evaluate("el => el.dataset.held") == "yes", "the form was drawn again: its count isn't the old one"
    box.press("Enter")
    form.get_by_text("Compaction asked").wait_for()
    page.keyboard.press("Tab")
    for _ in range(2):
        with page.expect_response("**/api/thread", timeout=12_000):
            poll(page)
    page.wait_for_timeout(300)
    assert form.get_by_text("Compacted", exact=True).count() == 0, form.inner_text()


def check_a_pressed_setting_is_on_the_neutral_surface(site: Callable[..., Site]) -> None:
    """v18's bug sweep: a picked state is no accent (DIRECTION.md), so the
    pressed choice sits on the code surface, as a tag does."""
    for scheme in ("light", "dark"):
        s, page = opened_setup(site, scheme)
        tidy = control(page, "tidy, skill")
        on = tidy.locator("[aria-pressed=true]")
        assert style(on, "backgroundColor") == role_color(page, "--code-bg"), scheme
        assert [use for use in red_uses(page) if "segmented" in use["at"]] == [], scheme
        s.close()


# --- v19/05: the peek ---------------------------------------------------------


def check_a_note_in_the_story_opens_a_peek(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".change").wait_for()
    peeks(page, page.locator("#story li", has_text="Changed Oven").get_by_role("link"), "Oven", "It stays hot for an hour.")
    page.locator("summary", has_text="Read 4 notes").click()
    peeks(page, page.locator("#story details").get_by_role("link", name="Beds"), "Beds", "Two beds, each 3 m long.")


def check_a_peek_gives_the_focus_back_to_its_own_event(site: Callable[..., Site]) -> None:
    """The Story names one note in several events, and grows while the peek
    is open (v19/05, eval 5)."""
    logs: list[page_world.Transcript] = []

    def start(vault: Path) -> None:
        shop(vault)
        logs.append(talk(vault))
        for rel, tokens in ((OVEN, 89_000), ("01-Projects/Garden/Beds.md", 90_000)):
            logs[0].tool("mcp__my-notes__read_note", {"path": rel}, "x" * 400, tokens)
        save(vault, logs[0])

    s = site(start, page_world)
    page = s.beside(SHOP)
    runs = "[...document.querySelectorAll('#story summary')].map(el => el.textContent)"
    own_run = "document.activeElement.closest('details')?.querySelector('summary').textContent"

    def grows(rel: str, tokens: int, now: list[str]) -> None:
        logs[0].tool("mcp__my-notes__read_note", {"path": rel}, "x" * 400, tokens)
        save(s.vault, logs[0])
        page.wait_for_function(f"now => JSON.stringify({runs}) === now", arg=json.dumps(now, separators=(",", ":")), timeout=10_000)

    page.locator("summary", has_text="Read 4 notes").click()
    page.locator("summary", has_text="Read 2 notes").click()
    page.locator("#story details", has_text="Read 4 notes").get_by_role("link", name="Oven").click()
    peek_of(page).get_by_text("Clean the filter").wait_for()
    grows("01-Projects/Garden/Garden.md", 91_000, ["Read 3 notes", "Read 4 notes"])
    page.keyboard.press("Escape")
    assert focused(page).endswith(OVEN) and page.evaluate(own_run) == "Read 4 notes", (focused(page), page.evaluate(own_run))
    page.locator("#story details", has_text="Read 3 notes").get_by_role("link", name="Oven").click()
    peek_of(page).get_by_text("Clean the filter").wait_for()
    grows(TILES, 92_000, ["Read 4 notes", "Read 4 notes"])
    page.keyboard.press("Escape")
    assert focused(page).endswith(OVEN), focused(page)
    assert page.evaluate("document.activeElement.closest('details') === document.querySelector('#story details')"), "its twin in the older run has it"
    page.locator("#story li", has_text="Changed Oven").get_by_role("link").click()
    answers(page, "/api/thread", lambda said: said["story"].update(events=[one for one in said["story"]["events"] if one["kind"] == "started"]))
    poll(page)
    page.locator("#story li", has_text="Changed Oven").wait_for(state="detached", timeout=10_000)
    page.keyboard.press("Escape")
    assert focused(page) == "title", focused(page)


TILES = "01-Projects/Bakery/Tiles.md"
"""A note no other event of the Story names."""


def check_a_lone_read_that_became_a_run_gives_its_fold_the_focus(site: Callable[..., Site]) -> None:
    """The peek's link is then behind the closed fold's line."""
    s = site(shop, page_world)
    log = talk(s.vault)
    log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 400, 89_000)
    save(s.vault, log)
    page = s.beside(SHOP)
    page.locator("#story li", has_text="Read Oven").first.get_by_role("link").click()
    peek_of(page).get_by_text("Clean the filter").wait_for()
    log.tool("mcp__my-notes__read_note", {"path": "01-Projects/Garden/Beds.md"}, "x" * 400, 90_000)
    save(s.vault, log)
    page.locator("#story summary", has_text="Read 2 notes").wait_for(timeout=10_000)
    page.keyboard.press("Escape")
    assert page.evaluate("document.activeElement.textContent") == "Read 2 notes", focused(page)


# --- v20/03: how it got here ----------------------------------------------------

INPUTS = "\n### Inputs\n- always: [[Oven]], the heat\n- when planning, version: `specs/board.md`, `specs/vN/plan.md`\n"
HINTED = '[[Bakery]] declares for "planning": `specs/board.md`. Read what you need.'
BEDS = "01-Projects/Garden/Beds.md"
HOW, WHAT = "How it got here", "What fills it"


def attach(log: page_world.Transcript, **attachment: object) -> None:
    log.add("attachment", attachment=attachment)


def hook_said(log: page_world.Transcript, event: str, text: str) -> None:
    attach(log, type="hook_additional_context", hookName=event, hookEvent=event, content=[text])


def led(vault: Path) -> page_world.Transcript:
    """A session on the Bakery with one item of each cause: what a hook, a
    hint of Erudition's and nothing named, and a skill followed."""
    log = page_world.Transcript(TALK, vault.parent / "code" / "Shop-Site")
    hook_said(log, "SessionStart", "Start with [[Oven]].")
    log.prompt("Plan the holiday menu and its prices")
    log.title("Order form and prices")
    hook_said(log, "UserPromptSubmit", HINTED)
    hook_said(log, "UserPromptSubmit", f"For this: {BEDS}")
    log.tool("Bash", {"command": "cat specs/board.md"}, "x" * 4_000, 20_000)
    log.tool("mcp__my-notes__read_note", {"path": BEDS}, "x" * 8_000, 23_000)
    log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 8_000, 28_000)
    log.tool("Bash", {"command": "grep -n cake menu.py form.py cakes.py"}, "x" * 8_000, 33_000)
    log.tool("Skill", {"skill": "tidy"}, "Launching skill: tidy", 38_000)
    log.add("assistant", attributionSkill="tidy", message={"model": page_world.MODEL, "usage": {"input_tokens": 38_100},
            "content": [{"type": "tool_use", "id": "toolu_make", "name": "Bash", "input": {"command": "make"}}]})
    log.add("user", message={"content": [{"type": "tool_result", "tool_use_id": "toolu_make", "content": "x" * 8_000}]})
    log.prompt("And the photos")
    log.tool("Read", {"file_path": "specs/v2/plan.md"}, "x" * 8_000, 41_000)
    log.tool("Read", {"file_path": "specs/v2/plan.md"}, "x" * 8_000, 45_000)
    for n in range(3):
        log.tool("Read", {"file_path": f"photo-{n}.txt"}, "x" * 40, 49_000 + 60 * n)
    log.tool("Edit", {"file_path": str(vault / BAKERY), "old_string": "a", "new_string": "b"}, "x" * 8_000, 49_180)
    log.add("assistant", message={"model": page_world.MODEL, "content": [{"type": "text", "text": "The photos are in."}], "usage": {"input_tokens": 53_000}})
    return log


def led_world(vault: Path) -> None:
    shop(vault)
    write_objectives(vault, "- [[Oven]]\n", f"- [[Oven]]\n{INPUTS}")
    save(vault, led(vault))


def how_open(site: Callable[..., Site], scheme: str = "light", world: Callable[[Path], None] = led_world) -> tuple[Site, Page]:
    s = site(world, page_world, color_scheme=scheme)
    page = s.beside(SHOP)
    page.locator(KNOWN).wait_for(timeout=12_000)
    page.get_by_role("button", name=HOW).click()
    page.locator(".how .turn").first.wait_for()
    return s, page


def told_rows(page: Page, turn: int = 0) -> list[tuple[str, str]]:
    """Each item of a turn as its name, a path in one piece, with how often it
    came in, and what stands under it."""
    named = """line => [line.querySelector('.name').title || line.querySelector('.name').textContent, line.querySelector('.times')?.textContent]
        .filter(Boolean).join(' ')"""
    return [(item.locator(":scope > .line").evaluate(named), squeeze(" ".join(inner_texts(item.locator(":scope > .why")))))
            for item in page.locator(".how .turn").nth(turn).locator(":scope > .tree > li").all()]


def turn_heads(page: Page) -> list[str]:
    return [squeeze(text) for text in inner_texts(page.locator(".how .turn > .line"))]


def opened(page: Page, name: str) -> None:
    page.locator(".how .turn").filter(has=page.locator(".group .name", has_text=name)).locator(":scope > .line .twisty").click()


NEWEST = [("Read \u00b7 ./specs/v2/plan.md \u00d72", "the model \u00b7 declared: when planning, version"),
          ("Edit \u00b7 01-Projects/Bakery/Bakery.md", "the model"), ("The rest (6)", "")]
FIRST = [("Your prompt \u00b7 Plan the holiday menu and its prices", "you"), ("UserPromptSubmit \u00d72", "hook: UserPromptSubmit"),
         ("cat \u00b7 board.md", "the model \u00b7 hinted by Erudition \u00b7 declared: when planning, version"),
         ("01-Projects/Garden/Beds.md", "the model \u00b7 \u2248 likely from hook: UserPromptSubmit"),
         ("01-Projects/Bakery/Oven.md", "the model \u00b7 \u2248 likely from hook: SessionStart \u00b7 declared: always"),
         ("grep \u00b7 3 files", "the model"), ("Bash \u00b7 make", "the model, following tidy"), ("The rest (5)", "")]
"""What stands in the two prompts' turns of `led`, small items folded."""


def check_how_it_got_here(site: Callable[..., Site]) -> None:
    """The turns, the newest first and open; each item with what brought it
    in, a guess marked as one and a hint of Erudition's said without the
    mark. A turn's tokens are those of its items."""
    s, page = how_open(site)
    assert page.locator("#fills h2").inner_text().upper() == HOW.upper() and page.get_by_role("button", name=HOW).count() == 0
    assert [head.split(" ", 1)[1].split(" item")[0] for head in turn_heads(page)] == [
        "You: And the photos 8", "You: Plan the holiday menu and its prices 12", "The thread started 1"], turn_heads(page)
    toggles = page.locator(".how .turn > .line .twisty")
    assert [toggle.get_attribute("aria-expanded") for toggle in toggles.all()] == ["true", "false", "false"]

    assert told_rows(page, 0) == NEWEST, told_rows(page, 0)
    assert page.locator(".how a", has_text="plan.md").count() == 0, "a file of the repo is no note"
    opened(page, "Plan the holiday")
    assert told_rows(page, 1) == FIRST, told_rows(page, 1)
    for turn in page.locator(".how .turn").all()[:2]:
        parts = turn.locator(":scope > .tree > li > .line").evaluate_all("lines => lines.map(line => Number(line.dataset.tokens))")
        assert sum(parts) == int(turn.locator(":scope > .line").get_attribute("data-tokens") or 0) > 0, parts
    page.locator(".how .twisty", has_text="grep").click()
    files = page.locator(".how li", has=page.locator(".twisty", has_text="grep")).last.locator(":scope > .tree .name")
    assert inner_texts(files) == ["./menu.py", "./form.py", "./cakes.py"] and files.first.locator(".head").count() == 0, inner_texts(files)
    opened(page, "And the photos")
    assert told_rows(page, 0) == [] and told_rows(page, 1) == FIRST, "a turn a person folded stays folded"
    said = squeeze(page.locator(".how .key").inner_text())
    assert said == ("\u2248 is Erudition's guess: a file named earlier is likely what led there. What a subagent read stays in its own window."), said


def check_a_note_in_how_it_got_here_opens_a_peek(site: Callable[..., Site]) -> None:
    s, page = how_open(site)
    opened(page, "Plan the holiday")
    peeks(page, page.locator(".how .turn").nth(1).get_by_role("link", name=OVEN), "Oven", "It stays hot for an hour.")
    assert page.locator(".how a", has_text="plan.md").count() == 0, "a repo file is a link"


def check_a_file_nobody_can_place_is_only_a_name(site: Callable[..., Site], shots: Path) -> None:
    """What a command read under another person's home, and a Read of a
    drive that isn't named: the Story and "How it got here" say the name,
    with no folder and no link, though the vault has a note `Oven.md`
    (v21/04)."""
    def world(vault: Path) -> None:
        led_world(vault)
        log = led(vault)
        log.tool("Bash", {"command": f"cat '~me/{OVEN}'"}, "x" * 8_000, 57_000)
        log.tool("Read", {"file_path": "\\Users\\lost.md"}, "x" * 8_000, 61_000)
        save(vault, log)

    _, page = how_open(site, world=world)
    assert told_rows(page)[-3:-1] == [
        ('cat \u00b7 "Oven.md"', "the model \u00b7 \u2248 likely from hook: SessionStart"), ("Read \u00b7 \\Users\\lost.md", "the model")], told_rows(page)
    assert page.locator(".how .turn").first.get_by_role("link").count() == 1, "only the note that was edited has a link"
    page.locator("#story summary").first.click()
    rows = page.locator("#story details[open] li")
    assert [squeeze(text) for text in inner_texts(rows)][:2] == ["lost.md", "Oven.md"], inner_texts(rows)
    assert rows.get_by_role("link").count() == 0
    page.locator("#story").screenshot(path=shots / "files-without-a-place.png")


def check_swapping_what_fills_it_keeps_the_page_where_it_is(site: Callable[..., Site]) -> None:
    """There and back by keyboard: the panel is the same, the page doesn't
    scroll and the button keeps the focus. The choice outlives a reload."""
    s = site(led_world, page_world)
    for width in (1280, 400):
        page = s.beside(SHOP)
        page.set_viewport_size({"width": width, "height": 600})
        page.locator(KNOWN).wait_for(timeout=12_000)
        page.wait_for_timeout(300)
        panel = page.locator(".thread-panel").inner_text()
        page.get_by_role("button", name=HOW).focus()
        page.evaluate("scrollTo(0, document.querySelector('#fills').getBoundingClientRect().top + scrollY - 40)")
        before = page.evaluate("[scrollY, document.querySelector('#fills').getBoundingClientRect().top]")
        for name, other in ((HOW, WHAT), (WHAT, HOW), (HOW, WHAT)):
            assert focused(page) == "how"
            page.keyboard.press("Enter")
            page.get_by_role("button", name=other, exact=True).wait_for()
            page.locator(".how .turn" if name == HOW else "#fills .free").first.wait_for()
            now = page.evaluate("[scrollY, document.querySelector('#fills').getBoundingClientRect().top]")
            assert now == before and page.locator(".thread-panel").inner_text() == panel, (width, name, before, now)
        toggle = page.locator(".how .twisty", has_text="Plan the holiday")
        toggle.focus()
        page.keyboard.press("Enter")
        assert page.locator(".how .twisty", has_text="Plan the holiday").get_attribute("aria-expanded") == "true" and focused(page).startswith("how prompt")
        page.reload()
        page.locator(".how .turn").first.wait_for(timeout=12_000)
        page.close()


def check_how_it_got_here_is_asked_once_a_change(site: Callable[..., Site]) -> None:
    """Never while "What fills it" shows, then once when it is swapped in and
    once for each change of the thread, at least five seconds apart by the
    browser's clock: a loaded machine tells this process of a request late.
    The page counts from when it wants to ask, and proves the server first, so
    a question's time is that of the proof before it. The last change is
    written once the swap's own question was answered: the page looks each
    second, so it may know of an earlier one when the swap comes."""
    s = site(led_world, page_world)
    page = s.beside(SHOP)
    asked: list[Request] = []
    proofs: list[Request] = []
    page.on("requestfinished", lambda request: (asked if request.url.endswith("/api/load-tree") else proofs if request.url.endswith("/api/hello") else []).append(request))

    def apart() -> list[float]:
        at, proven = ([one.timing["startTime"] / 1_000 for one in them] for them in (asked, proofs))
        return [round(after - max(one for one in proven if one <= first), 2) for first, after in zip(at, at[1:], strict=False)]

    page.locator(KNOWN).wait_for(timeout=12_000)
    log = led(s.vault)
    log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 400, 54_000)
    save(s.vault, log)
    page.wait_for_timeout(6_000)
    assert asked == [], "asked while it doesn't show"
    page.get_by_role("button", name=HOW).click()
    page.locator(".how .turn").first.wait_for()
    page.wait_for_timeout(11_000)
    assert len(asked) == 1, asked
    for n in range(4):
        log.tool("mcp__my-notes__read_note", {"path": BEDS}, "x" * 4_000, 56_000 + 2_000 * n)
        save(s.vault, log)
        page.wait_for_timeout(1_500)
    page.wait_for_timeout(11_000)
    assert 2 <= len(asked) <= 4 and min(apart()) >= 4.9, apart()
    assert page.locator(".how .turn").first.locator("a", has_text="Beds").count() == 1
    page.get_by_role("button", name=WHAT).click()
    count = len(asked)
    log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 400, 70_000)
    save(s.vault, log)
    page.wait_for_timeout(6_500)
    assert len(asked) == count, "asked after it was swapped out"
    page.get_by_role("button", name=HOW).click()
    soon(page, lambda: len(asked) == count + 1)
    log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 400, 72_000)
    save(s.vault, log)
    page.wait_for_timeout(9_000)
    assert len(asked) == count + 2 and apart()[-1] >= 4.9, ("a poll soon after the swap", apart())


def check_how_it_got_here_is_asked_again_when_the_agent_starts(site: Callable[..., Site]) -> None:
    """A prompt just sent is in it before its first answer changes the
    context's size."""
    s, page = how_open(site)
    log = led(s.vault)
    log.prompt("Now the invoices")
    save(s.vault, log)
    answers(page, "/api/thread", lambda said: said.update(thread_state="working"))
    poll(page)
    page.locator(".how .turn", has_text="You: Now the invoices").wait_for(timeout=12_000)


def check_the_states_of_how_it_got_here(site: Callable[..., Site]) -> None:
    s = site(led_world, page_world)
    page = s.beside(SHOP)
    held: list[Route] = []
    page.route("**/api/load-tree", held.append)
    page.locator(KNOWN).wait_for(timeout=12_000)
    page.get_by_role("button", name=HOW).click()
    page.get_by_text("Reading how it got here\u2026").wait_for()
    soon(page, lambda: len(held) == 1)
    held.pop().fulfill(status=500, json={"error": "The transcript can't be read"})
    page.get_by_text("How it got here couldn't be read.").wait_for()
    assert page.get_by_text("The transcript can't be read.").count() == 1
    page.get_by_role("button", name="Try again").click()
    page.get_by_text("Reading how it got here\u2026").wait_for(timeout=1_000)
    soon(page, lambda: len(held) == 1)
    held.pop().fulfill(status=500, json={"error": "The transcript can't be read"})
    page.get_by_text("How it got here couldn't be read.").wait_for()
    page.get_by_role("button", name=WHAT).click()
    page.locator("#fills .free").wait_for()
    page.get_by_role("button", name=HOW).click()
    page.get_by_text("Reading how it got here\u2026").wait_for(timeout=1_000)
    soon(page, lambda: len(held) == 1)
    held.pop().continue_()
    page.locator(".how .turn").first.wait_for()
    s.trouble[:] = [text for text in s.trouble if "500" not in text]
    answers(page, "/api/thread", lambda said: said["context"].update(messages=None))
    poll(page)
    page.locator(".how").wait_for(state="detached", timeout=8_000)
    assert page.locator("#fills h2").inner_text().upper() == WHAT.upper() and page.get_by_role("button", name=HOW).count() == 0


def check_how_it_got_here_says_what_started_a_turn_and_what_it_leaves_out(site: Callable[..., Site]) -> None:
    """43 turns, the newest four a relayed message with 70 files read, a
    background task's report, one with no words of its own and a notice that
    T3 Code wrote."""
    def long(vault: Path) -> page_world.Transcript:
        log = led(vault)
        for n in range(37):
            log.prompt(f"Step {n}")
        log.prompt("Pull request #4 (https://example.com/pull/4) was closed without merging, so T3 Code stopped watching it.")
        attach(log, type="queued_command", prompt="<task-notification>\n<task-id>a1</task-id>\n</task-notification>",
               commandMode="task-notification", origin={"kind": "task-notification"})
        attach(log, type="queued_command", prompt="<task-notification>\n<summary>The oven is hot</summary>\n</task-notification>",
               commandMode="task-notification", origin={"kind": "task-notification"})
        log.prompt('[T3 Code: the agent in T3 thread "Photos" sent this message, not the user.]\n\nRead them all.')
        for n in range(70):
            log.tool("Read", {"file_path": f"photo-{n}.txt"}, "x" * 4_000, 54_000 + 1_000 * n)
        return log

    s, page = how_open(site, world=lambda vault: (led_world(vault), save(vault, long(vault)))[0])
    heads = [head.split(" ", 1)[1].split(" item")[0].rsplit(" ", 1)[0] for head in turn_heads(page)]
    assert heads[:5] == ["Another thread: Photos", "Background task: The oven is hot", "Background task",
                         "T3 Code: Pull request #4 (https://example.com/pull/4) was closed wit\u2026", "You: Step 36"], heads[:5]
    assert len(heads) == 40, len(heads)
    assert page.locator(".how .turn").first.get_by_text("12 more not listed", exact=True).count() == 1, page.locator(".how .turn").first.inner_text()[-200:]
    assert page.locator(".how").get_by_text("4 earlier turns not listed", exact=True).count() == 1


def check_how_it_got_here_is_of_the_thread_that_shows(site: Callable[..., Site]) -> None:
    """An answer that comes once another thread shows is not drawn there,
    and nothing more is asked for a thread that was left, though it changed
    while its answer was on the way."""
    s = site(normal, page_world)
    page = s.page
    held: list[Route] = []
    go(page, "#/thread/thread-bakery")
    page.locator(KNOWN).wait_for(timeout=12_000)
    page.route("**/api/load-tree", held.append)
    page.get_by_role("button", name=HOW).click()
    soon(page, lambda: len(held) == 1)
    go(page, "#/thread/thread-garden")
    soon(page, lambda: len(held) == 2)
    of = [route.request.post_data_json["thread"] for route in held]
    assert of == ["thread-bakery", "thread-garden"], of
    late = {"turns": [{"at": "", "kind": "prompt", "text": "Of the thread that was left", "tokens": 5, "source": "estimate", "count": 1, "more": 0,
                       "items": [{"name": "Your prompt", "kind": "prompt", "tokens": 5, "times": 1, "by": "person"}]}], "earlier": 0, "compactions": 0}
    held[0].fulfill(json={"tree": late})
    page.wait_for_timeout(500)
    assert page.get_by_text("Of the thread that was left").count() == 0 and page.get_by_text("Reading how it got here\u2026").count() == 1
    held[1].fulfill(json={"tree": late})
    page = s.beside("thread-bakery")
    page.locator(KNOWN).wait_for(timeout=12_000)
    held.clear()
    page.route("**/api/load-tree", held.append)
    page.get_by_role("button", name=HOW).click()
    soon(page, lambda: len(held) == 1)
    answers(page, "/api/thread", lambda said: said["context"].update(tokens=said["context"]["tokens"] + 1_000))
    with page.expect_response(lambda answer: answer.url.endswith("/api/thread"), timeout=12_000):
        poll(page)
    page.wait_for_timeout(300)
    go(page, "#/memories")
    held[0].fulfill(json={"tree": late})
    page.wait_for_timeout(7_000)
    assert len(held) == 1, [route.request.post_data_json for route in held]


def check_a_file_of_windows_in_how_it_got_here_is_no_link(site: Callable[..., Site]) -> None:
    s = site(led_world, page_world)
    page = s.beside(SHOP)
    page.locator(KNOWN).wait_for(timeout=12_000)
    windows = ["C:\\code\\plan.md", "D:/code/plan.md", "\\\\nas\\code\\plan.md"]

    def of_windows(said: dict) -> None:
        said["tree"]["turns"] = said["tree"]["turns"][:1]
        said["tree"]["turns"][0]["items"] = [{"name": "Read", "kind": "file", "tokens": 4_000, "times": 1, "by": "model", "target": path, "target_kind": "path"}
                                             for path in [*windows, BEDS]]

    answers(page, "/api/load-tree", of_windows)
    page.get_by_role("button", name=HOW).click()
    page.locator(".how .turn").first.wait_for()
    assert [link.get_attribute("href") for link in page.locator(".how a").all()] == [f"#/note/{BEDS}"]
    assert page.locator(".how .turn .tree > li").count() == 4


def check_how_it_got_here_after_a_compaction_and_before_an_answer(site: Callable[..., Site]) -> None:
    """Just compacted: one turn with the summary and what came back. Then a
    picture sent without a word stands alone in its turn, and the turn
    before it stays the open one."""
    def compacted(vault: Path) -> page_world.Transcript:
        log = led(vault)
        log.compaction(167_000, 12_000)
        log.add("user", isCompactSummary=True, message={"role": "user", "content": "The menu so far. " * 200})
        attach(log, type="date", date="2026-03-10")
        return log

    s, page = how_open(site, world=lambda vault: (led_world(vault), save(vault, compacted(vault)))[0])
    assert [head.split(" ", 1)[1].split(" \u2248")[0] for head in turn_heads(page)] == ["After the compaction 2 items 852"], turn_heads(page)
    assert told_rows(page)[0][0].startswith("Compaction summary") and told_rows(page)[0][1] == "Claude Code", told_rows(page)
    log = compacted(s.vault)
    log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 4_000, 20_000)
    log.add("assistant", message={"model": page_world.MODEL, "content": [], "usage": {"input_tokens": 22_000}})
    log.add("user", promptSource="sdk", message={"role": "user", "content": [{"type": "image", "source": {"data": ""}}]})
    save(s.vault, log)
    page.locator(".how .turn", has_text="You: an image").wait_for(timeout=12_000)
    assert [toggle.get_attribute("aria-expanded") for toggle in page.locator(".how .turn > .line .twisty").all()] == ["false", "true"]
    opened(page, "You: an image")
    assert told_rows(page) == [("Image", "you")], told_rows(page)


def check_an_account_reads_no_text_in_how_it_got_here(site: Callable[..., Site]) -> None:
    """acme's own thread, which read a note of the Garden's: "You" without
    the prompt, and "a vault note" that is no link."""
    s = site(normal, page_world)
    page = s.beside("thread-bakery", "acme")
    page.get_by_role("button", name=HOW).click()
    page.locator(".how .turn").first.wait_for()
    assert {re.sub(r"^\d\d:\d\d (.*?) \d+ items?.*$", r"\1", head) for head in turn_heads(page)} == {"You", "The thread started"}, turn_heads(page)
    for toggle in page.locator(".how .turn > .line .twisty[aria-expanded=false]").all()[::-1]:
        toggle.click()
    for rest in page.locator(".how .rest .twisty").all():
        rest.click()
    text = page.locator(".how").inner_text()
    assert "a vault note" in text and not [words for words in ("order form", "Garden", "And step") if words in text], text
    assert {link.get_attribute("href") for link in page.locator(".how a").all()} == {f"#/note/{OVEN}"}


LONG_CALL = "Read every order of the last nine years and say which cakes were asked for in the week before a holiday, and by whom " * 3


def delegating(vault: Path) -> page_world.Transcript:
    """A session with a subagent of each kind in its last two turns, their
    results far smaller than the file it read beside them. One is in the
    background, one stands still since long, and one is a skill's."""
    log = led(vault)
    log.prompt("Look into the rest")
    log.tool("Read", {"file_path": "every-order.txt"}, "x" * 40_000, 53_900)
    for says in ("Survey the forms", LONG_CALL, "Read every photo"):
        log.tool("Agent", {"description": says, "prompt": "p"}, "x" * 100, 64_000)
    page_world.called(log, "toolu_skill", "Skill", {"skill": "tidy"}, "x" * 100, 64_050, {"status": "forked", "agentId": "j", "commandName": "tidy"})
    page_world.launched(log, "toolu_oven", "h", "Look at the oven", tokens=64_100)
    log.add("assistant", timestamp="2026-03-10T07:05:00.000Z", message={"model": page_world.MODEL, "usage": {"input_tokens": 64_200}, "content": [
        {"type": "tool_use", "id": "toolu_gone", "name": "Agent", "input": {"description": "Count the trays", "prompt": "p"}}]})
    log.add("assistant", message={"model": page_world.MODEL, "usage": {"input_tokens": 64_300}, "content": [
        {"type": "tool_use", "id": "toolu_open", "name": "Agent", "input": {"description": "Taste them all", "prompt": "p"}}]})
    return log


def subagents_world(vault: Path) -> None:
    led_world(vault)
    log = delegating(vault)
    save(vault, log)
    transcript, code = vault.parent / f"home/.claude/projects/-code/{TALK}.jsonl", vault.parent / "code/Shop-Site"
    calls = [f"toolu_{log.calls - n}" for n in (2, 1, 0)]
    loaded = [code / "CLAUDE.md", vault / "Memory/style.md"]
    page_world.subagent(transcript, "a", code, [code / "menu.py", vault / OVEN, vault / BEDS], calls[0], 163_000, loaded=loaded, description="Survey the forms")
    page_world.subagent(transcript, "b", code, [], calls[1], 0, description=LONG_CALL)
    page_world.subagent(transcript, "c", code, [code / f"photos/{n:02}.txt" for n in range(63)], calls[2], 40_000, description="Read every photo")
    page_world.subagent(transcript, "d", code, [code / "form.py"], "toolu_open", 9_400, description="Taste them all")
    starts = page_world.Transcript(TALK, code)
    starts.base = {**starts.base, "isSidechain": True}
    starts.add("assistant", message={"model": page_world.MODEL, "content": [{"type": "tool_use", "id": "toolu_deep", "name": "Agent", "input": {}}]})
    with (transcript.with_suffix("") / "subagents/agent-a.jsonl").open("a", encoding="utf-8", newline="\n") as file:
        file.write(starts.lines[0] + "\n")
    page_world.subagent(transcript, "e", code, [code / "cakes.py"], "toolu_deep", 21_000, description=f"Deeper: {LONG_CALL}")
    page_world.subagent(transcript, "f", code, [code / "old.py"], "toolu_nobody", 7_000, description="Asked by nobody")
    page_world.subagent(transcript, "g", code, [], "", 3_000, loaded=[*loaded, *(code / f"rules/{n:02}.md" for n in range(61))])
    page_world.subagent(transcript, "h", code, [code / "oven.py"], "toolu_oven", 31_000)
    stands = page_world.subagent(transcript, "i", code, [code / "trays.py"], "toolu_gone", 11_000)
    os.utime(stands, (ui_world.NOW.timestamp() - 40 * 60,) * 2)
    called_at = next(json.loads(line)["timestamp"] for line in log.lines if "toolu_skill" in line)
    began_at(page_world.subagent(transcript, "j", code, [code / "shelf.py"], "", 12_000), called_at)


def began_at(transcript: Path, when: str) -> None:
    """Has a made-up transcript begin at this time in place of 07:00."""
    text = transcript.read_text(encoding="utf-8")
    transcript.write_text(text.replace("2026-03-10T07:00:00.000Z", when), encoding="utf-8", newline="\n")


def windows_of(page: Page, name: str) -> list[str]:
    """What stands under a subagent's row of its own window and those of the
    subagents that it started."""
    return [squeeze(text) for text in inner_texts(subagent_row(page, name).locator(":scope > .own"))]


def under(page: Page, name: str) -> str:
    """The line under a subagent's row: what brought it, and how it stands."""
    return squeeze(subagent_row(page, name).locator(":scope > .why").inner_text())


def subagent_row(page: Page, name: str) -> Locator:
    return page.locator(".how .turn .tree > li").filter(has=page.locator(":scope > .line .name", has_text=name)).first


def check_a_subagents_row_has_its_own_window(site: Callable[..., Site]) -> None:
    """Under what it gave back: how full it got and what it read, which opens
    on the files. One at work stands in the turn that started it. Other small
    items of their turn are in "the rest", and none of them is."""
    s, page = how_open(site, world=subagents_world)
    assert page.locator(".how .turn").first.locator(":scope > .tree > .rest").count() == 1, "what is small folds in this turn"
    assert windows_of(page, "Survey the forms") == ["its own window: 163k tokens at most, read 3 files",
                                                    squeeze(f"Deeper: {LONG_CALL}: 21k tokens at most, read 1 file")]
    assert windows_of(page, "Read every order") == ["its own window: no answer yet, read no file"]
    assert subagent_row(page, "Read every order").locator(".twisty").count() == 0, "nothing to open"
    row = subagent_row(page, "Survey the forms")
    row.locator(":scope > .own .twisty").first.click()
    files = subagent_row(page, "Survey the forms").locator(":scope > .own-files")
    assert [Path(name).name for name in inner_texts(files.locator(".name"))] == ["menu.py", "Oven.md", "Beds.md", "CLAUDE.md", "style.md"]
    assert [squeeze(text) for text in inner_texts(files.locator("li:has(.why) .why"))] == ["Claude Code"] * 2 and files.locator("li").nth(2).locator(".why").count() == 0
    peeks(page, files.get_by_role("link", name=OVEN), "Oven", "It stays hot for an hour.")
    subagent_row(page, "Read every photo").locator(":scope > .own .twisty").click()
    many = subagent_row(page, "Read every photo").locator(":scope > .own-files")
    assert many.locator("li").count() == 60 and many.get_by_text("3 more not listed", exact=True).count() == 1
    assert under(page, "Taste them all") == "still running" and under(page, "Look at the oven") == "the model \u00b7 still running"
    assert under(page, "Count the trays") == "no end known" and under(page, "Survey the forms") == "the model"
    assert windows_of(page, "Skill \u00b7 tidy") == ["its own window: 12k tokens at most, read 1 file"]
    assert windows_of(page, "Taste them all") == ["its own window: 9k tokens at most, read 1 file"]
    assert page.locator(".how .turn").first.locator(":scope > .tree > li").last.locator(".name").first.inner_text() == "Agent \u00b7 Taste them all"
    assert page.locator(".how > *").last.get_attribute("class") == "small muted key"
    others = page.locator(".how .others")
    assert squeeze(others.inner_text()) == "Other subagents 2", others.inner_text()
    others.locator(".twisty").first.click()
    alone = [squeeze(text) for text in inner_texts(others.locator(".tree > li"))]
    assert alone == ["general-purpose its own window: 3k tokens at most, read no file, 63 loaded by Claude Code",
                     "Asked by nobody its own window: 7k tokens at most, read 1 file"], alone
    before = page.locator(".how .turn").nth(1).locator(":scope > .line .twisty")
    assert before.get_attribute("aria-expanded") == "false", "the turn before the newest stands open"


def check_a_subagent_at_work_goes_on_in_an_open_view(site: Callable[..., Site]) -> None:
    """While the session waits for two, its own transcript stands still: one
    subagent reads on, the other writes its first line. Then both end."""
    log: list[page_world.Transcript] = []

    def world(vault: Path) -> None:
        led_world(vault)
        log.append(led(vault))
        log[0].prompt("Look into the rest")
        log[0].add("assistant", message={"model": page_world.MODEL, "usage": {"input_tokens": 54_300}, "content": [
            {"type": "tool_use", "id": f"toolu_{name}", "name": "Agent", "input": {"description": says, "prompt": "p"}}
            for name, says in (("grows", "Taste them all"), ("comes", "Count them all"))]})
        save(vault, log[0])
        works(vault, "grows", 1, 9_000)

    def works(vault: Path, name: str, files: int, tokens: int) -> None:
        code = vault.parent / "code/Shop-Site"
        page_world.subagent(vault.parent / f"home/.claude/projects/-code/{TALK}.jsonl", name, code, [code / f"cake-{n}.txt" for n in range(files)],
                            f"toolu_{name}", tokens)

    s, page = how_open(site, world=world)
    asked = requests_of(page)
    assert windows_of(page, "Taste them all") == ["its own window: 9k tokens at most, read 1 file"]
    assert windows_of(page, "Count them all") == [] and squeeze(subagent_row(page, "Count them all").locator(":scope > .why").inner_text()) == "still running"
    page.wait_for_timeout(16_000)
    assert [path for _, path in asked].count("/api/load-tree") == 0, "asked for, though nothing moved"
    answers(page, "/api/thread", lambda document: document["subagents"].update(moving=1))
    poll(page)
    soon(page, lambda: [path for _, path in asked].count("/api/load-tree") == 1)
    page.unroute_all(behavior="ignoreErrors")
    works(s.vault, "grows", 40, 120_000)
    page.locator(".how .own", has_text="120k tokens at most, read 40 files").wait_for(timeout=18_000)
    works(s.vault, "comes", 2, 7_000)
    page.locator(".how .own", has_text="7k tokens at most, read 2 files").wait_for(timeout=18_000)
    assert page.locator(".how .why", has_text="still running").count() == 2
    log[0].add("user", message={"content": [{"type": "tool_result", "tool_use_id": f"toolu_{name}", "content": "x" * 4_000} for name in ("grows", "comes")]})
    log[0].add("assistant", message={"model": page_world.MODEL, "content": [], "usage": {"input_tokens": 60_000}})
    save(s.vault, log[0])
    page.locator(".how .why", has_text="still running").first.wait_for(state="detached", timeout=15_000)
    assert windows_of(page, "Taste them all") == ["its own window: 120k tokens at most, read 40 files"] and page.locator(".how .why", has_text="still running").count() == 0


def check_a_subagent_in_the_background_goes_on_in_an_open_view(site: Callable[..., Site]) -> None:
    """Its call was answered at once and the session stands idle: its numbers
    follow all the same, until its end is reported."""
    log: list[page_world.Transcript] = []

    def works(vault: Path, files: int, tokens: int) -> None:
        code = vault.parent / "code/Shop-Site"
        page_world.subagent(vault.parent / f"home/.claude/projects/-code/{TALK}.jsonl", "a", code, [code / f"cake-{n}.txt" for n in range(files)], "toolu_a", tokens)

    def world(vault: Path) -> None:
        led_world(vault)
        log.append(led(vault))
        log[0].prompt("Look into the rest")
        page_world.launched(log[0], "toolu_a", "a", "Taste them all", tokens=54_000)
        log[0].add("assistant", message={"model": page_world.MODEL, "content": [{"type": "text", "text": "It is on its way."}], "usage": {"input_tokens": 54_300}})
        save(vault, log[0])
        works(vault, 1, 9_000)

    s, page = how_open(site, world=world)
    assert under(page, "Taste them all") == "the model \u00b7 still running"
    assert windows_of(page, "Taste them all") == ["its own window: 9k tokens at most, read 1 file"]
    works(s.vault, 60, 150_000)
    page.locator(".how .own", has_text="150k tokens at most, read 60 files").wait_for(timeout=18_000)
    assert under(page, "Taste them all") == "the model \u00b7 still running"
    page_world.ends(log[0], "a", "toolu_a")
    save(s.vault, log[0])
    page.locator(".how .why", has_text="still running").wait_for(state="detached", timeout=15_000)
    turn = page.locator(".how .turn").nth(1)
    if turn.locator(":scope > .line .twisty").get_attribute("aria-expanded") == "false":
        turn.locator(":scope > .line .twisty").click()
    assert under(page, "Taste them all") == "the model" and windows_of(page, "Taste them all") == ["its own window: 150k tokens at most, read 60 files"]


def check_one_of_two_subagents_ends_while_the_other_stands_still(site: Callable[..., Site]) -> None:
    """The session writes the one's result and waits on for the other: its
    context has the same size, and no file of a subagent grew."""
    log: list[page_world.Transcript] = []

    def world(vault: Path) -> None:
        led_world(vault)
        log.append(led(vault))
        log[0].prompt("Look into the rest")
        log[0].add("assistant", message={"model": page_world.MODEL, "usage": {"input_tokens": 54_300}, "content": [
            {"type": "tool_use", "id": f"toolu_{name}", "name": "Agent", "input": {"description": says, "prompt": "p"}}
            for name, says in (("a", "Taste them all"), ("b", "Count them all"))]})
        save(vault, log[0])
        for name in ("a", "b"):
            page_world.subagent(vault.parent / f"home/.claude/projects/-code/{TALK}.jsonl", name, vault.parent / "code/Shop-Site", [], f"toolu_{name}", 9_000)

    s, page = how_open(site, world=world)
    assert under(page, "Taste them all") == under(page, "Count them all") == "still running"
    log[0].add("user", message={"content": [{"type": "tool_result", "tool_use_id": "toolu_a", "content": "x" * 4_000}]}, toolUseResult={"agentId": "a"})
    save(s.vault, log[0])
    page.locator(".how .why", has_text="still running").nth(1).wait_for(state="detached", timeout=15_000)
    assert under(page, "Count them all") == "still running"


def check_subagents_from_before_the_last_compaction_are_one_line(site: Callable[..., Site], shots: Path) -> None:
    def world(vault: Path, count: int) -> None:
        led_world(vault)
        log = led(vault)
        for n in range(count):
            log.tool("Agent", {"description": f"Survey {n}", "prompt": "p"}, "x" * 100, 54_000)
        calls = [f"toolu_{log.calls - n}" for n in range(count)]
        log.compaction(167_000, 12_000)
        log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 4_000, 20_000)
        save(vault, log)
        for n, call in enumerate([*calls, ""]):
            alone = page_world.subagent(vault.parent / f"home/.claude/projects/-code/{TALK}.jsonl", str(n), vault.parent / "code/Shop-Site", [], call)
        alone.write_text(alone.read_text(encoding="utf-8").replace("T07:", "T08:"), encoding="utf-8", newline="\n")

    for count, says in ((1, "1 subagent from before the last compaction isn't listed"), (3, "3 subagents from before the last compaction aren't listed")):
        s, page = how_open(site, world=lambda vault, count=count: world(vault, count))
        line = page.locator(".how").get_by_text(says, exact=True)
        assert line.count() == 1 and page.locator(".how .others").count() == 1
        above, below = page.locator(".how .others").bounding_box(), line.bounding_box()
        assert above and below and above["y"] < below["y"]
        no_findings(page)
        page.locator("#fills").screenshot(path=shots / f"subagents-compacted-{count}.png")
        s.close()


def check_a_subagent_that_ends_keeps_what_a_person_opened(site: Callable[..., Site]) -> None:
    """Its row becomes that of its result, at the same place on the page and
    with the focus."""
    s, page = how_open(site, world=subagents_world)
    toggle = subagent_row(page, "Taste them all").locator(":scope > .own .twisty")
    toggle.focus()
    page.keyboard.press("Enter")
    key = focused(page)
    log = delegating(s.vault)
    log.add("user", message={"content": [{"type": "tool_result", "tool_use_id": "toolu_open", "content": "x" * 4_000}]})
    log.add("assistant", message={"model": page_world.MODEL, "content": [], "usage": {"input_tokens": 70_000}})
    save(s.vault, log)
    subagent_row(page, "Taste them all").locator(":scope > .why", has_text="still running").wait_for(state="detached", timeout=15_000)
    row = subagent_row(page, "Taste them all")
    assert squeeze(row.locator(":scope > .why").inner_text()) == "the model" and row.locator(":scope > .own-files li").count() == 1
    assert focused(page) == key and key, (key, focused(page))


def check_a_turn_that_only_started_a_subagent_is_the_open_one(site: Callable[..., Site]) -> None:
    def world(vault: Path) -> None:
        led_world(vault)
        log = led(vault)
        log.prompt("Look into the rest")
        log.add("assistant", message={"model": page_world.MODEL, "usage": {"input_tokens": 54_300}, "content": [
            {"type": "tool_use", "id": "toolu_open", "name": "Agent", "input": {"description": "Taste them all", "prompt": "p"}}]})
        save(vault, log)
        page_world.subagent(vault.parent / f"home/.claude/projects/-code/{TALK}.jsonl", "a", vault.parent / "code/Shop-Site", [], "toolu_open")

    _, page = how_open(site, world=world)
    assert [toggle.get_attribute("aria-expanded") for toggle in page.locator(".how .turn > .line .twisty").all()] == ["true", "false", "false", "false"]
    assert subagent_row(page, "Agent").locator(":scope > .why").inner_text() == "still running"
    assert page.locator(".how .others").count() == 0


def check_an_account_reads_no_words_of_its_subagents(site: Callable[..., Site]) -> None:
    def world(vault: Path) -> None:
        normal(vault)
        home, code = vault.parent / "home", vault.parent / "code"
        transcript = next((home / ".claude-acme/projects").rglob("*.jsonl"))
        log = [json.loads(line) for line in transcript.read_text(encoding="utf-8").splitlines()]
        call = {"type": "tool_use", "id": "toolu_a", "name": "Agent", "input": {"description": "Ask the Garden", "prompt": "p"}}
        more = [{**log[1], "type": "assistant", "message": {"model": page_world.MODEL, "content": [call], "usage": {"input_tokens": 60_000}}},
                {**log[1], "type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_a", "content": "x" * 4_000}]}}]
        with transcript.open("a", encoding="utf-8", newline="\n") as file:
            file.write("".join(json.dumps(line) + "\n" for line in more))
        files = [code / "Garden/plan.md", code / "Shop-Site/menu.py", vault / BEDS]
        page_world.subagent(transcript, "a", code / "Shop-Site", files, "toolu_a", description="Ask the Garden")
        page_world.subagent(transcript, "b", code / "Shop-Site", files, description="Ask the Garden", agentType="garden-agent")

    s = site(world, page_world)
    page = s.beside("thread-bakery", "acme")
    page.get_by_role("button", name=HOW).click()
    page.locator(".how .turn").first.wait_for()
    row = subagent_row(page, "Agent")
    row.locator(":scope > .own .twisty").click()
    names = inner_texts(subagent_row(page, "Agent").locator(":scope > .own-files .name"))
    assert [Path(name).name for name in names] == ["menu.py", "a file", "a vault note"], names
    page.locator(".how .others .twisty").first.click()
    assert squeeze(page.locator(".how .others .tree > li").first.inner_text()) == "Subagent its own window: 1k tokens at most, read 3 files"
    assert "garden" not in page.locator(".how").inner_text().lower()


def check_the_subagents_rows_at_every_width(site: Callable[..., Site], shots: Path) -> None:
    """A long description is cut with its end out of sight, never the
    numbers behind it, and nothing makes the page scroll sideways."""
    for scheme in ("light", "dark"):
        s, page = how_open(site, scheme, world=subagents_world)
        for name in ("Survey the forms", "Read every photo"):
            subagent_row(page, name).locator(":scope > .own .twisty").first.click()
        page.locator(".how .others .twisty").first.click()
        for width in (1280, 760, 400, 340):
            page.set_viewport_size({"width": width, "height": 1100})
            page.wait_for_timeout(100)
            fits(page, "a subagent's row")
            no_findings(page)
            assert [use for use in red_uses(page) if ".how" in use["at"]] == [], (scheme, width)
            cut = page.evaluate("""() => { const right = document.querySelector('.how').getBoundingClientRect().right + 1;
                return [...document.querySelectorAll('.how .own span:not(.chevron, .leaf, .name)')]
                    .filter(el => el.getBoundingClientRect().right > right || el.scrollWidth > el.clientWidth + 1).map(el => el.textContent); }""")
            assert cut == [] and page.locator(".how .own").count() == 10, (width, cut)
            if width >= 760:
                panel, story, side = page.evaluate("""() => ['.thread-panel', '#story', '.thread-side'].map(at => {
                    const {top, bottom} = document.querySelector(`.sheet > ${at}`).getBoundingClientRect(); return [top, bottom]; })""")
                gaps = [below[0] - above[1] for above, below in ((panel, story), (story, side))]
                assert max(gaps) < 60, f"a long tree pushes the panel, the story and the project apart: {gaps} at {width}"
            page.screenshot(path=shots / f"subagents-{scheme}-{width}.png", full_page=True)
        s.close()


def check_the_head_of_what_fills_it_keeps_each_part_on_one_line(site: Callable[..., Site], shots: Path) -> None:
    s = site(led_world, page_world)
    page = s.beside(SHOP)
    head = page.locator(".fills .section-head")
    head.get_by_role("button", name=HOW).wait_for(timeout=12_000)
    parts = head.locator("h2, p, button")
    for width in (360, 400, 421, 480, 560, 760, 800, 960, 1280):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(50)
        lines = parts.evaluate_all("""els => Object.fromEntries(els.map(el => { const text = document.createRange(); text.selectNodeContents(el);
            return [el.textContent, new Set([...text.getClientRects()].map(box => Math.round(box.top))).size]; }))""")
        assert lines == {"What fills it": 1, "Largest first": 1, "How it got here": 1}, (width, lines)
        label, button = head.locator("h2").bounding_box(), head.get_by_role("button", name=HOW).bounding_box()
        assert label and button and button["y"] < label["y"] + label["height"], (width, "the button left the label's line")
        fits(page, "What fills it")
    s.close()


def check_how_it_got_here_at_every_width(site: Callable[..., Site], shots: Path) -> None:
    for scheme in ("light", "dark"):
        s, page = how_open(site, scheme)
        opened(page, "Plan the holiday")
        page.locator(".how .twisty", has_text="grep").click()
        page.locator(".how .rest .twisty").first.click()
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(50)
            no_findings(page)
            assert [use for use in red_uses(page) if ".how" in use["at"]] == [], (scheme, width)
        shots_at(page, shots, f"how-it-got-here-{scheme}")
        s.close()


def check_the_split_and_how_it_got_here_follow_the_thread(site: Callable[..., Site]) -> None:
    """Only the page asks for the split here: once for a compaction, and once
    for the turn after it, which is also when it asks how it got here."""
    s = site(led_world, page_world, split_after=3600)
    page = s.beside(SHOP)
    page.locator(KNOWN).wait_for(timeout=12_000)
    page.wait_for_timeout(WITHIN + 500)
    asked = requests_of(page)
    count = lambda route: [path for _, path in asked].count(route)  # noqa: E731
    log = led(s.vault)
    log.compaction(167_000, 12_000)
    log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 4_000, 20_000)
    save(s.vault, log)
    numeral(page, "12%").wait_for(timeout=WITHIN)
    page.locator(KNOWN).wait_for(timeout=2 * WITHIN)
    page.wait_for_timeout(3_000)
    assert count("/api/split") == 1 and count("/api/load-tree") == 0, asked
    page.get_by_role("button", name=HOW).click()
    page.locator(".how .turn").first.wait_for()
    page.wait_for_timeout(5_000)
    asked.clear()
    log.prompt("Now the invoices")
    log.tool("mcp__my-notes__read_note", {"path": BEDS}, "x" * 4_000, 24_000)
    save(s.vault, log)
    page.locator(".how .turn", has_text="You: Now the invoices").wait_for(timeout=WITHIN)
    page.wait_for_timeout(3_000)
    assert count("/api/split") == count("/api/load-tree") == 1, asked


def check_how_it_got_here_is_asked_again_once_it_is_known_what_fills_the_thread(site: Callable[..., Site]) -> None:
    """How large the summary of a compaction is comes from that answer, which
    can take as long as the agent's program: here longer than the page waits
    from one look at how it got here to the next."""
    s = site(led_world, page_world, split_after=3600)
    page = s.beside(SHOP)
    page.locator(KNOWN).wait_for(timeout=12_000)
    page.get_by_role("button", name=HOW).click()
    page.locator(".how .turn").first.wait_for()
    page.wait_for_timeout(5_000)
    asked, held = requests_of(page), list[Route]()
    looks = lambda: [path for _, path in asked].count("/api/load-tree")  # noqa: E731
    page.route("**/api/split", held.append)
    log = led(s.vault)
    log.compaction(167_000, 12_000)
    save(s.vault, log)
    soon(page, lambda: looks() == 1 and len(held) == 1)
    page.wait_for_timeout(6_000)
    assert looks() == 1, "nothing is new meanwhile"
    held[0].continue_()
    soon(page, lambda: looks() == 2)



def writes_on(s: Site, log: page_world.Transcript, tokens: int) -> None:
    """The agent of the thread reads one more note, which leaves it at `tokens`."""
    log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 400, tokens)
    save(s.vault, log)


def check_a_button_held_with_the_space_bar_is_pressed(site: Callable[..., Site]) -> None:
    """As one held with the pointer: news waits until the bar is let go. A
    bar let go in another program holds nothing back for good."""
    s = site(shop, page_world)
    page, log = s.beside(SHOP), talk(s.vault)
    settled(page)
    button = page.get_by_role("button", name=HOW)
    button.focus()
    page.keyboard.down("Space")
    before = page.locator(".thread-panel .numeral").inner_text()
    writes_on(s, log, 120_000)
    page.wait_for_timeout(WITHIN + 500)
    assert page.locator(".thread-panel .numeral").inner_text() == before, "it moved under the press"
    page.keyboard.up("Space")
    page.get_by_role("button", name="What fills it").wait_for(timeout=1_000)
    numeral(page, "72%").wait_for(timeout=WITHIN)

    page.keyboard.down("Space")
    page.evaluate("dispatchEvent(new Event('blur'))")
    writes_on(s, log, 130_000)
    numeral(page, "78%").wait_for(timeout=2 * WITHIN)


def check_a_mark_of_the_ridge_keeps_the_focus_and_its_tip(site: Callable[..., Site]) -> None:
    """While the thread writes on, on its own page and on Home: by its place
    in time, so the tip moves with it. One closed with Escape stays closed,
    and one that is gone gives the focus to the mark before it."""
    s = site(shop, page_world)
    page, log = s.beside(SHOP), talk(s.vault)
    tokens = iter(range(100_000, 160_000, 5_000))
    for at in ("#/thread", "#/"):
        go(page, at)
        settled(page)
        marks, tip = page.locator("#app .ridge .at"), page.locator("#app .ridge .tip")
        for dot in (marks.first, marks.last):
            dot.focus()
            had, words = focused(page), tip.inner_text()
            assert words
            for _ in range(2):
                size = next(tokens)
                writes_on(s, log, size)
                soon(page, lambda size=size: f"{round(size / 1000)}k" in (page.locator("#app .ridge svg").get_attribute("aria-label") or ""))
            assert focused(page) == had and tip.is_visible(), (at, had, focused(page))
            now = f"\u00b7 {round(size / 1000)}k"
            assert now in tip.inner_text() if had == "mark now" else tip.inner_text() == words, (words, tip.inner_text())
            spot, point = tip.evaluate("tip => [tip.style.left, tip.style.top]"), page.evaluate("[document.activeElement.style.left, document.activeElement.style.top]")
            assert spot == point, "the tip stands beside another mark"
        page.keyboard.press("Escape")
        writes_on(s, log, next(tokens))
        page.wait_for_timeout(WITHIN)
        assert focused(page) == "mark now" and not tip.is_visible(), "a tip that was closed came back"


def check_what_is_typed_stays_when_its_thread_is_gone(site: Callable[..., Site]) -> None:
    """An objective, a draft and a word about compacting, typed on a thread's
    page and left. The thread isn't known here any more, or is but has no
    project and nothing to compact: each text can be copied. The server's
    answers stand in for a thread that goes."""
    s = site(shop, page_world)
    page, gone, bare = s.beside(SHOP), "This is gone. Your text is still here to copy.", {"on": False, "lost": False}
    settled(page)

    def tags(route: Route) -> None:
        got = route.fetch()
        said = got.json()["tags"]
        route.fulfill(response=got, json={"tags": {topic: "" if bare["lost"] and topic.startswith("thread:") else tag for topic, tag in said.items()}})

    def without(route: Route) -> None:
        got = route.fetch()
        doc = got.json()
        route.fulfill(response=got, json={**doc, "project": None, "context": {**doc["context"], "compact": False}, "drafts": []} if bare["on"] else doc)

    page.route("**/api/changes", tags)
    page.route("**/api/thread", without)
    page.get_by_label("What the compaction should keep, if anything").fill("keep the prices")
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("Half a thought")
    page.locator("#needs .item").first.get_by_role("button", name="Edit").click()
    page.get_by_label("Outcome").fill("half an outcome")
    page.locator("#fills .twisty").first.focus()
    typed = ("keep the prices", "Half a thought", "half an outcome")
    shown = lambda: [text for text in typed if page.evaluate(  # noqa: E731
        "text => [...document.querySelectorAll('#app input, #app textarea')].filter(el => el.value === text && el.offsetParent).length === 1", text)]
    assert shown() == list(typed), shown()
    for way in ("on", "lost"):
        bare[way] = True
        writes_on(s, talk(s.vault), 90_000 + len(way))
        page.locator("#project").wait_for(state="detached", timeout=2 * WITHIN) if way == "on" else page.get_by_text("It isn't known here any more").wait_for(timeout=2 * WITHIN)
        assert shown() == list(typed), (way, shown())
        assert page.get_by_text(gone).count() >= 2, way
        no_findings(page)
    bare.update(on=False, lost=False)
    page.locator("#project").wait_for(timeout=3 * WITHIN)
    assert shown() == list(typed) and page.get_by_text(gone).count() == 0, shown()


def check_an_older_selection_holds_no_answer_back(site: Callable[..., Site]) -> None:
    """A press leaves what is selected elsewhere selected. Here nothing is
    drawn before the answer is there: it shows all the same, over the
    selection. One made after the press is kept until it is let go."""
    s, page = opened_setup(site)
    weather, pick = switch(page, "weather"), "getSelection().selectAllChildren(document.querySelector('h1'))"
    held: list[Route] = []
    for later in (False, True):
        settled(page)
        weather.click()
        undo = toast(page, "Off for this account").get_by_role("button", name="Undo")
        soon(page, lambda: not checked(weather))
        page.wait_for_timeout(500)
        page.route("**/api/context-setting/undo", held.append, times=1)
        if not later:
            page.evaluate(pick)
            page.wait_for_timeout(100)
        undo.click()
        soon(page, lambda: len(held) == 1)
        if later:
            page.wait_for_timeout(100)
            page.evaluate(pick)
        held.pop().continue_()
        if later:
            page.wait_for_timeout(1_500)
            assert not checked(weather) and page.evaluate("String(getSelection())"), "it was drawn over what was selected since"
            page.evaluate("getSelection().removeAllRanges()")
        soon(page, lambda: checked(weather))


# --- a full window (v25/07) --------------------------------------------------------

FILES = ("plan.md", "backlog.md", "prices.py", "test_order_form.py", "Bakery.md", "README.md", "a-ticket-with-a-rather-long-name-for-a-file.md")
SAID = ("Read 3 files", "make bread", "Changed the order form, and the page that says when the shop is open", "Read plan.md", "Fixed the prices")


def grown_thread(seed: int, points: int | None = None, falls: int | None = None) -> dict:
    """A made-up context, the same for the same `seed`: how it grew by small
    steps and a few large ones, and what each step since the last compaction
    brought in. It compacts wherever it is full, and `falls` times anywhere:
    two in five never do, the others up to four times."""
    rng = random.Random(seed)
    count, limit = points or rng.randint(20, 160), rng.choice((167_000, 367_000))
    at = dt.datetime(2026, 3, 9, 6, 0, tzinfo=dt.timezone.utc)
    cuts = set(rng.sample(range(5, count - 4), (0 if rng.random() < 0.4 else rng.randint(1, 4)) if falls is None else falls))
    size, growth, steps, compactions = rng.randint(18_000, 40_000), [], [], 0
    for n in range(count):
        adds = rng.randint(8_000, 30_000) if rng.random() < 0.12 else rng.randint(150, 2_500)
        at += dt.timedelta(seconds=rng.randint(20, 400)) if rng.random() < 0.97 else dt.timedelta(hours=3)
        if n in cuts or size + adds > limit:
            growth.append([at.isoformat(), size])
            size, steps, compactions = rng.randint(14_000, 34_000), [], compactions + 1
        elif n:
            size += adds
            file = rng.choice(FILES)
            steps.append({"at": at.isoformat(), "tokens": size, "growth": adds, "unscaled": False, "more": 0, "items": [
                {"name": "Reply", "kind": "reply", "tokens": adds // 20, "source": "estimate"},
                {"name": "Read", "kind": "file", "tokens": adds - adds // 20, "source": "estimate", "target": f"specs/v2/{file}", "target_kind": "path"}]})
        growth.append([at.isoformat(), size])
    return {"tokens": size, "limit": limit, "window": limit + 33_000, "share": round(size / limit, 4), "growth": growth, "steps": steps, "compactions": compactions}


def events_of(count: int) -> list[dict]:
    """`count` things that happened, newest first, ten minutes apart."""
    now = dt.datetime(2026, 3, 10, 6, 0, tzinfo=dt.timezone.utc)
    return [{"kind": "logged", "at": (now - dt.timedelta(minutes=10 * n)).isoformat(), "project": "Bakery", "what": f"{SAID[n % len(SAID)]}, {n}", "outcome": ""}
            for n in range(count)]


def made_up_thread(page: Page, events: int = 300, seed: int | None = 7, whole: bool = True, **more: object) -> dict:
    """The page's thread with a story of `events` and a made-up context.
    What comes back is put over each answer: change it and the next answer
    has the change; a context of None is none. `seed` None leaves the context
    as it is."""
    said: dict = {"story": {"events": events_of(events), "more": False, "commands": [], "commands_more": 0}, "context": {}, **more}
    if seed is not None:
        grown = grown_thread(seed)
        steps = grown.pop("steps")
        said["context"] = {**grown, "steps": steps}

    def put(document: dict) -> None:
        document.update({key: value for key, value in said.items() if key != "context"})
        if said["context"] is None:
            document["context"] = None
        context = document.get("context")
        if context and said["context"]:
            rest = {key: value for key, value in said["context"].items() if key != "steps"}
            context.update(rest)
            if context.get("messages") and "steps" in said["context"]:
                context["messages"]["steps"] = said["context"]["steps"]

    answers(page, "/api/thread", put)
    poll(page)
    page.locator("#story .story > li").nth(min(events, 30) - 1).wait_for(timeout=8_000)
    if whole and events > 30:
        page.get_by_role("button", name=f"All {events}").click()
        page.locator("#story .story > li").nth(events - 1).wait_for()
    return said


NAMED = """async ([thread, width]) => {
  const {panel} = await import('/context.js'), {S} = await import('/state.js');
  let box = document.getElementById('drawn');
  if (!box) {
    box = document.body.appendChild(document.createElement('div'));
    box.id = 'drawn';
  }
  box.className = 'thread spread';
  box.style.width = `${width + 380 + 32 + 22 + 23}px`;
  const {steps, ...context} = thread;
  const sheet = document.createElement('div');
  sheet.className = 'sheet';
  sheet.append(panel({context: {...context, messages: {steps, items: []}}, turns_left: null, frees: null}, false, null, true));
  box.replaceChildren(sheet);
  await document.fonts.ready;
  await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
  const plot = box.querySelector('.ridge'), at = plot.getBoundingClientRect();
  const boxOf = el => { const {left, top, right, bottom} = el.getBoundingClientRect(); return [left - at.left, top - at.top, right - at.left, bottom - at.top]; };
  return {width: at.width, high: at.height, names: [...plot.querySelectorAll('text.jump')].map(el => [el.textContent, ...boxOf(el)]),
    labels: [...plot.querySelectorAll('.label rect')].map(el => ['label', ...boxOf(el)]), dots: [...plot.querySelectorAll('circle')].map(el => ['dot', ...boxOf(el)]),
    spots: [...plot.querySelectorAll('.at')].map(el => { const [left, top, right, bottom] = boxOf(el); return [el.dataset.head, el.dataset.label, (left + right) / 2, (top + bottom) / 2]; }), sizes: [...new Set([...plot.querySelectorAll('text')].map(el => parseFloat(getComputedStyle(el).fontSize) * el.getScreenCTM().a))]};
}"""
"""Draws the wide panel of a made-up thread with a chart `width` px wide, and
says where its letters are."""


def in_full(site: Callable[..., Site], room: int = 1380, events: int = 300, seed: int | None = 7, **more: object) -> tuple[Site, Page, dict]:
    """The thread's tab with `room` px, a story of `events` and what fills it drawn."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    with_room(page, room)
    page.locator("#fills .free").wait_for(timeout=12_000)
    said = made_up_thread(page, events, seed, **more)
    page.locator(KNOWN).wait_for()
    return s, page, said


PLACES = """() => {
  const of = selector => { const el = typeof selector === 'string' ? document.querySelector(selector) : selector; if (!el) return null;
    const {left, top, right, bottom, width, height} = el.getBoundingClientRect(); return {left, top, right, bottom, width, height}; };
  const beside = document.querySelector('.beside'), rows = beside ? [...beside.querySelectorAll('li, p, button')].filter(el => el.checkVisibility()) : [];
  return {view: of('.thread'), panel: of('.thread-panel'), chart: of('.thread-panel .ridge svg'), figure: of('.thread-panel .numeral'), said: of('.thread-panel .of'),
    story: of('#story'), fills: of('.fills'), drafts: of('#needs'), project: of('#project'), beside: of(beside), last: of(rows.at(-1)), gone: of('#gone'),
    column: beside?.scrollTop ?? null, whole: beside?.scrollHeight ?? 0, scrolls: !!beside && beside.scrollHeight > beside.clientHeight + 1, page: scrollY, window: innerHeight, isSpread: document.querySelector('.thread').classList.contains('spread')};
}"""
"""Where the parts of a thread's page stand, how far the page and the right column are scrolled, and whether that scrolls by itself."""


def places(page: Page) -> dict:
    return page.evaluate(PLACES)


def scrolled(page: Page, to: float, column: float | None = None) -> dict:
    """The page scrolled to `to`, and the right column to `column`."""
    page.evaluate("""([to, column]) => { scrollTo(0, to); if (column !== null) document.querySelector('.beside').scrollTop = column; }""", [to, column])
    page.wait_for_timeout(100)
    return places(page)


END = 1_000_000


def check_a_full_window_is_used_from_1100_px(site: Callable[..., Site], shots: Path) -> None:
    """v25/07, prd 1, 2 and 5: the panel and the right column end at one
    edge, the view is as wide as its room up to 1640 px, and lines end at
    880 px. The chart's letters have 9 px at every width."""
    question = "Which of the two? " * 33
    s, page, said = in_full(site, waiting={"question": question}, problems=[{"part": "drafts", "message": "the note is held " * 20}])
    said["context"].update(share=1, compactions=3)
    said["turns_left"] = {"turns": 1000, "mark": "", "from": 1}
    poll(page)
    page.get_by_text(re.compile("1.?000 turns left")).wait_for(timeout=8_000)
    for room in (660, 1048, 1099, 1100, 1380, 1616, 2200):  # 660: a window of 1920 px at 200 %
        with_room(page, room)
        page.wait_for_timeout(100)
        now = places(page)
        fits(page, f"the thread with {room} px")
        no_text_over_text(page, f"the thread with {room} px")
        assert now["isSpread"] is (room >= 1100) and now["view"]["width"] == min(room, 1048 if room < 1100 else 1640), (room, now["view"])
        if room < 1100:
            assert now["beside"] is None and now["chart"]["width"] < 640, (room, now["chart"])
            continue
        view, panel, story, fills = now["view"], now["panel"], now["story"], now["fills"]
        assert panel["left"] == view["left"] == story["left"] and abs(panel["right"] - fills["right"]) < 0.5 and abs(panel["right"] - view["right"]) < 0.5, (room, now)
        assert abs(fills["width"] - min(max(0.36 * view["width"], 420), 600)) < 1 and story["right"] <= fills["left"] - 28, (room, now)
        assert abs(story["top"] - fills["top"]) < 1 and story["top"] > panel["bottom"], (room, now)
        assert fills["bottom"] < now["drafts"]["top"] < now["drafts"]["bottom"] < now["project"]["top"], (room, now)
        assert now["said"]["left"] >= now["figure"]["right"] or now["said"]["top"] >= now["figure"]["bottom"] - 12, (room, now["figure"], now["said"])
        lines = page.evaluate("""() => [...document.querySelectorAll('.thread > :not(.sheet, footer), #story .story > li')].map(el => el.getBoundingClientRect().width)""")
        assert len(lines) > 300 and max(lines) <= 880, (room, max(lines))
        plot = page.evaluate("""() => { const svg = document.querySelector('.thread-panel .ridge svg'), {width, height} = svg.getBoundingClientRect();
            return [width, height, svg.viewBox.baseVal.width, [...new Set([...svg.querySelectorAll('text')].map(el => parseFloat(getComputedStyle(el).fontSize) * el.getScreenCTM().a))]]; }""")
        assert abs(plot[0] - plot[2]) < 0.1 and abs(plot[1] - 220) < 0.1 and all(abs(size - 9) < 0.01 for size in plot[3]), (room, plot)
    for scheme in ("light", "dark"):
        page.emulate_media(color_scheme=scheme)
        with_room(page, 1380)
        scrolled(page, 0, 0)
        page.screenshot(path=shots / f"thread-in-full-{scheme}.png")


def check_the_names_at_the_jumps(site: Callable[..., Site], shots: Path) -> None:
    """v25/07, prd 4: in 50 made-up charts at each width no name lies over a
    label, a dot, another name or the edge, and no label over another. Each
    name says its step's largest item and that item's size, and stands within
    20 px of that step's dot, which its tip tells by the time. One that has
    no place is left out, and its dot's tip says it."""
    s = site(normal)
    page = s.page
    page.set_viewport_size({"width": 1900, "height": 900})
    left_out = 0

    def lie_over(drawn: dict) -> list:
        """What covers another: names and labels each other, names a dot too."""
        words = [*drawn["names"], *drawn["labels"]]
        pairs = [*itertools.combinations(words, 2), *itertools.product(drawn["names"], drawn["dots"])]
        return [(a, b) for a, b in pairs if a[1] < b[3] and b[1] < a[3] and a[2] < b[4] and b[2] < a[4]]

    for room, width in ((1100, 643), (1380, 923), (1616, 1159), (2200, 1183)):
        two = 0
        for seed in range(50):
            made = grown_thread(seed)
            drawn = page.evaluate(NAMED, [made, width])
            assert (drawn["width"], drawn["high"], drawn["sizes"]) == (width, 220, [9]), (seed, drawn)
            wanted, own = {}, {}
            for step in sorted(made["steps"], key=lambda one: -one["growth"])[:3]:
                item = step["items"][-1]
                name = item["target"].rpartition("/")[2]
                said = f"{name if len(name) <= 28 else name[:15] + '\u2026' + name[-12:]} +{kilo(item['tokens']) if item['tokens'] >= 1000 else item['tokens']}"
                wanted[said] = name
                own.setdefault(said, []).append(f"{local(step['at'])} \u00b7 {kilo(step['tokens'])}")
            names = drawn["names"]
            assert {name for name, *_ in names} <= set(wanted), (seed, names, wanted)
            assert set(wanted.values()) <= {label for _, label, *_ in drawn["spots"]}, (seed, drawn["spots"])
            for said, left, top, right, bottom in names:
                far = [math.hypot(max(left - x, x - right, 0), max(top - y, y - bottom, 0)) for head, label, x, y in drawn["spots"] if head in own[said] and label == wanted[said]]
                assert far and min(far) <= 20, (room, seed, said, own[said], far)
            assert not lie_over(drawn), (room, seed, lie_over(drawn))
            assert all(left >= -0.5 and right <= width + 0.5 and top >= 0 and bottom <= 220 for _, left, top, right, bottom in names), (room, seed, names)
            two += len(names) >= 2
            left_out += len(names) < min(3, len(made["steps"]))
        assert room != 1380 or two >= 40, f"two names or more in {two} of 50 charts"
    assert left_out, "each name had a place: nothing here shows what becomes of one without"
    drawn = page.evaluate(NAMED, [grown_thread(3, points=120, falls=6), 923])
    assert len(drawn["labels"]) >= 4 and drawn["names"] and not lie_over(drawn), (drawn, lie_over(drawn))
    page.locator("#drawn").screenshot(path=shots / "six-compactions.png")
    turned = grown_thread(2)
    for step in turned["steps"]:
        step["items"][-1]["target"] = "specs/\u202eplan.md"
    page.evaluate(NAMED, [turned, 923])
    order = page.evaluate("""() => { const text = document.querySelector('#drawn text.jump'), item = text.querySelector('tspan').getNumberOfChars(), at = n => text.getStartPositionOfChar(n).x;
        const own = [...Array(item).keys()].map(at); return [Math.max(...own), ...[...Array(text.getNumberOfChars() - item).keys()].map(n => at(item + n))]; }""")
    assert order == sorted(order), f"a name that turns what follows it turned its size: {order}"


def check_the_right_column_stays_in_sight(site: Callable[..., Site], shots: Path) -> None:
    """v25/07, prd 6: beside a story of 300 events what fills it begins under
    the window's upper edge, the last row of the column can be reached, and
    so it is with every group unfolded, with the bar of a lost server and
    with room taken at the page's foot. Beside 1 and 5 events the column
    doesn't scroll by itself."""
    s, page, said = in_full(site)

    def stands(what: str, foot: int = 0) -> None:
        for to in (0, 6_000, END):
            now = scrolled(page, to, 0)
            above = now["gone"]["bottom"] if now["gone"]["height"] else 0
            assert -1 <= now["fills"]["top"] - max(above, now["panel"]["bottom"]) <= 40, (what, to, now)
            now = scrolled(page, max(to, 700), END)
            assert above <= now["last"]["top"] and now["last"]["bottom"] <= now["window"] - foot, (what, to, now)

    stands("as it opens")
    page.screenshot(path=shots / "column-scrolled.png")
    scrolled(page, 0, 0)
    for name in ("Memory and notes", "Conversation", "Connected servers", "System", "Skills"):
        opens(page, name)
    assert page.locator("#fills .twisty[aria-expanded=true]").count() >= 5
    stands("unfolded")
    page.emulate_media(media="print")
    now = places(page)
    assert not now["scrolls"] and now["last"]["bottom"] <= now["story"]["bottom"], ("what is printed is cut", now)
    page.emulate_media(media="screen")
    page.evaluate("document.documentElement.style.setProperty('--foot', '320px')")
    stands("with something at the foot", 320)
    page.evaluate("document.documentElement.style.removeProperty('--foot')")

    now = scrolled(page, 3_000, 0)
    page.mouse.move(now["fills"]["left"] + 100, 400)
    page.mouse.wheel(0, 200)
    page.wait_for_timeout(300)
    turned = places(page)
    assert turned["column"] == 200 and turned["page"] == 3_000, turned
    scrolled(page, 3_000, END)
    page.wait_for_timeout(500)
    page.mouse.wheel(0, 200)
    page.wait_for_timeout(300)
    assert places(page)["page"] == 3_200, "the page doesn't go on at the column's end"

    s.process.kill()
    s.process.wait(10)
    page.locator("#gone").wait_for(timeout=12_000)
    stands("with the bar of a lost server")
    page.screenshot(path=shots / "column-under-the-bar.png")
    s.trouble[:] = [text for text in s.trouble if not re.search("ERR_(CONNECTION|EMPTY)_", text)]


def check_the_right_column_ends_above_an_installs_window(site: Callable[..., Site], shots: Path) -> None:
    """v25/03 and 07 together: the window in the lower right corner stands over
    the column, whose last row can still be reached above it. Where it stands
    clear of the column, that keeps its height."""
    here = views.Installed(site(shop, page_world), views.by_steps)
    page = here.s.beside(SHOP)
    with_room(page, 1380)
    page.locator("#fills .free").wait_for(timeout=12_000)
    made_up_thread(page)
    page.locator(KNOWN).wait_for()
    at = page.evaluate("location.hash")
    go(page, "#/")
    views.pressed(page)
    page.locator("#steps").wait_for()
    go(page, at)
    page.locator("#fills .free").wait_for(timeout=12_000)
    for name in ("Memory and notes", "Conversation", "Connected servers", "System", "Skills"):
        opens(page, name)
    for to in (700, 6_000, END):
        now, top = scrolled(page, to, END), page.locator("#steps").bounding_box()["y"]
        assert now["scrolls"] and now["last"]["bottom"] <= top, (to, now["last"], top)
    page.screenshot(path=shots / "column-above-the-window.png")

    def height() -> float:
        return page.locator(".beside").bounding_box()["height"]

    page.set_viewport_size({"width": 2560, "height": 800})
    clear, column = page.locator("#steps").bounding_box(), scrolled(page, 6_000, END)
    assert column["beside"]["right"] < clear["x"] and column["last"]["bottom"] <= 800, (column, clear)
    tall = height()
    page.locator("#steps").get_by_role("button", name="Hide").click()
    page.locator("#steps").wait_for(state="hidden")
    assert abs(height() - tall) < 1 and tall > 700, f"a window that stands clear of the column takes {height() - tall} px of its height"


def check_the_right_column_begins_under_another_machines_strip(site: Callable[..., Site]) -> None:
    s, page, said = in_full(site)
    answers(page, "/api/look", lambda look: look.update(elsewhere={"host": "my-laptop", "visitor": "desk-pc"}))
    page.reload()
    page.locator(KNOWN).wait_for()
    page.get_by_role("button", name="All 300").click()
    soon(page, lambda: page.locator("#story .story > li").count() == 300)
    for to in (0, 6_000, END):
        now = scrolled(page, to, 0)
        strip = page.locator("#away").bounding_box()
        assert strip and strip["y"] == 0 and strip["height"] > 20 and 0 <= now["fills"]["top"] - max(strip["height"], now["panel"]["bottom"]) <= 40, (to, strip, now)
        now = scrolled(page, to or 700, END)
        assert now["last"]["bottom"] <= now["window"], (to, now)


def check_a_column_longer_than_the_story_goes_with_the_page(site: Callable[..., Site]) -> None:
    s, page, said = in_full(site, events=1)
    for count in (1, 5):
        said["story"]["events"] = events_of(count)
        poll(page)
        soon(page, lambda count=count: page.locator("#story .story > li").count() == count)
        for to in (0, END):
            now = scrolled(page, to)
            assert not now["scrolls"] and now["beside"]["height"] > now["story"]["height"], (count, to, now)
        assert now["last"]["bottom"] <= now["window"], (count, now)


def check_nothing_jumps_while_both_are_scrolled(site: Callable[..., Site]) -> None:
    """v25/07, prd 8: news come, a group is unfolded and an objective is
    ticked, with the mouse and with the keyboard: the page and the right
    column stay where they were. From a note, Back finds both again."""
    s, page, said = in_full(site)
    scrolled(page, 0, 0)
    opens(page, "Memory and notes")
    opens(page, "Conversation")
    was = scrolled(page, 5_000, 200)
    assert (was["page"], was["column"]) == (5_000, 200), was

    def stays(what: str) -> None:
        page.wait_for_timeout(200)
        now = places(page)
        assert (now["page"], now["column"]) == (was["page"], was["column"]), (what, now["page"], now["column"])

    def news(tokens: int) -> None:
        said["context"].update(tokens=tokens, share=round(tokens / said["context"]["limit"], 4))
        said["story"]["events"] = [{**events_of(1)[0], "at": "2026-03-10T07:30:00Z", "what": f"News at {tokens}"}, *events_of(300)]
        poll(page)
        page.get_by_text(f"News at {tokens}").wait_for(state="attached", timeout=8_000)

    news(50_000)
    stays("news")
    spot = page.locator("#fills .twisty", has_text="Connected servers")
    spot.click()
    assert spot.get_attribute("aria-expanded") == "true"
    stays("a group is unfolded")
    spot.press("Enter")
    assert spot.get_attribute("aria-expanded") == "false" and focused(page) == "open fills/servers"
    stays("a group is folded with the keyboard")
    news(60_000)
    assert focused(page) == "open fills/servers"
    stays("news while the focus is in the column")
    was = scrolled(page, 5_000, END)
    objective(page, "Holiday menu").get_by_role("checkbox").check()
    toast(page, "Ticked.")
    stays("an objective is ticked")
    was = scrolled(page, 5_000, 150)
    go(page, f"#/note/{OVEN}")
    page.go_back()
    page.locator(KNOWN).wait_for()
    stays("Back from a note")


IS_SEEN = """el => { const {top, bottom} = el.getBoundingClientRect(), box = el.closest('.beside').getBoundingClientRect(); return top >= Math.max(box.top, 0) - 1 && bottom <= Math.min(box.bottom, innerHeight) + 1; }"""
"""Whether a control of the right column is in sight, whole."""


def check_the_focus_of_what_is_gone_goes_to_a_place_in_sight(site: Callable[..., Site]) -> None:
    """News take the last of 30 servers away while its switch has the focus,
    which goes to the head of the group, a window's height above: that is
    brought into sight, in a column that scrolls by itself and in one that
    goes with the page. Whoever had scrolled away from the switch stays where
    they look."""
    for events in (300, 5):
        s, page, said = in_full(site, events=events)
        page.set_viewport_size({"width": page.viewport_size["width"], "height": 520})
        with page.expect_response(re.compile(r"/api/thread(\?.*)?$")) as got:
            poll(page)
        split = got.value.json()["context"]["split"]

        def servers(count: int, split: dict = split, page: Page = page, said: dict = said) -> None:
            items = [{"name": f"server-{n}", "key": f"server-{n}", "tokens": 400 - n, "source": "reported", "fill_group": "servers"} for n in range(count)]
            said["context"]["split"] = {**split, "parts": [{**part, "items": items} if part["name"] == "MCP tools" else part for part in split["parts"]]}
            poll(page)

        servers(30)
        opens(page, "Connected servers")
        page.locator("#fills").get_by_role("button", name="22 more").click()
        last, head = page.get_by_role("switch", name="server-29, server"), page.locator("#fills .twisty", has_text="Connected servers")
        for is_away in (False, True):
            servers(30)
            last.wait_for()
            scrolled(page, 700 if events == 300 else 0, 0)
            last.focus()
            if is_away:
                scrolled(page, 700 if events == 300 else END, END)
            assert places(page)["scrolls"] == (events == 300) and last.evaluate(IS_SEEN) != is_away, (events, is_away, places(page))
            was = places(page)
            servers(3)
            last.wait_for(state="detached")
            now = places(page)
            assert focused(page) == "open fills/servers", focused(page)
            if events == 300:
                assert now["page"] == was["page"], (is_away, was["page"], now["page"])
            assert head.evaluate(IS_SEEN) != is_away, (events, is_away, was, now)
            if is_away:
                assert now == scrolled(page, now["page"] if events == 300 else END, END), (events, now)
        if events == 300:
            servers(30)
            last.focus()
            end = scrolled(page, 0, END)["column"]
            was, box = scrolled(page, 0, end - 200), last.bounding_box()
            assert not last.evaluate(IS_SEEN) and box and box["y"] > 0, "in the window, and above the column that scrolled on"
            servers(29)
            last.wait_for(state="detached")
            now = places(page)
            assert focused(page) == "open fills/servers" and (now["page"], now["column"]) == (was["page"], was["column"]), (was, now)


def check_a_button_of_the_story_that_goes_moves_neither_the_page_nor_the_column(site: Callable[..., Site]) -> None:
    """The nearest place that leads somewhere before it is in the column
    beside, which comes first in the page. The focus goes there and nothing
    is scrolled for it, by the mouse and by a key."""
    for by_key in (False, True):
        s, page, said = in_full(site, whole=False)
        every = page.locator("#story").get_by_role("button", name=re.compile(r"^All \d+$"))
        every.wait_for()
        for at in (0, END):
            was = scrolled(page, 0, at)
            assert was["scrolls"] and (was["column"] > 0) == (at == END), was
            if by_key:
                every.evaluate("one => one.focus({preventScroll: true})")
                page.keyboard.press("Enter")
            else:
                every.evaluate("one => { one.focus({preventScroll: true}); one.click(); }")
            every.wait_for(state="detached")
            page.wait_for_timeout(200)
            now = places(page)
            assert (now["page"], now["column"]) == (was["page"], was["column"]), (by_key, at, was, now)
            page.reload()
            every.wait_for()


AS_BEFORE = {("home", 700): (430, 184.9, 9.67), ("home", 1048): (420, 180.6, 9.45), ("thread", 700): (304, 130.7, 6.84), ("thread", 1048): (478, 205.5, 10.75)}
"""The small chart's width and height and the size of its letters, by view and
room, all in px and measured on 0.27.1."""


def check_with_less_room_the_chart_is_as_it_was(site: Callable[..., Site]) -> None:
    """The panel of a thread below 1100 px of room, and Home's, look as in
    0.27.1: the chart's measure, its letters, and the panel's."""
    s = site(shop, page_world)
    page = s.page
    for view, panel, letters in (("home", ".feature", [10.5, 12, 13, 15, 76]), ("thread", ".thread-panel", [10.5, 12, 12.5, 84])):
        if view == "thread":
            go(page, f"#/thread/{SHOP}")
        page.locator(f"{panel} .ridge").wait_for(timeout=12_000)
        for room in (700, 1048):
            with_room(page, room)
            box, *chart, names, sizes = page.evaluate("""panel => { const all = document.querySelector(panel), svg = all.querySelector('.ridge svg'), {width, height} = svg.getBoundingClientRect(), drawn = svg.querySelector('text');
                const size = el => parseFloat(getComputedStyle(el).fontSize), says = el => [...el.childNodes].some(one => one.nodeType === 3 && one.data.trim()) && el.checkVisibility() && !el.closest('svg, .tip');
                return [svg.getAttribute('viewBox'), width, height, size(drawn) * drawn.getScreenCTM().a, svg.querySelectorAll('.jump').length, [...new Set([...all.querySelectorAll('*')].filter(says).map(size))].sort((a, b) => a - b)]; }""", panel)
            assert (box, names) == ("0 0 400 172", 0), (view, room, box, names)
            assert all(abs(is_now - was) < 0.1 for is_now, was in zip(chart, AS_BEFORE[view, room], strict=True)), (view, room, chart)
            assert sizes == letters, (view, room, sizes)


def check_a_chart_with_the_focus_is_the_one_of_its_form(site: Callable[..., Site]) -> None:
    """The dot that has the focus has it in the new chart as well, over 1100 px
    either way, by the mouse and by the keyboard, and the chart goes on to
    follow its width and the news."""
    s, page, said = in_full(site)

    def drawn() -> list:
        return page.evaluate("""() => { const plot = document.querySelector('.thread-panel .ridge'), svg = plot.querySelector('svg'), {width, height} = svg.getBoundingClientRect();
            const at = document.activeElement, dot = at.getBoundingClientRect(), box = plot.getBoundingClientRect();
            return [svg.getAttribute('viewBox'), Math.round(width), Math.round(height), plot.querySelectorAll('text.jump').length > 0,
                [...new Set([...svg.querySelectorAll('text')].map(el => Math.round(parseFloat(getComputedStyle(el).fontSize) * el.getScreenCTM().a * 100) / 100))],
                at.dataset.k ?? at.tagName, plot.contains(at) && dot.left >= box.left - 12 && dot.right <= box.right + 12, plot.querySelector('.tip').hidden]; }""")

    dots = page.locator(".thread-panel .ridge .at")
    for dot in (dots.last, dots.first):
        with_room(page, 1380)
        key = dot.get_attribute("data-k")
        dot.click()
        for room in (700, 1100, 1380, 1048, 1616, 400, 1380):
            with_room(page, room)
            page.wait_for_timeout(100)
            box, width, height, has_names, letters, focus, is_there, is_quiet = drawn()
            assert (focus, is_there, is_quiet) == (key, True, False), (room, focus, is_there, is_quiet)
            if room >= 1100:
                assert box == f"0 0 {width} 220" and height == 220 and has_names and letters == [9], (room, box, width, height, has_names, letters)
            else:
                assert box == "0 0 400 172" and not has_names and len(letters) == 1 and abs(letters[0] - 9 * width / 400) < 0.05, (room, box, width, height, has_names, letters)
        said["context"]["tokens"] += 1_000
        said["context"]["growth"] = [*said["context"]["growth"][:-1], [said["context"]["growth"][-1][0], said["context"]["tokens"]]]
        poll(page)
        page.get_by_text(f"{kilo(said['context']['tokens'])} of 167k").wait_for(timeout=8_000)
        assert drawn()[0].endswith(" 220") and drawn()[5] == key, drawn()
        with_room(page, 1200)
        page.wait_for_timeout(100)
        assert drawn()[:3] == [f"0 0 {drawn()[1]} 220", drawn()[1], 220], drawn()


def check_the_columns_place_outlives_the_page(site: Callable[..., Site]) -> None:
    """Left for another address in the same tab, or for another machine's page,
    and come back to by the browser's Back or by the strip's link: the page and
    the right column are where they were, in a new document each time. Beside
    the other machine stands the first one's answer for the thread."""
    s, page, _ = in_full(site, events=30)
    with page.expect_response(re.compile(r"/api/thread(\?.*)?$")) as got:
        poll(page)
    answer = got.value.json()
    both = two(site)
    both.pair()
    theirs = both.open(DESK)
    answers(theirs, "/api/thread", lambda document: (document.clear(), document.update(answer)))
    with_room(theirs, 1380)
    go(theirs, f"#/thread/{SHOP}")

    def comes_back(page: Page, way: str, leaves: Callable[[], object], returns: Callable[[], object]) -> None:
        page.locator(KNOWN).wait_for()
        scrolled(page, 0, 0)
        was = scrolled(page, 600, 120)
        assert (was["page"], was["column"]) == (600, 120), (way, was)
        page.evaluate("window.isTheSame = true")
        leaves()
        returns()
        page.locator(KNOWN).wait_for()
        soon(page, lambda: (places(page)["page"], places(page)["column"]) == (600, 120))
        assert not page.evaluate("window.isTheSame"), way

    comes_back(page, "Back from another address", lambda: page.goto("about:blank"), page.go_back)
    comes_back(theirs, "Back from another machine", lambda: goes_to(theirs, LAPTOP), theirs.go_back)
    comes_back(theirs, "the strip's link", lambda: goes_to(theirs, LAPTOP), lambda: theirs.locator("#away").get_by_role("link", name=f"Back to {DESK}").click())


def check_a_group_that_outgrows_the_story_stays_under_the_pointer(site: Callable[..., Site]) -> None:
    """The column goes with the page once it is the longer one. That waits
    until both stand at their beginning, so nothing moves under the hand."""
    s, page, said = in_full(site, events=12)
    now, count = scrolled(page, 0), 12
    while now["story"]["height"] < now["whole"] + 20:
        count += 1
        said["story"]["events"] = events_of(count)
        poll(page)
        soon(page, lambda: page.locator("#story .story > li").count() == count)
        now = places(page)
        assert count < 30, now
    scrolled(page, END, 0)
    spot = page.locator("#fills .twisty", has_text="Memory and notes")
    before = spot.bounding_box()
    spot.click()
    page.wait_for_timeout(200)
    after = places(page)
    assert after["whole"] > after["story"]["height"] and after["scrolls"], (count, after)
    assert before and spot.bounding_box() == before, (before, spot.bounding_box())
    now = scrolled(page, 0, 0)
    assert not now["scrolls"], now
    assert scrolled(page, 600)["page"] == 600
    seen = spot.bounding_box()
    said["story"]["events"] = events_of(29)
    poll(page)
    soon(page, lambda: page.locator("#story .story > li").count() == 29)
    page.wait_for_timeout(200)
    assert places(page)["scrolls"], places(page)
    now = spot.bounding_box()
    assert seen and now and abs(now["y"] - seen["y"]) < 1, ("the column that begins to stay shows something else", seen, now)


def check_a_half_typed_text_moves_with_its_part(site: Callable[..., Site]) -> None:
    """The window is drawn over 1100 px and back while somebody types what
    the compaction should keep, or in a draft: text, focus and cursor stay."""
    s, page, said = in_full(site)

    def moves(field: Locator, text: str) -> None:
        page.keyboard.type(text)
        for _ in range(3):
            page.keyboard.press("ArrowLeft")
        key = focused(page)
        for room in (1000, 1380, 600, 1200):
            with_room(page, room)
            page.wait_for_timeout(100)
            now = page.evaluate("[document.activeElement.value, document.activeElement.selectionStart, document.activeElement.selectionEnd]")
            assert places(page)["isSpread"] is (room >= 1100) and focused(page) == key and now == [text, len(text) - 3, len(text) - 3], (room, focused(page), now)
            box = field.bounding_box()
            assert box and 0 <= box["y"] and box["y"] + box["height"] <= 900, (room, box)

    field = page.locator("input[data-k^='compact text']")
    field.focus()
    moves(field, "Keep the prices")
    field.fill("")
    page.locator("#needs").get_by_role("button", name="Edit").first.click()
    page.keyboard.press("ControlOrMeta+a")
    moves(page.get_by_label("What happened"), "In my own words")


TABBED = """() => { const at = document.activeElement; if (!at || at === document.body) return null;
  const part = at.closest('.thread-panel, .fills, #needs, #project, #story'), box = at.getBoundingClientRect();
  return [part ? part.id || part.classList[0] : at.closest('footer') ? 'foot' : at.closest('.thread') ? 'top' : 'frame', at.dataset.k ?? at.tagName, box.top, box.bottom]; }"""


def check_tab_follows_what_is_seen_in_every_form(site: Callable[..., Site]) -> None:
    """From the panel to the right column and then into the story; the
    drafts and the project come before the story in the wide form alone.
    What the focus comes to is in sight, and axe finds nothing."""
    s, page, said = in_full(site, events=12)
    column = ["fills", "needs", "project", "story"]
    for room, wanted in ((400, ["fills", "story", "needs", "project"]), (900, ["fills", "story", "needs", "project"]), (1380, column)):
        with_room(page, room)
        said["story"]["events"] = events_of(300 if room == 1380 else 12)
        said["story"]["commands"] = [{"kind": "command", "at": "2026-03-10T05:59:30Z", "said": "make bread", "failed": False}]
        poll(page)
        page.locator("#story").get_by_role("button", name="Show commands").or_(page.get_by_role("button", name="Hide commands")).wait_for(timeout=8_000)
        for scheme in ("light", "dark"):
            page.emulate_media(color_scheme=scheme)
            no_findings(page)
        page.evaluate("scrollTo(0, 0)")
        page.locator("button[data-k^='compact ']").focus()
        parts, seen = ["thread-panel"], []
        for _ in range(60):
            page.keyboard.press("Tab")
            at = page.evaluate(TABBED)
            if not at or at[0] in ("foot", "frame"):
                break
            assert at[2] >= -1 and at[3] <= 901, (room, at)
            seen.append(at[1])
            if parts[-1] != at[0]:
                parts.append(at[0])
        assert parts == ["thread-panel", *wanted], (room, parts, seen)
    region = page.get_by_role("region", name="Beside the story")
    assert region.locator(".fills").count() == region.locator("#needs").count() == region.locator("#project").count() == 1


def check_no_half_of_the_panel_is_empty(site: Callable[..., Site], shots: Path) -> None:
    """v25/07, prd 3: without a chart compacting stands at the right. Without
    both, the number, the bar and the legend take the whole width. Without a
    context there is no panel, and without anything beside it the story is
    alone."""
    s, page, said = in_full(site, events=40)
    halves = """() => [...document.querySelector('.thread-panel').children].map(el => { const {left, right, top, bottom} = el.getBoundingClientRect(); return [el.className, left, right, top, bottom, el.textContent.length]; })"""

    def drawn(name: str, without: str) -> list:
        poll(page)
        soon(page, lambda: page.locator(without).count() == 0)
        page.wait_for_timeout(100)
        no_text_over_text(page, name)
        scrolled(page, 0)
        page.screenshot(path=shots / f"panel-{name}.png")
        return page.evaluate(halves) if page.locator(".thread-panel").count() else []

    said["context"]["growth"] = []
    left, right = drawn("without-a-chart", ".thread-panel .ridge")
    assert left[0] == "how-full" and right[0] == "compacting" and right[1] > left[2] and right[5] > 20, (left, right)
    said["frees"] = None
    said["context"].update(limit=None, share=None, compact=False)
    parts = drawn("without-both", ".thread-panel .compacting")
    panel = places(page)["panel"]
    assert [part[0].split()[0] for part in parts] == ["figure", "bar", "legend-row"], parts
    assert all(a[2] < b[1] and a[3] < b[4] and b[3] < a[4] for a, b in zip(parts, parts[1:], strict=False)), parts
    assert parts[0][1] <= panel["left"] + 17 and parts[-1][2] >= panel["right"] - 60, (parts, panel)
    said["context"].update(growth=grown_thread(7)["growth"])
    left, right = drawn("without-compacting", ".thread-panel > .figure")
    assert left[0] == "how-full" and right[0] == "grew", (left, right)

    said["context"] = None
    assert drawn("without-a-context", ".thread-panel") == []
    now = scrolled(page, 0)
    assert now["story"]["left"] == now["view"]["left"] and now["drafts"]["left"] > now["story"]["right"] and abs(now["story"]["top"] - now["beside"]["top"]) < 8, now
    said.update(drafts=[], project=None)
    drawn("alone", ".beside")
    now = places(page)
    assert now["story"]["width"] == now["view"]["width"], now


def check_a_scrollbar_that_takes_room_changes_no_form(site: Callable[..., Site]) -> None:
    """Where scrollbars take room, the form that needs one would lose the
    room that it was chosen for, and get it back without it."""
    s = site(shop, page_world)
    browser = s.context.browser.browser_type.launch(ignore_default_args=["--hide-scrollbars"])  # type: ignore[union-attr]
    try:
        context = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce")
        context.clock.install(time=ui_world.NOW)
        page = context.new_page()
        page.goto(s.new_link())
        page.wait_for_selector("#app[aria-busy=false]")
        page.evaluate("""() => { const sheet = new CSSStyleSheet(); sheet.replaceSync('html::-webkit-scrollbar { width: 15px; }'); document.adoptedStyleSheets = [sheet]; }""")
        go(page, f"#/thread/{SHOP}")
        said = made_up_thread(page, 300)
        page.locator(KNOWN).wait_for()
        for events, bar in ((300, 15), (1, 0), (300, 15)):
            said["story"]["events"] = events_of(events)
            poll(page)
            soon(page, lambda events=events: page.locator("#story .story > li").count() == events)
            page.set_viewport_size({"width": 1400, "height": 900 if bar else 2000})
            page.evaluate("""() => { window.drawn = 0; new MutationObserver(() => { window.drawn += 1; }).observe(document.getElementById('app'), {childList: true, subtree: true}); }""")
            page.wait_for_timeout(500)
            took = page.evaluate("innerWidth - document.documentElement.clientWidth")
            assert took == bar and page.evaluate(ROOM) == 1100 - bar, (events, took, page.evaluate(ROOM))
            assert places(page)["isSpread"] and page.evaluate("window.drawn") <= 3, (events, page.evaluate("window.drawn"))
            fits(page, "the thread beside a scrollbar")
    finally:
        browser.close()


def reads_much(vault: Path) -> None:
    """`shop`, whose bakery thread took in three large files: a note that its
    account may know of, one that it may not, and another repo's file."""
    shop(vault)
    code = vault.parent / "code"
    log = page_world.Transcript(page_world.BAKERY, code / "Shop-Site")
    log.prompt("What do we have on ovens?")
    log.tool("mcp__my-notes__read_note", {"path": "01-Projects/Bakery/Oven.md"}, "y" * 80_000, 10_000)
    log.tool("mcp__my-notes__read_note", {"path": "01-Projects/Garden/Garden.md"}, "x" * 60_000, 30_000)
    log.tool("Read", {"file_path": str(code / "Garden" / "beds.py")}, "z" * 40_000, 45_000)
    log.tool("Bash", {"command": "ls"}, "beds.py", 55_000)
    log.save(vault.parent / "home" / ".claude-acme")


def check_an_account_sees_at_a_jump_what_its_tip_has(site: Callable[..., Site]) -> None:
    """Eval 6: the page names the garden's note and file to the personal
    account and says to the other one only that they are a note and a file, at
    the jump, in the tip and in the text alternative alike."""
    s = site(reads_much, page_world)
    theirs, mine = s.beside("thread-bakery", "acme"), s.page
    go(mine, "#/thread/thread-bakery")
    seen = {}
    for who, page in (("acme", theirs), ("personal", mine)):
        with_room(page, 1380)
        page.locator(".thread-panel text.jump").first.wait_for(timeout=12_000)
        names = page.evaluate("[...document.querySelectorAll('.thread-panel text.jump tspan')].map(el => el.textContent)")
        tips = page.evaluate("[...document.querySelectorAll('.thread-panel .ridge .at')].map(el => el.dataset.label).filter(Boolean)")
        assert len(names) == 3 and set(names) <= set(tips), (who, names, tips)
        seen[who] = (sorted(names), page.evaluate("document.querySelector('.thread-panel').outerHTML"))
    assert seen["acme"][0] == ["Oven.md", "a file", "a vault note"], seen["acme"][0]
    assert seen["personal"][0] == ["Garden.md", "Oven.md", "beds.py"], seen["personal"][0]
    for word in ("Garden", "beds"):
        assert word not in seen["acme"][1] and word in seen["personal"][1], word


def check_a_note_opens_over_the_right_column(site: Callable[..., Site]) -> None:
    """The reader lies over the column that stays, and closing it finds both as they were."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    with_room(page, 1380)
    page.locator("#fills .free").wait_for(timeout=12_000)
    said = made_up_thread(page, 300)
    said["story"]["events"][60:60] = [{"kind": "read", "at": said["story"]["events"][60]["at"], "path": OVEN}]
    poll(page)
    link = page.locator("#story").get_by_role("link", name="Oven")
    link.wait_for()
    scrolled(page, 0, 0)
    opens(page, "Memory and notes")
    was = scrolled(page, 3_000, 60)
    assert (was["page"], was["column"]) == (3_000, 60), was
    link.click()
    peek_of(page).get_by_role("link", name="Open note").wait_for()
    for down in (100, 500):
        assert page.evaluate("([x, y]) => !!document.elementFromPoint(x, y).closest('#peek')", [was["beside"]["right"] - 60, was["beside"]["top"] + down]), "the column lies over the reader"
    page.wait_for_timeout(300)
    page.keyboard.press("Escape")
    soon(page, lambda: peek_of(page).count() == 0)
    now = places(page)
    assert (now["page"], now["column"]) == (was["page"], was["column"]) and now["beside"]["left"] == was["beside"]["left"], now
