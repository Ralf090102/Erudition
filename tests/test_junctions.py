"""The Log, the search and the lists of notes go through no junction
(Windows' own link to a folder), which can lead in a circle.

A real junction needs Windows. Elsewhere a link stands in for it, with every
walk of Python's made to follow links, as it follows a junction there: that
shows what the code does about one, not what Windows does."""

from __future__ import annotations

import fnmatch
import os
import sys
from pathlib import Path

import pytest

import ui_world
from erudition import lint, logline, search_index
from erudition.vault import Vault

INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual"]
"""
NOTES = {"Daily/2026-12-05.md": "# Day\n\n## Log\n- [[Bakery]] Baked (manual)\n", "Areas/Bakery.md": "# Bakery\n\nBread.\n",
         "Templates/Daily.md": "# Day\n\n## Log\n-\n", ".trash/Old.md": "Bread of old.\n"}


def _walks_go_through_links(monkeypatch) -> None:
    walk = os.walk

    def through(top, topdown=True, onerror=None, followlinks=False):
        for count, step in enumerate(walk(top, topdown, onerror, followlinks=True)):
            assert count < 500, "the walk goes in circles"
            yield step

    def rglob(folder, pattern):
        return (Path(at) / name for at, _, names in through(folder) for name in names if fnmatch.fnmatch(name, pattern))

    monkeypatch.setattr(os, "walk", through)
    monkeypatch.setattr(Path, "rglob", rglob)
    monkeypatch.setattr(lint, "is_junction", os.path.islink)


@pytest.fixture
def vault(vault_path, monkeypatch):
    """Two links that lead back in: a walk that follows them never ends."""
    vault = vault_path
    for rel, text in {**NOTES, "System/note-interface.toml": INTERFACE, "System/machines.toml": '[notes]\ninterface = "System/note-interface.toml"\n'}.items():
        (vault / rel).parent.mkdir(parents=True, exist_ok=True)
        (vault / rel).write_text(text, encoding="utf-8")
    for name in ("back", "again"):
        ui_world.link(vault / "Areas" / name, vault)
    if sys.platform != "win32":
        _walks_go_through_links(monkeypatch)
    return vault


def test_the_log_is_read_once(vault):
    interface = Vault(vault).interface
    assert [entry.line for entry in logline.read_log_lines(vault, interface, None, None)] == ["- [[Bakery]] Baked (manual)"]


@pytest.mark.parametrize(("project", "is_there"), [("Bakery", True), ("Garden", False)])
def test_a_logged_project_is_looked_for_once(vault, project, is_there):
    said = logline.append_log_line(vault, Vault(vault).interface, project, "Baked more")
    assert said.status == "written" and ("links to no note" not in said.message) == is_there


def test_the_search_finds_a_note_once(vault):
    assert search_index.rebuild_index(vault) == len(NOTES)
    assert sorted(search_index.search(vault, "bread")[0]) == [".trash/Old.md", "Areas/Bakery.md"]


def test_a_list_names_a_note_once(vault, server):
    assert server.list_notes().split("\n") == sorted(NOTES)
