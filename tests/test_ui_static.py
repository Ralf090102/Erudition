"""The home screen's files (v13/06), read as text: what must hold without a
browser. scripts/ui_check.py checks the page itself."""

from __future__ import annotations

import ast
import http.client
import json
import re
from pathlib import Path

import pytest

import erudition
from erudition import ui, upgrade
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
    assert "CLAUDE.md" in files and set(ui.static_files()) == files - {"CLAUDE.md"}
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
    "/C:/Windows/win.ini", "/fonts/", "/fonts", "/__init__.py", "/ui.py", "/CLAUDE.md",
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


def test_only_one_script_hears_that_the_page_goes():
    """Chromium ends the page's questions after the first listener for
    "pagehide", so that one has to be the one that sends what waits (app.js):
    a line for the inbox was lost while memories.js, which loads earlier, had
    one of its own."""
    found = re.findall(r'(\S+): addEventListener\("pagehide"', "\n".join(f"{name}: {line}" for name in SCRIPTS for line in (FOLDER / name).read_text(encoding="utf-8").splitlines()))
    assert found == ["app.js"]


def test_a_page_waits_for_an_install_as_long_as_that_may_keep_its_server_away():
    """After that it says that Erudition hasn't come back, which is wrong before."""
    said = re.search(r"const INSTALL_MS = ([\d_]+);", (FOLDER / "server.js").read_text(encoding="utf-8"))
    assert said and 0 < int(said[1]) / 1000 - (upgrade.PAGE_STOP_SECONDS + upgrade.PAGE_START_TIMEOUT) <= 30


def test_a_page_hears_that_its_change_is_still_at_work_before_it_gives_up():
    """It asks twice for a change that nobody answers, and says so within half
    a minute."""
    given = re.search(r"\bCHANGE_MS = ([\d_]+)", (FOLDER / "server.js").read_text(encoding="utf-8"))
    assert given and ui.Limits().answer_wait + 3 <= int(given[1]) / 1000 <= 13


LOOKED_AT = {
    "/api/thread", "/api/active", "/api/split", "/api/routine", "/api/unnamed", "/api/load-tree", "/api/inputs", "/api/note", "/api/project",
    "/api/decisions", "/api/roadmap", "/api/search", "/api/memories", "/api/look", "/api/count", "/api/memory-tidy", "/api/access", "/api/access/plan", "/api/machines/state", "/api/machines/open"}


def test_a_new_route_is_a_change_or_a_look():
    """What a person changes is asked with an id, by which the server does it
    once (`Answers`). A new route joins `CHANGING` of server.js, or `LOOKED_AT`
    when asking twice does no harm."""
    changing = re.search(r"const CHANGING = new Set\(\[(.+?)\]\);", (FOLDER / "server.js").read_text(encoding="utf-8"), re.DOTALL)
    assert changing
    changes = set(re.findall(r'"([^"]+)"', changing[1]))
    asked = {*ui._ROUTES, *ui._MACHINES, *ui.accesspage.ROUTES}
    assert sorted(changes ^ asked - LOOKED_AT) == [] and not changes & LOOKED_AT


def test_a_page_asks_for_all_that_a_view_follows_in_one_question():
    """What the view names beside what every view follows, and the last
    install, which one more of them may follow (v25/02)."""
    named = {path.name: set(re.findall(r"\{name: ([^,]+), held:", path.read_text(encoding="utf-8"))) for path in FOLDER.glob("*.js")}
    everywhere = named.pop("rail.js") | named.pop("settings.js") | {'"install"'}
    assert everywhere >= {'"home"', '"look"'} and named["thread.js"] and named["memories.js"] == {'"memories"', '"memory-tidy"'}
    assert {file: len(topics | everywhere) for file, topics in named.items() if len(topics | everywhere) > ui.TOPICS_A_QUESTION} == {}


def test_no_script_exports_what_nothing_uses():
    """A part of a view that moved to another script leaves nothing behind
    (`log.js` kept Home's old story for two releases)."""
    assert _dead_exports({name: (FOLDER / name).read_text(encoding="utf-8") for name in SCRIPTS}) == []


# --- v22/06: a page seen from another machine ---------------------------------

OF_A_MACHINE = re.compile(r"\bthis machine\b|\byour own terminal\b|\berudition ui\b(?! --link)", re.IGNORECASE)
NAMED = "goes through `here`, which names the host on a page seen from another machine"
OWN = "stands on a machine's own page only"
SAT_AT = "means the machine that the person sits at"
IN_SCRIPTS = {
    ("access.js", "It opens nothing on this machine that is closed now."): OWN,
    ("access.js", " in your own terminal."): OWN,
    ("access.js", "erudition ui"): OWN,
    ("access.js", " in your own terminal, and this page takes over."): OWN,
    ("access.js", " in your own terminal adds one."): OWN,
    ("dom.js", "${label} on this machine"): SAT_AT,
    ("health.js", "this machine"): OWN,
    ("health.js", "Notes haven't been checked on this machine."): NAMED,
    ("health.js", "this machine is fine"): NAMED,
    ("machines.js", "Open this machine's page from your other machines"): OWN,
    ("machines.js", "erudition ui\\"): OWN,
    ("machines.js", "Its page isn't open to other machines, or that hasn't reached this machine yet."): OWN,
    ("memories.js", "Not known to have been opened by ${T.whose} on this machine in ${ENOUGH_DAYS} days"): NAMED,
    ("memories.js", "This machine keeps sessions for ${plural(given.days, "): NAMED,
    ("project.js", "The repo isn't on this machine."): NAMED,
    ("rail.js", "erudition ui"): OWN,
    ("rail.js", "Tailscale isn't running on this machine."): OWN,
    ("rail.js", "erudition ui\\"): OWN,
    ("rail.js", "This machine isn't paired with ${machine} any more. "): OWN,
    ("server.js", "erudition ui"): OWN,
    ("settings.js", "Home lists this machine's threads only: how full another machine's threads are can't be read. The Machines tab lists every machine."): NAMED,
    ("settings.js", "This machine"): OWN,
    ("settings.js", "${LOOKS} Off for one account is off for all on this machine."): NAMED,
    ("settings.js", "erudition ui"): OWN,
    ("settings.js", "Kept for this account, on this machine."): NAMED,
}


def test_each_sentence_of_the_scripts_about_a_machine_means_the_right_one():
    """v22/06, eval 4: a new one is looked at first, and then joins the list
    with its reason."""
    found = set()
    for name in SCRIPTS:
        text = re.sub(r"/\*.*?\*/|^\s*//.*?$", "", (FOLDER / name).read_text(encoding="utf-8"), flags=re.DOTALL | re.MULTILINE)
        text = "\n".join(line for line in text.splitlines() if "export const here = " not in line)
        found |= {(name, said) for said in re.findall(r'[^"`\n]+', text) if OF_A_MACHINE.search(said)}
    assert found == set(IN_SCRIPTS)


SHOWN = "reaches the page through `here`, `reason` or `stateText` of the page, which name the host there"
NOT_THERE = "is in an answer that a page seen from another machine never gets"
TOLD = "goes to a terminal, a log or an agent, and to no page"
BY_THE_PAGE = "the page says it in its own words (`again` in `server.js`)"
IN_MODULES = {
    ("access_cli.py", "No zone claims these repos of this machine, so {} can read, change and push them, a .env file in one too: {}. A zone that claims one "
                      "(`erudition zone add … --repos <folder>`) closes it to every account without a grant on it."): NOT_THERE,
    ("access_cli.py", "The erudition.toml in this folder names another vault ({}) than this machine's ({}); say which one you mean with --vault."): TOLD,
    ("access_cli.py", "Can't tell which repos of this machine no zone claims: {}"): NOT_THERE,
    ("access_cli.py", "This machine's own vault can't be told ({}); say which one you mean with --vault."): TOLD,
    ("contextsettings.py", "this account has no config folder on this machine"): SHOWN,
    ("doctor.py", "{} lets no hook run but those of whoever manages this machine (`allowManagedHooksOnly`), {}: ask them to allow Erudition's"): SHOWN,
    ("doctor.py", "erudition doctor: couldn't publish this machine's health ({})"): TOLD,
    ("doctor.py", "{} installed; {} is held back on this machine{}"): SHOWN,
    ("door.py", "The file that holds the switch and the paired machines can't be read, so this machine's page is closed to other machines. "
                "Turn it on again and pair them anew."): NOT_THERE,
    ("door.py", "None of the ports {} to {} is free on this machine, so its page stays closed to other machines."): NOT_THERE,
    ("door.py", "This machine's page is closed to other machines. Tailscale didn't take back its entry for it ({why}): the entry is still there, "
                "leads nowhere now, and is removed at the next start."): NOT_THERE,
    ("door.py", "This machine's page is closed to other machines, but that can't be saved ({why}). It is tried again every minute."): NOT_THERE,
    ("door.py", "Tailscale's entry for this machine's page leads somewhere else, or somewhere else too, so the page is opened to no other machine. "
                "`tailscale serve status` shows it."): NOT_THERE,
    ("door.py", "This machine's page isn't open to your other machines. Turn that on first."): NOT_THERE,
    ("door.py", "Another program holds the file with the switch, so this machine's page is closed to other machines. Try again."): NOT_THERE,
    ("door.py", "The address in that machine's file isn't one of a page in this machine's tailnet."): NOT_THERE,
    ("door.py", "The pairing can't be kept on this machine ({why})."): NOT_THERE,
    ("door.py", "The file with this machine's pairings can't be read ({why}). Try again."): NOT_THERE,
    ("health.py", "The machine manifest doesn't list this machine ({}), so no other machine would learn its address."): NOT_THERE,
    ("home.py", "this machine's version"): SHOWN,
    ("home.py", "this machine"): SHOWN,
    ("home.py", "{} failed on this machine"): SHOWN,
    ("inputsread.py", "erudition ui: a session couldn't be read for a project's inputs ({}); it isn't counted."): TOLD,
    ("lint.py", "{} can lint this machine's vault only"): TOLD,
    ("lint.py", "client terms: none on this machine{}"): TOLD,
    ("memoryuse.py", "erudition ui: a session couldn't be read for the memories it opened ({}); it isn't counted."): TOLD,
    ("tailscale.py", "Tailscale isn't installed on this machine."): NOT_THERE,
    ("tailscale.py", "Tailscale isn't running on this machine. Start it and log in, then try again."): NOT_THERE,
    ("tailscale.py", "This machine belongs to no person in Tailscale (it has a tag), so nobody can be let in as its owner."): NOT_THERE,
    ("tailscale.py", "Tailscale lets only an administrator do this on this machine."): NOT_THERE,
    ("ui.py", "This tab isn't logged in. Run `erudition ui` again."): BY_THE_PAGE,
    ("ui.py", "Another machine's page isn't opened from a thread's tab. Open Erudition with `erudition ui` first."): NOT_THERE,
    ("ui.py", "erudition ui"): TOLD,
    ("ui.py", "erudition ui: port {} is taken by another program; the page is at {} from now on."): TOLD,
    ("ui.py", "erudition ui: the logins kept in {} can't be read ({}); every tab logs in again."): TOLD,
    ("ui.py", "erudition ui: the logins can't be kept ({}); a restart ends them."): TOLD,
    ("ui.py", "⚠️ erudition ui stopped. {}"): TOLD,
    ("ui.py", "erudition ui: asking what fills a thread failed ({}); asking again later."): TOLD,
    ("ui.py", "erudition ui: asking T3 Code about threads failed ({}); asking again each round."): TOLD,
    ("ui.py", "erudition ui: asking T3 Code for its lists failed ({}); asking again each round."): TOLD,
    ("updates.py", "{} is held back on this machine."): SHOWN,
    ("upgrade.py", "the page's server was stopped and stays so, since the account it ran for isn't known any more; erudition ui starts one"): TOLD,
    ("upgrade.py", "↷ upgrade: {} is held back on this machine until the vault pins a newer one, or erudition upgrade runs without --back"): TOLD,
    ("versions.py", "{} can't be read, and it names {}, which stays so; erudition ui starts one"): TOLD,
}
NO_PART_OF_THE_PAGE = re.compile(r"bootstrap|cli|gate|guard|hook_\w+|hooks")


def _sentences(tree: ast.Module) -> set[str]:
    """Every text of a module but its docstrings, with `{}` for what is put in."""
    texts, inside = [], set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr):
            inside.add(id(node.value))
        elif isinstance(node, ast.JoinedStr):
            inside |= {id(part) for part in node.values}
            texts.append((node, "".join(str(part.value) if isinstance(part, ast.Constant) else "{}" for part in node.values)))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            texts.append((node, node.value))
    return {text for node, text in texts if id(node) not in inside}


def test_each_sentence_of_the_server_about_a_machine_means_the_right_one():
    """v22/06, eval 4, for each module whose text can reach the page."""
    found = {(path.name, said) for path in Path(ui.__file__).parent.glob("*.py") if not NO_PART_OF_THE_PAGE.fullmatch(path.stem)
             for said in _sentences(ast.parse(path.read_text(encoding="utf-8"))) if OF_A_MACHINE.search(said)}
    assert found == set(IN_MODULES)


ITS_OWN = {"access.js listed", "dom.js ask", "dom.js keep", "home.js enter", "machines.js row", "objectives.js close", "objectives.js isEdited"}
"""A parameter or a local name, called as another script calls a function of its own."""


def test_a_script_imports_whatever_it_calls_of_another():
    """A name that isn't there ends the view it stands in, and only once that
    line runs: `memories.js` called `here` and never imported it. One that is
    imported from a script without it ends the whole page."""
    texts = {name: re.sub(r"/\*.*?\*/", "", (FOLDER / name).read_text(encoding="utf-8"), flags=re.DOTALL) for name in SCRIPTS}
    by_script = {name: set(re.findall(r"^export (?:async )?(?:function|const|let) ([\w$]+)", text, re.MULTILINE)) for name, text in texts.items()}
    taken = [(script, source, one.split(" as ")[0].strip()) for script, text in texts.items()
             for names, source in re.findall(r'import (?:\w+, )?\{([^}]*)\} from "\./([\w.]+)"', text) for one in names.split(",")]
    assert len(taken) > 300 and not [one for one in taken if one[2] not in by_script[one[1]]]
    missing = set()
    for script, text in texts.items():
        held = set(re.findall(r"^(?:export )?(?:async )?(?:function|const|let) ([\w$]+)", text, re.MULTILINE))
        held |= {name for names in re.findall(r"^import (.*?) from", text, re.MULTILINE | re.DOTALL) for name in re.findall(r"[\w$]+", names)}
        held |= {name for line in re.findall(r"^(?:export )?(?:const|let) .*?;$", text, re.MULTILINE | re.DOTALL) for name in re.findall(r", ([\w$]+) = ", line)}
        missing |= {f"{script} {name}" for name in set().union(*by_script.values()) - held if re.search(rf"(?<![\w.$\"'`-]){re.escape(name)}\(", text)}
    assert missing == ITS_OWN
