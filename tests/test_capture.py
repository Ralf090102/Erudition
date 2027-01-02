"""Writing a line typed on the page as a note in the viewer's inbox (v19/01):
one new note a capture, in the account's own inbox and nowhere else, once
however often the page asks."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import threading
from contextlib import closing
from pathlib import Path

import pytest
from conftest import approve

from erudition import access, capture, config, dailynote, lint, search_index
from erudition.interface import load_interface
from erudition.manifest import load_manifest

NOW = dt.datetime(2026, 12, 22, 15, 4, 5, tzinfo=dt.timezone(dt.timedelta(hours=8)))
AT = "2026-12-22 1504"
INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}-{dd}.md"

[types.project]
required = ["type"]

[types.capture]
required = ["type", "captured"]
"""
MANIFEST = """\
[notes]
interface = "System/note-interface.toml"

[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme"
grants = [{grants}]

[zones."professional/acme"]
notes = [{notes}]

[zones."shared/inbox"]
notes = ["00-Inbox/Shared"]
"""
OWN = '{ zone = "professional/acme", allow = ["read", "write", "log"] }'
SHARED = '{ zone = "shared/inbox", allow = ["read", "write"] }'


def conf(vault: Path, auto_commit: bool = False) -> config.EruditionConfig:
    return config.EruditionConfig(vault, auto_commit, config.DEFAULT_TAXONOMY, "Memory", None, "Memory/CURRENT.md",
                                  "System/machines.toml", None)


def put(vault: Path, rel: str, text: str) -> Path:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def acme(vault: Path, notes: str = '"01-Projects/Acme", "00-Inbox/Acme"', grants: str = f"{OWN}, {SHARED}") -> access.AccountView:
    """The work account's view, its table approved with these zones and grants."""
    put(vault, "System/note-interface.toml", INTERFACE)
    put(vault, "System/machines.toml", MANIFEST.replace("{notes}", notes).replace("{grants}", grants))
    approve(vault)
    table = access.load_lock(vault)
    assert isinstance(table, access.AccessTable)
    return access.AccountView("acme", table, vault)


@pytest.fixture(autouse=True)
def as_personal(monkeypatch):
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)


def written(vault: Path) -> list[str]:
    return sorted(path.relative_to(vault).as_posix() for path in vault.rglob("00-Inbox/**/*.md"))


def add(vault: Path, text: str, id: str = "one", view: access.AccountView | None = None) -> str:
    return capture.add(conf(vault), id, text, view, NOW)["path"]


# --- the note ------------------------------------------------------------------------


def test_a_personal_capture_is_one_note_in_the_inbox(tmp_path):
    answer = capture.add(conf(tmp_path), "one", "Ask about the seed list", None, NOW)
    assert answer == {"state": "done", "path": f"00-Inbox/{AT} Ask about the seed list.md", "warnings": []}
    assert (tmp_path / answer["path"]).read_bytes().decode() == \
        "---\ntype: capture\ncaptured: 2026-12-22T15:04:05+08:00\n---\n\nAsk about the seed list\n"


@pytest.mark.parametrize("text, name", [
    ("a:b?#[x] \\/ *c* | <d>^", "abx c d"),
    ("con", "Capture"), ("LPT9", "Capture"), ("console", "console"),
    ("???", "Capture"), (".hidden. . ", "hidden"),
    ("one two " * 10, "one two one two one two one two one two one two one two one"),
    ("x" * 90, "x" * 60),
    ("\N{SEEDLING}" * 80, "\N{SEEDLING}" * 50),
    ("cafe\N{COMBINING ACUTE ACCENT}", "caf\N{LATIN SMALL LETTER E WITH ACUTE}"),
])
def test_the_name_is_the_first_words_that_every_system_can_write(tmp_path, text, name):
    assert add(tmp_path, text) == f"00-Inbox/{AT} {name}.md"
    assert (tmp_path / f"00-Inbox/{AT} {name}.md").read_text(encoding="utf-8").endswith(f"\n\n{text.strip()}\n")


@pytest.mark.parametrize("text, body", [("# not a title", "# not a title"), ("---\ntype: project", "--- type: project"),
                                        (" one\r\ntwo\N{LINE SEPARATOR}three\t", "one two three")])
def test_the_text_stays_one_line_of_body(tmp_path, text, body):
    note = (tmp_path / add(tmp_path, text)).read_text(encoding="utf-8")
    assert note.split("---\n\n", 1)[1] == f"{body}\n" and lint.parse_frontmatter(note)[0]["type"] == "capture"


@pytest.mark.parametrize("text", ["", " \n\t", "x" * 501, "half \ud83d"])
def test_a_text_that_is_empty_too_long_or_unreadable_is_not_written(tmp_path, text):
    with pytest.raises(ValueError):
        add(tmp_path, text)
    assert written(tmp_path) == [] and add(tmp_path, "x" * 500)


def test_a_taken_name_gets_a_number_whatever_its_case(tmp_path):
    put(tmp_path, f"00-Inbox/{AT} ORDER seeds.md", "mine\n")
    assert [add(tmp_path, "Order seeds", id) for id in "abc"] == [f"00-Inbox/{AT} Order seeds {n}.md" for n in (2, 3, 4)]
    assert (tmp_path / f"00-Inbox/{AT} ORDER seeds.md").read_text(encoding="utf-8") == "mine\n"


# --- whose inbox ---------------------------------------------------------------------


@pytest.mark.parametrize("notes", ['"01-Projects/Acme", "00-Inbox/Acme"', '"00-Inbox/Acme", "00-Inbox/Acme/todo.md"'])
def test_an_account_writes_to_its_own_inbox_and_never_one_it_shares(tmp_path, notes):
    view = acme(tmp_path, notes)
    rel = add(tmp_path, "Order seeds", view=view)
    assert rel == f"00-Inbox/Acme/{AT} Order seeds.md" and written(tmp_path) == [rel]
    assert "touched_by" not in (tmp_path / rel).read_text(encoding="utf-8")
    assert capture.has_inbox(tmp_path, view)


@pytest.mark.parametrize("notes, grants", [
    ('"01-Projects/Acme"', f"{OWN}, {SHARED}"),
    ('"00-Inbox/Acme", "00-Inbox/Acme-Two"', OWN),
    ('"00-Inbox/Acme"', '{ zone = "professional/acme", allow = ["read"] }'),
    ('"00-Inbox/Acme"', SHARED),
], ids=["no entry", "two entries", "read only", "only the shared one"])
def test_an_account_with_no_inbox_of_its_own_to_write_to_is_refused(tmp_path, notes, grants):
    view = acme(tmp_path, notes, grants)
    with pytest.raises(capture.NoInbox) as refused:
        add(tmp_path, "Order seeds", view=view)
    assert refused.value.rule and not capture.has_inbox(tmp_path, view)
    assert written(tmp_path) == [] and not (tmp_path / "00-Inbox").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs a right the CI account hasn't got")
@pytest.mark.parametrize("folder", ["00-Inbox", "00-Inbox/Acme"])
def test_an_inbox_that_leads_out_of_the_vault_is_refused(tmp_path, folder):
    vault, outside = tmp_path / "vault", tmp_path / "outside"
    outside.mkdir()
    view = acme(vault) if "/" in folder else None
    (vault / folder).parent.mkdir(parents=True, exist_ok=True)
    (vault / folder).symlink_to(outside, target_is_directory=True)
    with pytest.raises(capture.NoInbox):
        add(vault, "Order seeds", view=view)
    assert not capture.has_inbox(vault, view) and list(outside.iterdir()) == []


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs a right the CI account hasn't got")
@pytest.mark.parametrize("target", ["02-Areas", "00-Inbox/Shared"])
def test_an_accounts_inbox_that_leads_to_another_zone_is_refused(tmp_path, target):
    """A personal folder, and the shared inbox the account may write to."""
    view = acme(tmp_path)
    (tmp_path / target).mkdir(parents=True)
    (tmp_path / "00-Inbox").mkdir(exist_ok=True)
    (tmp_path / "00-Inbox/Acme").symlink_to(tmp_path / target, target_is_directory=True)
    with pytest.raises(capture.NoInbox):
        add(tmp_path, "Order seeds", view=view)
    assert not capture.has_inbox(tmp_path, view) and list((tmp_path / target).iterdir()) == []


def test_the_personal_page_has_an_inbox_before_its_folder_exists(tmp_path):
    assert capture.has_inbox(tmp_path, None) and not (tmp_path / "00-Inbox").exists()


# --- once an id ----------------------------------------------------------------------


def again(vault: Path, text: str, id: str, minutes: int = 5) -> dict:
    """The page asking once more, `minutes` later, for an answer it never got."""
    return capture.add(conf(vault), id, text, None, NOW + dt.timedelta(minutes=minutes))


def test_a_repeat_answers_the_same_path_and_writes_nothing(tmp_path):
    rel = add(tmp_path, "Order seeds")
    assert again(tmp_path, "Order seeds", "one") == {"state": "kept", "path": rel, "warnings": []}
    (tmp_path / rel).unlink()
    assert again(tmp_path, "Order seeds", "one")["path"] == rel and written(tmp_path) == []


class Crash(BaseException):
    """The process ending at this point."""


def crashing(monkeypatch, vault: Path, on: str) -> None:
    """`add` dies at its write to the `on` file: the note, or the ids once
    the note is there."""
    real = dailynote.write_atomic

    def write(root, target, text, newline=None):
        note = target.suffix == ".md"
        if note if on == "note" else not note and written(vault):
            raise Crash
        real(root, target, text, newline=newline)

    with monkeypatch.context() as patched, pytest.raises(Crash):
        patched.setattr(dailynote, "write_atomic", write)
        add(vault, "Order seeds")


def test_a_capture_that_crashed_before_its_note_is_written_once_where_it_said(tmp_path, monkeypatch):
    crashing(monkeypatch, tmp_path, "note")
    assert written(tmp_path) == []
    assert add(tmp_path, "Order seeds", "two") == f"00-Inbox/{AT} Order seeds 2.md"
    answer = again(tmp_path, "Order seeds", "one")
    assert answer["state"] == "done" and answer["path"] == f"00-Inbox/{AT} Order seeds.md"
    assert again(tmp_path, "Order seeds", "one")["state"] == "kept"
    assert written(tmp_path) == [f"00-Inbox/{AT} Order seeds 2.md", f"00-Inbox/{AT} Order seeds.md"]


def test_a_capture_that_crashed_after_its_note_is_not_written_again(tmp_path, monkeypatch):
    crashing(monkeypatch, tmp_path, "ids")
    [rel] = written(tmp_path)
    before = (tmp_path / rel).read_bytes()
    assert again(tmp_path, "Order seeds", "one")["path"] == rel
    assert written(tmp_path) == [rel] and (tmp_path / rel).read_bytes() == before
    (tmp_path / rel).unlink()
    assert again(tmp_path, "Order seeds", "one")["state"] == "kept" and written(tmp_path) == []


def test_a_capture_that_crashed_is_not_taken_for_a_note_that_came_since(tmp_path, monkeypatch):
    """A note of the name it was promised, from another machine, say."""
    crashing(monkeypatch, tmp_path, "note")
    theirs = put(tmp_path, f"00-Inbox/{AT} Order seeds.md", "---\ntype: capture\n---\n\nOrder seeds, theirs\n")
    answer = again(tmp_path, "Order seeds", "one")
    assert (answer["state"], answer["path"]) == ("done", "00-Inbox/2026-12-22 1509 Order seeds.md")
    assert theirs.read_text(encoding="utf-8").endswith("theirs\n") and len(written(tmp_path)) == 2


@pytest.mark.parametrize("edit", [lambda text: text + "Two bags.\n", lambda text: text.replace("Order seeds", "Order bulbs"),
                                  lambda text: text.replace("type: capture\n", "type: capture\ntags: [garden]\n").replace("\n", "\r\n")])
def test_a_capture_that_crashed_is_known_though_its_note_was_edited_since(tmp_path, monkeypatch, edit):
    """By the second at which it was captured, which the list of ids holds."""
    crashing(monkeypatch, tmp_path, "ids")
    [rel] = written(tmp_path)
    edited = edit((tmp_path / rel).read_text(encoding="utf-8")).encode()
    (tmp_path / rel).write_bytes(edited)
    assert again(tmp_path, "Order seeds", "one") == {"state": "done", "path": rel, "warnings": []}
    assert written(tmp_path) == [rel] and (tmp_path / rel).read_bytes() == edited


def test_a_capture_of_another_second_is_another_ones(tmp_path, monkeypatch):
    crashing(monkeypatch, tmp_path, "note")
    put(tmp_path, f"00-Inbox/{AT} Order seeds.md", "---\ntype: capture\ncaptured: 2026-12-22T15:04:59+08:00\n---\n\nOrder seeds, theirs\n")
    assert again(tmp_path, "Order seeds", "one")["path"] == "00-Inbox/2026-12-22 1509 Order seeds.md"


def test_a_note_of_that_second_that_is_no_capture_is_another_ones(tmp_path, monkeypatch):
    crashing(monkeypatch, tmp_path, "ids")
    [rel] = written(tmp_path)
    put(tmp_path, rel, (tmp_path / rel).read_text(encoding="utf-8").replace("type: capture", "type: letter") + "And more.\n")
    assert again(tmp_path, "Order seeds", "one")["path"] == "00-Inbox/2026-12-22 1509 Order seeds.md"


def test_a_capture_that_a_release_before_left_open_is_known_by_its_text(tmp_path, monkeypatch):
    crashing(monkeypatch, tmp_path, "ids")
    [rel] = written(tmp_path)
    put(tmp_path, ".erudition/captures/personal.json", json.dumps({"ids": {"one": {"path": rel, "written": False}}}))
    assert again(tmp_path, "Order seeds", "one")["path"] == rel and written(tmp_path) == [rel]


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="chmod 000 denies reads only on POSIX non-root")
def test_a_capture_whose_note_is_held_is_asked_again_and_not_written_twice(tmp_path, monkeypatch):
    crashing(monkeypatch, tmp_path, "ids")
    [rel] = written(tmp_path)
    monkeypatch.setattr(dailynote, "_REPLACE_RETRY_SECONDS", 0.05)
    (tmp_path / rel).chmod(0)
    with pytest.raises(dailynote.Held):
        again(tmp_path, "Order seeds", "one")
    (tmp_path / rel).chmod(0o644)
    assert again(tmp_path, "Order seeds", "one")["path"] == rel and written(tmp_path) == [rel]


def test_the_newest_ids_are_kept_and_each_account_has_its_own(tmp_path):
    view = acme(tmp_path)
    for n in range(capture.KEPT_IDS + 1):
        add(tmp_path, f"note {n}", str(n))
    mine = add(tmp_path, "note 5", "5", view)
    assert mine == f"00-Inbox/Acme/{AT} note 5.md"
    assert [again(tmp_path, "x", str(n))["state"] for n in (1, capture.KEPT_IDS, 0)] == ["kept", "kept", "done"]


@pytest.mark.parametrize("held", ["not json", '{"ids": []}', '{"ids": {"one": 3}}', '{"ids": {"one": {"path": 4, "written": true}}}',
                                  '{"ids": {"one": {"path": "../out.md", "written": false}}}'])
def test_an_id_file_that_makes_no_sense_costs_no_capture(tmp_path, held):
    put(tmp_path, ".erudition/captures/personal.json", held)
    assert add(tmp_path, "Order seeds") == f"00-Inbox/{AT} Order seeds.md"
    assert again(tmp_path, "Order seeds", "one")["state"] == "kept" and not (tmp_path.parent / "out.md").exists()


def at_once(count: int, run) -> list[str]:
    """`run(n)` from `count` threads that start together; the paths they got."""
    ready, paths = threading.Barrier(count), []

    def one(n: int) -> None:
        ready.wait(30)
        paths.append(run(n))

    workers = [threading.Thread(target=one, args=(n,)) for n in range(count)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(60)
    return sorted(paths)


def test_captures_at_once_each_land_and_one_id_lands_once(tmp_path):
    same = at_once(4, lambda n: add(tmp_path, "Order seeds", "one"))
    assert same == [f"00-Inbox/{AT} Order seeds.md"] * 4 and written(tmp_path) == same[:1]
    apart = at_once(4, lambda n: add(tmp_path, "Order seeds", f"id {n}"))
    assert len(set(apart)) == 4 and sorted([*apart, same[0]]) == written(tmp_path)


# --- the vault around it -------------------------------------------------------------


def test_lint_has_nothing_new_to_say_after_captures(tmp_path):
    view = acme(tmp_path)
    put(tmp_path, "01-Projects/Acme/Order seeds.md", "---\ntype: project\n---\n")
    interface = load_interface(tmp_path, load_manifest(tmp_path))
    assert interface is not None

    def found() -> set[str]:
        return {finding.key for finding in lint.lint_vault(tmp_path, interface)}

    before = found()
    assert [add(tmp_path, text, text, who) for text, who in
            (("Order seeds", None), ("Order seeds again", view), ("- [ ] ## Log", None))]
    assert found() == before


def test_a_capture_is_searchable_and_committed(tmp_path):
    for args in (("init", "-q"), ("config", "user.email", "dev@example.invalid"), ("config", "user.name", "Dev")):
        git(tmp_path, *args)
    answer = capture.add(conf(tmp_path, True), "one", "Try the zucchini", None, NOW)
    assert answer["warnings"] == []
    assert git(tmp_path, "show", "--name-only", "--format=%s").split("\n") == \
        [f"erudition: capture {answer['path']}", "", answer["path"], ""]
    with closing(search_index.open_index(tmp_path)) as conn:
        assert conn.execute("SELECT path FROM notes_fts WHERE notes_fts MATCH 'zucchini'").fetchall() == [(answer["path"],)]


def git(vault: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(vault), *args], capture_output=True, text=True, encoding="utf-8", timeout=30,
                          check=True).stdout
