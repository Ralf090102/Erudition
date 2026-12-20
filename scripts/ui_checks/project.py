"""The project view's checks (v17/11): a project note as its facts, its
work, its activity and its links, from `/api/project`.

Run by scripts/ui_check.py, which gives every name used here. The worlds are
`page_world`'s Bakery (a project the personal account and acme may both
read) and Garden (personal only); a state the vault can't easily hold is
made by changing the server's answer (`answers`), which stands in for a
vault in that state."""

from __future__ import annotations

from ui_check import *  # noqa: F403

PROJECT = f"#/project/{BAKERY}"


def view_of(page: Page) -> Locator:
    return page.locator("#app .project")


def check_the_rails_project_row_opens_the_project_view(site: Callable[..., Site]) -> None:
    """Not the note reader: the project's facts, work and activity."""
    s = site(normal, page_world)
    page = s.page
    page.locator("#rail .projects a", has_text="Bakery").click()
    title(page, "Bakery")
    assert page.url.endswith(PROJECT), page.url
    view_of(page).wait_for()
    assert page.locator("#app .note").count() == 0
    for name in ("Why", "State", "Decisions", "Objectives", "Threads", "Activity", "Links"):
        view_of(page).get_by_role("heading", name=name, exact=True).wait_for()


def check_shoot_draft(site: Callable[..., Site], shots: Path) -> None:
    s = site(normal, page_world)
    go(s.page, PROJECT)
    view_of(s.page).wait_for()
    for width in WIDTHS:
        s.page.set_viewport_size({"width": width, "height": 900})
        s.page.wait_for_timeout(100)
        s.page.screenshot(path=shots / f"draft-{width}.png", full_page=True)
