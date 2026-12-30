"""The Roadmap of a project's repo (`/api/roadmap`, v19 ticket 03): how a
note's `repo:` names a folder, how `specs/` is read, and what an account is
told. The boards and plans here hold the shapes found in real ones on
2026-12-22; the repos are made-up folders beside `ui_world`'s vault."""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
from pathlib import Path

import pytest

import pace
import ui_world
from page_world import git
from within import in_short
from erudition import access, project, reader, render, roadmap
from erudition.access import load_lock

SHOP = "01-Projects/Shop/Shop.md"
BAKERY = "01-Projects/Bakery/Bakery.md"


def write(repo: Path, rel: str, text: str) -> None:
    ui_world.write(repo, f"specs/{rel}", text)


def plan(title: str, status: str | None = "done", body: str = "") -> str:
    said = f"status: {status}\n" if status else ""
    return f"---\nversion: x\n{said}build: sequential\n---\n\n# {title}\n\n{body}"


BOARD = """\
# Board

## v1 — building (orchestrated)

| Ticket | Status | Depends on | Wave | Evidence |
|---|---|---|---|---|
| [first](v1/tickets/01-first/prd.md) | GitHub half done 2026-12-10: the rest waits | — | 2 (steps 1–2), 4 (step 3) | ignored |
| plain name | steps 1–4 done of the nine there are | first | 1 | ignored |

## v2: words

| # | Ticket | Status |
|---|---|---|
| 01 | [one](v2/x.md) | done. All of it |
| 02 | [two](v2/x.md) | built, not released |
| 03 | [three](v2/x.md) |

## Not a version

| # | Ticket | Status |
|---|---|---|
| 01 | [stray](x.md) | ready |

## v9: `pipes` (Erudition 0.9.0; done)

| Release | Status |
|---|---|
| 0.9.0 | out on Friday |

| # | ticket | STATUS | Depends on | Wave |
|---|:--|---|---|--:|
| 01 | [a](v9/x.md) | done (`a | b` holds) | — | 1 |
| 02 | [b](v9/x.md) | done: `a \\| b`, and a word | 01 | 1 |
| 03 | [c](v9/x.md) | ready | 01, 02 | — |

A table of something else:

| # | Ticket | Status |
|---|---|---|
| 09 | [later](x.md) | ready |

## v10: now

| # | Ticket | Status | Depends on | Wave |
|---|---|---|---|---|
| 01 | [alpha](v10/x.md) | done: shown | — | 1 |
| 02 | [beta](v10/x.md) | ready | 01 | 2 |
"""
AMENDED = """\
**Goal:** the pipes hold,
in one table.

## Amendments

- 2026-12-10: a bullet
  that goes on
  - with one below it.
- 2026-12-11: another.

A paragraph, on
two lines.

| a | table |
|---|---|
| left | out |

### A heading left out

1. A numbered one.

```
code left out
```
"""


@pytest.fixture
def repo(tmp_path) -> Path:
    repo = tmp_path.resolve() / "Shop"
    write(repo, "board.md", BOARD)
    write(repo, "v1/plan.md", plan("v1: first steps", "building", "## Goal\n\nWalk before\nrunning.\n\nNot this.\n"))
    write(repo, "v2/plan.md", plan("v2: words", None))
    write(repo, "v9/plan.md", plan("v9: `pipes` (Erudition 0.9.0)", "done", AMENDED))
    write(repo, "v11/plan.md", plan("Eleven, untitled", "planning"))
    return repo


def versions(repo: Path) -> list[dict]:
    return roadmap.read(repo.resolve())["versions"]


def by_name(repo: Path) -> dict[str, dict]:
    return {version["name"]: version for version in versions(repo)}


# --- what specs/ says -------------------------------------------------------------------


def test_versions_are_ordered_by_number_and_the_building_ones_are_open(repo):
    found = versions(repo)
    assert [version["name"] for version in found] == ["v11", "v10", "v9", "v2", "v1"]
    assert [version["name"] for version in found if version["open"]] == ["v1"]
    write(repo, "v11/plan.md", plan("Eleven, untitled", "building"))
    assert [version["name"] for version in versions(repo) if version["open"]] == ["v11", "v1"]


def test_with_none_building_the_newest_is_open(repo):
    write(repo, "v1/plan.md", plan("v1: first steps", "done"))
    assert [version["name"] for version in versions(repo) if version["open"]] == ["v11"]


def test_a_version_has_its_plans_title_status_and_goal(repo):
    found = by_name(repo)
    said = {name: (v["title"], v["status"], v["build"], v["goal"], v["unread"]) for name, v in found.items()}
    assert said == {
        "v1": ("first steps", "building", "sequential", "Walk before running.", False),
        "v2": ("words", None, None, None, True),
        "v9": ("`pipes` (Erudition 0.9.0)", "done", "sequential", "the pipes hold, in one table.", False),
        "v10": ("now", None, None, None, False),
        "v11": ("Eleven, untitled", "planning", "sequential", None, False),
    }
    assert found["v2"]["waves"] == [] and found["v11"]["waves"] == []


def test_a_plan_that_isnt_text_couldnt_be_read(repo):
    (repo / "specs/v9/plan.md").write_bytes(b"---\nstatus: done\n---\n\xff\xfe")
    found = by_name(repo)["v9"]
    assert found["unread"] is True and found["title"] == "`pipes` (Erudition 0.9.0; done)"


@pytest.mark.parametrize("cell, status, evidence", [
    ("ready", "ready", ""),
    ("done: shown", "done", "shown"),
    ("done. All of it", "done", "All of it"),
    ("built, not released", "built", "not released"),
    ("done; then more", "done", "then more"),
    ("done (`a` holds)", "done", "(`a` holds)"),
    ("GitHub half done 2026-12-10: the rest", "GitHub half done 2026-12-10", "the rest"),
    ("steps 1–4 done of the nine there are", "steps", "1–4 done of the nine there are"),
    ("done on the Mac and on Windows: both", "done", "on the Mac and on Windows: both"),
    ("", "", ""),
    (": lost", "", "lost"),
])
def test_a_status_cell_is_a_status_and_its_evidence(cell, status, evidence):
    assert roadmap.split_status(cell) == (status, evidence)


def test_tickets_are_grouped_by_the_first_number_of_their_wave(repo):
    found = by_name(repo)
    names = {name: [(wave["wave"], [ticket["name"] for ticket in wave["tickets"]]) for wave in found[name]["waves"]] for name in found}
    assert names == {"v1": [(1, ["plain name"]), (2, ["first"])], "v2": [], "v9": [(1, ["a", "b"]), (None, ["c"])],
                     "v10": [(1, ["alpha"]), (2, ["beta"])], "v11": []}


def test_a_table_without_waves_is_one_list_and_says_the_rows_it_couldnt_read(repo):
    write(repo, "v2/plan.md", plan("v2: words"))
    found = by_name(repo)["v2"]
    assert [(wave["wave"], [(t["number"], t["name"], t["status"]) for t in wave["tickets"]]) for wave in found["waves"]] == [
        (None, [("01", "one", "done"), ("02", "two", "built")])]
    assert found["skipped"] == 1 and by_name(repo)["v9"]["skipped"] == 0


def test_a_bar_in_a_status_belongs_to_the_status(repo):
    tickets = by_name(repo)["v9"]["waves"][0]["tickets"]
    assert [(t["status"], t["evidence"], t["depends"]) for t in tickets] == [
        ("done", "(`a | b` holds)", ""), ("done", "`a | b`, and a word", "01")]


def test_a_ticket_says_what_it_waits_for(repo):
    found = by_name(repo)
    assert [t["depends"] for wave in found["v10"]["waves"] for t in wave["tickets"]] == ["", "01"]
    assert found["v9"]["waves"][1]["tickets"][0]["depends"] == "01, 02"


def test_amendments_are_top_level_items_and_paragraphs(repo):
    found = by_name(repo)
    assert found["v9"]["amendments"] == ["2026-12-10: a bullet that goes on · with one below it.", "2026-12-11: another.",
                                         "A paragraph, on two lines.", "A numbered one."]
    assert found["v1"]["amendments"] == []


def test_a_list_set_in_by_a_space_and_a_rule(repo):
    write(repo, "v9/plan.md", plan("v9: pipes", "done", "## Amendments\n\n - one\n - two\n   - below two\n\n---\n\n1. three\n   goes on\n\n***\n"))
    assert by_name(repo)["v9"]["amendments"] == ["one", "two · below two", "three goes on"]


def test_a_title_keeps_its_last_sign(repo):
    write(repo, "v9/plan.md", plan("v9: Move to C#"))
    write(repo, "v2/plan.md", plan("v2: closed ##"))
    assert [by_name(repo)[name]["title"] for name in ("v9", "v2")] == ["Move to C#", "closed"]


def test_an_items_second_paragraph_stays_with_it(repo):
    write(repo, "v9/plan.md", plan("v9: pipes", "done", "## Amendments\n\n- one\n\n  and more of it\n\n- two\n\n## After\n\n- not this\n"))
    assert by_name(repo)["v9"]["amendments"] == ["one and more of it", "two"]


def test_a_board_alone_and_plans_alone_are_drawn_with_what_is_known(repo, tmp_path):
    (repo / "specs/board.md").unlink()
    assert [version["name"] for version in versions(repo)] == ["v11", "v9", "v2", "v1"]
    other = tmp_path / "Other"
    write(other, "board.md", BOARD)
    assert [(v["name"], v["title"]) for v in versions(other)] == [
        ("v10", "now"), ("v9", "`pipes` (Erudition 0.9.0; done)"), ("v2", "words"), ("v1", "v1 — building (orchestrated)")]


def test_only_version_folders_and_headings_count(repo):
    write(repo, "vNext/plan.md", plan("vNext: no"))
    write(repo, "v3-old/plan.md", plan("v3-old: no"))
    (repo / "specs/v4").mkdir()
    write(repo, "board.md", BOARD + "\n## v5.1: no\n\n## v6beta: no\n\n### v7: no\n\n```\n## v8: no\n```\n")
    assert [version["name"] for version in versions(repo)] == ["v11", "v10", "v9", "v2", "v1"]


def test_a_chapter_is_no_version_and_ends_the_one_before(repo):
    write(repo, "board.md", BOARD + "\n## v12: bare\n\n# v3: a chapter\n\n| Ticket | Status |\n|---|---|\n| stray | ready |\n")
    found = by_name(repo)
    assert "v3" not in found and found["v12"]["waves"] == []


def test_a_board_that_isnt_text_is_said_and_the_plans_are_still_read(repo, tmp_path):
    """A roadmap without its tickets, or none, for no reason given would read
    as a repo that plans nothing."""
    before = roadmap.read(repo)
    (repo / "specs/board.md").write_bytes(BOARD.encode() + b"\xff")
    found = roadmap.read(repo)
    assert (before["state"], before["board_unread"], found["state"], found["board_unread"]) == ("ok", False, "ok", True)
    assert [(v["name"], v["waves"]) for v in found["versions"]] == [("v11", []), ("v9", []), ("v2", []), ("v1", [])]
    other = tmp_path.resolve() / "Other"
    write(other, "board.md", "")
    assert roadmap.read(other) == {"state": "empty", "versions": [], "board_unread": False}
    (other / "specs/board.md").write_bytes(b"\xff")
    assert roadmap.read(other) == {"state": "empty", "versions": [], "board_unread": True}


def test_a_byte_order_mark_is_no_part_of_the_text(repo, tmp_path):
    before = versions(repo)
    for path in (repo / "specs").rglob("*.md"):
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    assert versions(repo) == before
    other = tmp_path / "Other"
    write(other, "board.md", "\ufeff## v1: first line\n")
    assert [v["title"] for v in versions(other)] == ["first line"]


def test_a_number_no_version_has_breaks_nothing(repo):
    long = "9" * 5000
    write(repo, "board.md", f"## v{long}: no\n\n## v1: yes\n\n| Ticket | Status | Wave |\n|---|---|---|\n| a | ready | {long} |\n| b | ready | 2 |\n")
    write(repo, f"v{long[:200]}/plan.md", plan("no"))
    assert [v["name"] for v in versions(repo)] == ["v11", "v9", "v2", "v1"]
    assert [t["name"] for wave in by_name(repo)["v1"]["waves"] for t in wave["tickets"]] == ["b", "a"]


LARGE = pytest.mark.parametrize("text", [
    "## v7: a\n\n| Ticket | Status |\n|---|---|\n| " + "[" * 300_000 + " | ready |\n",
    "## v7: a\n\n| Ticket | Status |\n|---|---|\n| " + "[a](" * 80_000 + " | ready |\n",
    "".join(f"## v{n}: a\n" for n in range(20_000)),
    "## v7: a\n\n| Ticket | Status | Wave |\n|---|---|---|\n" + "".join(f"| t{n} | ready | {n} |\n" for n in range(20_000)),
    "## v7: " + " " * 100_000 + "x\n",
], ids=["brackets", "links", "versions", "waves", "spaces"])


def title_in(text: str) -> str:
    return "x" if text.endswith(" x\n") else "a"


@LARGE
def test_a_board_of_a_few_hundred_kilobytes_never_holds_the_page_server(repo, text):
    """And its version is told. The time is the next test's."""
    write(repo, "board.md", in_short(text, 5_000))
    assert by_name(repo)["v7"]["title"] == title_in(text)


@pytest.mark.speed
@LARGE
def test_a_large_board_is_read_in_no_time(repo, within, text):
    """An account writes its own repo's board, and one server answers every
    account: each of these took from seconds to minutes."""
    write(repo, "board.md", text)
    found = within.passes(lambda: versions(repo), pace.SLOW)
    assert [version["title"] for version in found if version["name"] == "v7"] == [title_in(text)]


def test_a_windows_line_end_is_read_the_same(repo, tmp_path):
    before = versions(repo)
    for path in (repo / "specs").rglob("*.md"):
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert versions(repo) == before


# --- which folder `repo:` names ---------------------------------------------------------


@pytest.mark.parametrize("name", ["", ".", "..", "../Shop", "Shop/", "a/b", "a\\b", "C:\\code\\Shop", "C:", "~", "~/Shop", "~me", "/abs/Shop",
                                  "https://github.com/me/Shop", "git@github.com:me/Shop", "a\0b"])
def test_only_one_folder_name_is_a_repo(tmp_path, name):
    (tmp_path / "Shop").mkdir()
    assert roadmap.repo_folder(name, tmp_path) is None


def test_a_name_is_the_folder_under_projects_root(tmp_path):
    (tmp_path / "Shop").mkdir()
    assert roadmap.repo_folder("Shop", tmp_path) == (tmp_path / "Shop").resolve()
    assert roadmap.repo_folder("Shop", str(tmp_path)) == (tmp_path / "Shop").resolve()
    assert roadmap.repo_folder("Gone", tmp_path) == tmp_path.resolve() / "Gone"
    assert roadmap.repo_folder("Shop", None) is None


def link(at: Path, to: Path, folder: bool = True) -> None:
    try:
        at.symlink_to(to, target_is_directory=folder)
    except OSError:
        pytest.skip("this machine may not make links")


def test_a_folder_that_links_out_of_projects_root_is_no_repo(tmp_path):
    root, outside = tmp_path / "code", tmp_path / "outside"
    root.mkdir()
    write(outside, "board.md", BOARD)
    link(root / "Shop", outside)
    link(root / "Self", root)
    assert roadmap.repo_folder("Shop", root) is None and roadmap.repo_folder("Self", root) is None


def test_a_file_that_links_out_of_the_repo_isnt_read(repo, tmp_path):
    outside = tmp_path / "outside.md"
    outside.write_text(BOARD, encoding="utf-8")
    (repo / "specs/board.md").unlink()
    link(repo / "specs/board.md", outside, folder=False)
    assert "v10" not in by_name(repo)
    secret = tmp_path / "secret"
    write(secret, "v12/plan.md", plan("v12: secret"))
    link(repo / "specs/v12", secret / "specs/v12")
    assert "v12" not in by_name(repo)


def test_a_link_that_leads_to_itself_is_no_file(repo, tmp_path):
    """Following one raises RuntimeError before Python 3.13."""
    for path in (repo / "specs/board.md", repo / "specs/v9/plan.md"):
        path.unlink(missing_ok=True)
        path.parent.mkdir(exist_ok=True)
        link(path, path, folder=False)
    assert sorted(by_name(repo)) == ["v1", "v11", "v2"] and roadmap.read(repo)["board_unread"] is False
    shop = render.Entry("Shop", "p.md", repo=repo.name)
    render._attach_board(shop, str(repo.parent))
    assert shop.repo_path and shop.board is None


def test_a_repo_swapped_for_a_link_once_it_is_judged_isnt_read(repo, tmp_path):
    """The folder is judged, then read; who owns it may change it between."""
    other = tmp_path / "Other"
    write(other, "board.md", "## v7: another repo's\n")
    assert "v10" in by_name(repo)
    shutil.rmtree(repo)
    link(repo, other)
    assert roadmap.read(repo)["versions"] == []


def test_the_dashboard_reads_no_board_that_links_out_of_the_repo(tmp_path):
    outside, root = tmp_path / "board.md", tmp_path / "code"
    outside.write_text(BOARD, encoding="utf-8")
    (root / "Shop/specs").mkdir(parents=True)
    link(root / "Shop/specs/board.md", outside, folder=False)
    shop = render.Entry("Shop", "p.md", repo="Shop")
    render._attach_board(shop, str(root))
    assert shop.repo_path and shop.board is None


def test_the_dashboard_and_the_page_agree_on_the_folder(tmp_path):
    root = tmp_path / "code"
    write(root / "Shop", "board.md", BOARD)
    outside = tmp_path / "outside"
    write(outside, "board.md", BOARD)

    def entry(repo: str) -> render.Entry:
        found = render.Entry("Shop", "p.md", repo=repo)
        render._attach_board(found, str(root))
        return found

    shop, gone, path, up = entry("Shop"), entry("Gone"), entry(str(outside)), entry("../outside")
    assert shop.board and (shop.board.version, shop.board.open, shop.repo_missing) == ("v10", 1, False)
    assert gone.repo_missing and gone.board is None
    assert [(e.board, e.repo_path, e.repo_missing) for e in (path, up)] == [(None, None, False)] * 2


# --- what an account is told ------------------------------------------------------------


@pytest.fixture
def vault(tmp_path, monkeypatch) -> Path:
    """`ui_world`'s, on a machine whose projects are in `<tmp>/code`: the
    Bakery's repo is acme's by its origin, Garden's is nobody's."""
    vault = ui_world.build(tmp_path, monkeypatch)
    code = tmp_path / "code"
    manifest = vault / "System/machines.toml"
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text(text.replace("[hosts.my-laptop]", f"[hosts.my-laptop]\nprojects_root = {json.dumps(code.as_posix())}"), encoding="utf-8")
    for name, origin in (("Shop-Site", "https://github.com/acme/Shop-Site.git"), ("Garden", "https://github.com/me/Garden.git"), ("Notes", None)):
        write(code / name, "board.md", f"## v1: only {name}\n")
        git(code / name, "init", "-q")
        if origin:
            git(code / name, "remote", "add", "origin", origin)
    return vault


def named(vault: Path, repo: str | None, rel: str = BAKERY) -> None:
    said = f"repo: {repo}\n" if repo else ""
    ui_world.write(vault, rel, f"---\ntype: project\nstatus: building\n{said}---\n\n# A project\n")


def acme(vault: Path) -> access.AccountView:
    lock = load_lock(vault)
    assert isinstance(lock, access.AccessTable)
    return access.AccountView("acme", lock, vault)


def test_a_project_without_a_repo_has_no_roadmap(vault):
    for repo in (None, "https://github.com/me/x", "../Garden"):
        named(vault, repo)
        assert roadmap.document(ui_world.config(), BAKERY, None) is None, repo


def test_a_repo_with_no_specs_and_one_that_isnt_here(vault):
    named(vault, "Gone")
    assert roadmap.document(ui_world.config(), BAKERY, None) == {"state": "missing", "versions": [], "board_unread": False}
    (vault.parent / "code/Bare").mkdir()
    named(vault, "Bare")
    assert roadmap.document(ui_world.config(), BAKERY, None) == {"state": "empty", "versions": [], "board_unread": False}


def test_the_personal_account_sees_any_repo(vault):
    for repo in ("Shop-Site", "Garden", "Notes"):
        named(vault, repo)
        found = roadmap.document(ui_world.config(), BAKERY, None)
        assert found and (found["state"], found["versions"][0]["title"]) == ("ok", f"only {repo}")


def test_an_account_sees_only_a_repo_of_its_own_zone(vault):
    named(vault, "Shop-Site")
    found = roadmap.document(ui_world.config(), BAKERY, acme(vault))
    assert found and found["versions"][0]["title"] == "only Shop-Site"
    assert str(vault.parent) not in json.dumps(found)
    for repo in ("../Garden", str(vault.parent / "code/Shop-Site"), "Garden", "Notes", "Gone"):
        named(vault, repo)
        assert roadmap.document(ui_world.config(), BAKERY, acme(vault)) is None, repo


def test_a_link_to_another_repo_is_judged_as_that_repo(vault):
    code = vault.parent / "code"
    link(code / "Alias", code / "Garden")
    named(vault, "Alias")
    assert roadmap.document(ui_world.config(), BAKERY, None) and roadmap.document(ui_world.config(), BAKERY, acme(vault)) is None


def test_a_zone_that_claims_a_repo_by_its_name(vault):
    """Only such a repo can be told to be missing. A folder is judged by its
    own name, so a link with a claimed one opens nothing."""
    view, code = acme(vault), vault.parent / "code"
    zone = view.table.zones["professional/acme"]
    claims = dataclasses.replace(zone, repos=("Notes", "Gone", "Alias"))
    view = dataclasses.replace(view, table=dataclasses.replace(view.table, zones={**view.table.zones, zone.id: claims}))
    link(code / "Alias", code / "Garden")

    def told(repo: str) -> dict | None:
        named(vault, repo)
        return roadmap.document(ui_world.config(), BAKERY, view)

    assert [version["title"] for version in told("Notes")["versions"]] == ["only Notes"]
    assert told("Gone")["state"] == "missing" and told("Alias") is None


def test_a_note_the_account_may_not_read_and_one_that_is_no_project(vault):
    named(vault, "Shop-Site", "01-Projects/Garden/Garden.md")
    for rel in ("01-Projects/Garden/Garden.md", "01-Projects/Nope/Nope.md"):
        with pytest.raises(reader.NoNote):
            roadmap.document(ui_world.config(), rel, acme(vault))
    ui_world.write(vault, SHOP, "---\ntype: note\nrepo: Shop-Site\n---\n")
    with pytest.raises(project.NotAProject):
        roadmap.document(ui_world.config(), SHOP, None)


# --- this repo's own --------------------------------------------------------------------


@pytest.mark.texts
def test_this_repos_own_specs():
    here = Path(__file__).resolve().parent.parent
    found = versions(here)
    folders = {name for name in os.listdir(here / "specs") if name.startswith("v")}
    assert {version["name"] for version in found} == folders
    assert [version["name"] for version in found if version["unread"] or version["skipped"] or not version["goal"] or not version["waves"]] == []
