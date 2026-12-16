"""The home screen's files (v13/06), read as text: what must hold without a
browser. scripts/ui_check.py checks the page itself."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from erudition import ui

FOLDER = Path(ui.__file__).parent / "ui_static"


def test_the_server_serves_every_file_of_the_folder():
    assert {path.name for path in FOLDER.iterdir()} == set(ui.STATIC) == set(ui.static_files())


@pytest.mark.parametrize("name", sorted(ui.STATIC))
def test_a_file_asks_no_other_host_for_anything(name):
    text = (FOLDER / name).read_text(encoding="utf-8").replace('xmlns="http://www.w3.org/2000/svg"', "")
    assert re.findall(r"(?:https?:)?//[\w.-]+\.\w+|@import", text) == []


def test_note_text_is_never_parsed_as_html():
    script = (FOLDER / "app.js").read_text(encoding="utf-8")
    assert re.findall(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\b|new Function|DOMParser|srcdoc", script) == []


def test_the_page_has_nothing_inline_for_the_csp_to_block():
    page = (FOLDER / "index.html").read_text(encoding="utf-8")
    assert re.findall(r"<style|\sstyle=|\son\w+=|<script(?![^>]*\ssrc=)", page) == []
    assert "style:" not in (FOLDER / "app.js").read_text(encoding="utf-8")
