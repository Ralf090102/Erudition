"""The home screen's files (v13/06), read as text: what must hold without a
browser. scripts/ui_check.py checks the page itself."""

from __future__ import annotations

import http.client
import json
import re
from pathlib import Path

import pytest

import erudition
from erudition import ui
from test_ui_server import start, vault  # noqa: F401  (fixtures)

FOLDER = Path(ui.__file__).parent / "ui_static"
SCRIPTS = sorted(path.name for path in FOLDER.glob("*.js"))
TEXTS = sorted(path.relative_to(FOLDER).as_posix() for path in FOLDER.rglob("*") if path.suffix in {".html", ".js", ".css", ".svg"})


def test_the_server_serves_six_kinds_of_file():
    """The table the page's files are served by (v17/02): a new kind is a
    decision, not a side effect of adding a file."""
    assert ui.STATIC_TYPES == {
        "html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8",
        "svg": "image/svg+xml", "woff2": "font/woff2", "txt": "text/plain; charset=utf-8"}


def test_every_file_of_the_folder_is_served_by_its_path():
    files = {path.relative_to(FOLDER).as_posix() for path in FOLDER.rglob("*")
             if path.is_file() and not any(part.startswith(".") for part in path.relative_to(FOLDER).parts)}
    assert set(ui.static_files()) == files
    assert ui.static_files()["fonts/anton.woff2"][0] == "font/woff2"


def _link(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("this machine can't make a symbolic link")


def test_only_listed_kinds_inside_the_folder_are_read(tmp_path):
    """A file of another kind, and a link that leads out of the folder (to a
    file or to a folder), are never read, so no URL can reach them."""
    folder, outside = tmp_path / "ui_static", tmp_path / "outside"
    (folder / "fonts").mkdir(parents=True)
    outside.mkdir()
    (outside / "secret.css").write_text("body{}", encoding="utf-8")
    (folder / "index.html").write_text("<!doctype html>", encoding="utf-8")
    (folder / "fonts" / "a.woff2").write_bytes(b"wOF2")
    (folder / "fonts" / "a-OFL.txt").write_text("licence", encoding="utf-8")
    (folder / "ui.py").write_text("import os", encoding="utf-8")
    (folder / ".hidden.js").write_text("x", encoding="utf-8")
    _link(folder / "out.css", outside / "secret.css")
    _link(folder / "far", outside)
    files = ui.static_files(folder)
    assert files == {"index.html": ("text/html; charset=utf-8", b"<!doctype html>"),
                     "fonts/a.woff2": ("font/woff2", b"wOF2"),
                     "fonts/a-OFL.txt": ("text/plain; charset=utf-8", b"licence")}


@pytest.mark.parametrize("path", [
    "/../ui.py", "/fonts/../../ui.py", "/%2e%2e/ui.py", "/fonts/%2e%2e/%2e%2e/ui.py", "//etc/passwd", "/%2Fetc%2Fpasswd",
    "/C:/Windows/win.ini", "/fonts/", "/fonts", "/__init__.py", "/ui.py",
])
def test_a_path_out_of_the_folder_is_refused(start, path):  # noqa: F811
    assert start().ready().ask("GET", path)[0] == 404


def test_a_file_in_a_subfolder_is_served_with_its_type(start):  # noqa: F811
    server = start().ready()
    for path, kind in (("/fonts/anton-OFL.txt", "text/plain; charset=utf-8"), ("/fonts/montserrat.woff2", "font/woff2")):
        connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=20)
        try:
            connection.request("GET", path)
            answer = connection.getresponse()
            assert (answer.status, answer.getheader("Content-Type")) == (200, kind), path
            assert answer.read() == (FOLDER / path.removeprefix("/")).read_bytes()
        finally:
            connection.close()


@pytest.mark.parametrize("name", TEXTS)
def test_a_file_asks_no_other_host_for_anything(name):
    text = (FOLDER / name).read_text(encoding="utf-8").replace('"http://www.w3.org/2000/svg"', "")
    assert re.findall(r"(?:https?:)?//[\w.-]+\.\w+|@import", text) == []


@pytest.mark.parametrize("name", SCRIPTS)
def test_note_text_is_never_parsed_as_html(name):
    script = (FOLDER / name).read_text(encoding="utf-8")
    assert re.findall(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\b|new Function|DOMParser|srcdoc", script) == []


def test_the_page_has_nothing_inline_for_the_csp_to_block():
    page = (FOLDER / "index.html").read_text(encoding="utf-8")
    assert re.findall(r"<style|\sstyle=|\son\w+=|<script(?![^>]*\ssrc=)", page) == []


@pytest.mark.parametrize("name", SCRIPTS)
def test_a_script_sets_no_style_attribute_and_imports_only_served_files(name):
    script = (FOLDER / name).read_text(encoding="utf-8")
    assert not re.search(r"\bstyle:|setAttribute\(\"style\"", script)
    imported = re.findall(r'^import (?:.*? from )?"([^"]+)";$', script, re.MULTILINE)
    assert len(imported) == len(re.findall(r"^import\b|\bimport\(", script, re.MULTILINE))
    assert {path.removeprefix("./") for path in imported} <= set(SCRIPTS)
    assert all(path.startswith("./") for path in imported)


def test_the_page_names_the_version_that_the_server_proves_with(start, vault, monkeypatch):  # noqa: F811
    """A tab reloads itself when the two differ, so one that did at once would do so for ever."""
    server = start().login()
    _, page, _ = server.ask("GET", "/")
    _, said, _ = server.ask("POST", "/api/hello", {"id": "a" * 16, "nonce": "b" * 32})
    [version] = re.findall(r'<meta name="version" content="([^"]*)">', page)
    assert version == json.loads(said)["version"] == erudition.__version__


TEXT_OF = {
    ("index.html", "q"): "in the address",
    ("index.html", "capture-text"): "waited for until it is sent",
    ("dom.js", "`${name} ${edit.key}`"): "an open edit",
    ("compact.js", "`compact text ${thread.thread}`"): "an open edit",
    ("search.js", '"only project"'): "in the address",
    ("memories.js", '"filter"'): "waited for while it is typed, then given up with the page",
    ("settings.js", "key"): "saved when the field is left",
    ("settings.js", '"accent hex"'): "saved when the field is left, or marked as refused",
}
"""What becomes of the text of each field one can type in."""


def test_no_field_is_forgotten_when_the_page_reloads_for_a_new_version():
    """The page waits while somebody types in a field, and until no open edit
    is left. A new field fails here until it is known that its text is an
    open edit (state.js), or is kept some other way (app.js, `isTyping`)."""
    found = set()
    for name, (_, data) in ui.static_files().items():
        text = data.decode() if name.endswith((".js", ".html")) else ""
        assert "contenteditable" not in text, name
        found |= {(name, id) for id in re.findall(r'<(?:input|textarea) id="([^"]+)"', text)}
        made = re.findall(r'\bh\((?:[^()"]*"textarea" : )?"(?:input|textarea)", \{type: ([^,]+),(.*?)(?=\bh\(|$)', text, re.DOTALL)
        assert len(made) == len(re.findall(r'\bh\([^()]*?"(?:input|textarea)"|createElement\("(?:input|textarea)"|<(?:input|textarea)(?! id=)', text)), name
        for type, rest in made:
            if type not in ('"checkbox"', '"radio"'):
                key = re.search(r'"data-k": (`[^`]*`|"[^"]*"|\w+)', rest)
                found.add((name, key[1] if key else ""))
    assert found == set(TEXT_OF)


def _dead_exports(scripts: dict[str, str]) -> list[str]:
    """`<script> <name>` for each exported name that its own script never
    uses and no other script imports from it or reads off its namespace."""
    named = {(source, name.split(" as ")[0].strip()) for text in scripts.values()
             for names, source in re.findall(r'import (?:\w+, )?\{([^}]*)\} from "\./([\w.]+)"', text) for name in names.split(",")}
    return [f"{file} {name}" for file, text in scripts.items()
            for name in re.findall(r"^export (?:async )?(?:function|const|let) (\w+)", text, re.MULTILINE)
            if len(re.findall(rf"\b{name}\b", text)) == 1 and (file, name) not in named
            and not any(re.search(rf"\.{name}\b", other) for at, other in scripts.items() if at != file)]


LEFT_OVER = {"health.js healthPanel"}
"""Known and not removed yet: `health.js` is outside v21/05's files."""


def test_no_script_exports_what_nothing_uses():
    """A part of a view that moved to another script leaves nothing behind
    (`log.js` kept Home's old story for two releases)."""
    dead = _dead_exports({name: (FOLDER / name).read_text(encoding="utf-8") for name in SCRIPTS})
    assert set(dead) <= LEFT_OVER, dead
