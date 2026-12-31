#!/usr/bin/env python3
"""A real install, watched from outside (v25/05). Run by hand:

  uv run --with trustme --with playwright python scripts/install_proof.py press|back|breaks|times|released [--rounds N] [--shots <folder>]

This checkout is built as two releases, which lie on a stand-in for PyPI that
only this run's programs see: they reach the network through a proxy of this
run, which answers for `erudition-mcp` and hands on all else. Home, vault,
version folders and uv's cache are the run's own, and no line of the installed
code is changed or replaced. `erudition ui` serves the page to a real browser,
the button is pressed there, and the real `erudition upgrade` runs.

Three clocks look at it, and none knows of the others: a process of its own
that knows no line of Erudition's (`MARKS`), the record beside the versions as
that same process finds it, and the page, which says what its window shows
whenever that changes. What they say is held to the ticket: record and marks
agree within a second, and the window is 2.5 s behind the record at most while
a server answers. Beside other work both can fail for the machine's sake.

  press     an install by the button, `--rounds` times, each in a fresh home;
            then doctor and `upgrade --check` with the record and without it
  back      the same, and then "Go back"
  breaks    a version whose MCP server doesn't start
  times     how long `erudition upgrade` takes: by this checkout and by the
            newest release on PyPI, in turns
  released  the newest release on PyPI installs this checkout and goes back"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import http.server
import json
import os
import re
import select
import shutil
import signal
import socket
import ssl
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]

import trustme  # noqa: E402
import ui_world  # noqa: E402
from playwright.sync_api import Browser, Page, sync_playwright  # noqa: E402
from test_bootstrap_scope import MANIFEST  # noqa: E402
from test_doctor_json import a_claude, what_bootstrap_takes  # noqa: E402
from test_pins import PROVENANCE_ANSWER, RELEASE_ANSWER  # noqa: E402

BEFORE, AFTER, BROKEN = "0.90.1", "0.90.2", "0.90.3"
STEPS = {"published": "Publisher checked", "fetched": "Downloaded", "installed": "Installed", "checked": "Checked that it works",
         "in use": "In use", "page": "Page restarted", "tidied": "Tidied up"}
AT_WORK = {"published": "Checking who published it", "fetched": "Downloading", "installed": "Installing", "checked": "Checking that it works",
           "in use": "Putting it in use", "page": "Restarting this page", "tidied": "Tidying up"}
LATE_AT_MOST, MARKS_AGREE = 2.5, 1.0

MARKS = r"""
import glob, json, os, subprocess, sys, time, urllib.request, threading
home, version, size, port, vault, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5], sys.argv[6]
goes_back = os.path.isdir(f"{home}/versions/{version}")
said, writes = {}, threading.Lock()
def tell(who, what):
    with writes:
        if (who, what) not in said:
            said[who, what] = time.time()
            with open(out, "a") as file:
                file.write(json.dumps([who, what, said[who, what]]) + "\n")
def whole():
    return any(os.path.getsize(one) == size for one in glob.glob(f"{home}/versions/.new-{version}-*.wheel/*.whl"))
def listed():
    return glob.glob(f"{home}/versions/.new-{version}-*/lib/python*/site-packages/erudition_mcp-{version}.dist-info/RECORD")
def last_file():
    # uv has written its list before it compiles.
    return max(os.lstat(os.path.join(folder, name)).st_ctime for folder, _, names in os.walk(f"{home}/versions/{version}/lib") for name in names)
def in_use():
    with open(f"{home}/current") as file:
        return file.read().strip() == version
def page():
    # When the server that was there answers no more, and when the version's does.
    ask = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while True:
        try:
            request = urllib.request.Request(f"http://127.0.0.1:{port}/api/hello", json.dumps({"id": "a" * 16, "nonce": "a" * 32}).encode(),
                                             {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"})
            with ask.open(request, timeout=2) as answer:
                if json.loads(answer.read())["version"] == version:
                    return tell("mark", "page")
        except (OSError, ValueError, KeyError):
            tell("mark", "away")
        time.sleep(0.03)
def ended():
    number = None
    while number is None:
        for line in subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout.splitlines():
            if " upgrade --vault " + vault in line and "ps -axo" not in line:
                number = int(line.split()[0])
        time.sleep(0.05)
    tell("mark", "began")
    while True:
        try:
            os.kill(number, 0)
        except ProcessLookupError:
            tell("mark", "tidied")
            if not goes_back and os.path.isdir(f"{home}/versions/{version}"):
                with writes, open(out, "a") as file:
                    file.write(json.dumps(["mark", "installed", last_file()]) + "\n")
            return tell("mark", "over")
        time.sleep(0.01)
for one in (page, ended):
    threading.Thread(target=one, daemon=True).start()
looks = {"in use": in_use} if goes_back else {
    "fetched": whole, "listed": listed, "checked": lambda: os.path.isdir(f"{home}/versions/{version}"), "in use": in_use}
print("looking", flush=True)
while True:
    for what, look in looks.items():
        try:
            if ("mark", what) not in said and look():
                tell("mark", what)
        except OSError:
            pass
    try:
        with open(f"{home}/steps.json") as file:
            record = json.load(file)
        if record["to"] == version:
            done = [one["key"] for one in record["done"]]
            for who, what in list(said):
                # A version whose check fails is installed once more, and the step stands undone again.
                if who == "record" and what not in done:
                    del said[who, what]
                    with writes, open(out, "a") as file:
                        file.write(json.dumps([who, what, None]) + "\n")
            for what in done:
                tell("record", what)
    except (OSError, ValueError, KeyError):
        pass
    time.sleep(0.004)
"""

FIRST_INSTALL = """
import sys
from pathlib import Path
repo, version, uv, program, vault = sys.argv[1:]
sys.path.insert(0, repo)
from erudition import access, pins, versions
from erudition.manifest import load_manifest
versions.check = lambda *args: []
there = versions.Versions(versions.home_folder())
there.folders.mkdir(parents=True, exist_ok=True)
there.take(pins.judged(version), uv, [], None, ())
there.switch(version)
there.put_launcher(Path(program))
access.write_lock(Path(vault), load_manifest(Path(vault)).access)
"""

WATCHES_THE_PAGE = """
(() => {
  let last = null;
  const look = () => {
    const el = document.querySelector("#steps"), isOpen = !!el && !el.hidden;
    const said = JSON.stringify({title: isOpen ? el.querySelector("h2").textContent : null, message: document.querySelector("#toasts")?.innerText.trim() || null,
      steps: isOpen ? [...el.querySelectorAll("li")].map(one => [one.children[1].firstChild.textContent, one.className]) : []});
    if (said !== last) { last = said; window.pageSays(Date.now() / 1000, said); }
  };
  addEventListener("DOMContentLoaded", () => {
    new MutationObserver(look).observe(document.documentElement, {childList: true, subtree: true, characterData: true, attributes: true});
    look();
  });
})();
"""


def built(version: str, into: Path, breaks: bool = False) -> bytes:
    """This checkout as the release `version`."""
    tree = into / f"release-{version}"
    tree.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy(REPO / name, tree / name)
    shutil.copytree(REPO / "erudition", tree / "erudition", ignore=shutil.ignore_patterns("__pycache__"))
    init = tree / "erudition" / "__init__.py"
    text, changed = re.subn(r'^__version__ = ".*"$', f'__version__ = "{version}"', init.read_text(encoding="utf-8"), flags=re.MULTILINE)
    assert changed == 1
    init.write_text(text, encoding="utf-8")
    if breaks:
        server = tree / "erudition" / "server.py"
        server.write_text(server.read_text(encoding="utf-8") + '\nraise RuntimeError("broken on purpose")\n', encoding="utf-8")
    subprocess.run(["uv", "build", "--quiet", "--wheel", "--no-config", "-o", str(tree / "dist"), str(tree)], check=True, timeout=300)
    [wheel] = (tree / "dist").glob("*.whl")
    return wheel.read_bytes()


class Network:
    """The proxy that the run's programs are given, with the releases that
    PyPI would have. What it handed on from PyPI once it has for the next."""

    def __init__(self, folder: Path, releases: dict[str, bytes]) -> None:
        authority = trustme.CA()
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        authority.issue_cert("pypi.org").configure_cert(self.tls)
        self.trusted = folder / "certificates.pem"
        everybody = Path(ssl.get_default_verify_paths().cafile or "/etc/ssl/cert.pem")
        self.trusted.write_bytes(everybody.read_bytes() + b"\n" + authority.cert_pem.bytes())
        self.releases, self.kept = releases, dict[tuple[str, str], tuple[int, str, bytes]]()
        network = self

        class Index(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self) -> None:
                status, kind, body = network.answer(self.path, self.headers.get("Accept") or "*/*")
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if self.command == "GET":
                    self.wfile.write(body)

            do_HEAD = do_GET

            def log_message(self, *args: object) -> None:
                pass

        class Proxy(http.server.BaseHTTPRequestHandler):
            def do_CONNECT(self) -> None:
                host, _, port = self.path.rpartition(":")
                self.send_response(200)
                self.end_headers()
                with contextlib.suppress(OSError):
                    if host == "pypi.org":
                        with network.tls.wrap_socket(self.connection, server_side=True) as inside:
                            Index(inside, self.client_address, self.server)
                    else:
                        network.hands_on(self.connection, host, int(port))
                self.close_connection = True

            def log_message(self, *args: object) -> None:
                pass

        self.server = ui_world.LocalServer(("127.0.0.1", 0), Proxy)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.address = f"http://127.0.0.1:{self.server.server_port}"

    def hands_on(self, near: socket.socket, host: str, port: int) -> None:
        with socket.create_connection((host, port), 30) as far:
            ends = {near: far, far: near}
            while True:
                for one in select.select(list(ends), [], [], 120)[0]:
                    data = one.recv(65536)
                    if not data:
                        return
                    ends[one].sendall(data)

    def answer(self, path: str, accept: str) -> tuple[int, str, bytes]:
        if (ours := self._ours(path)) is not None:
            return ours
        if (path, accept) not in self.kept:
            request = urllib.request.Request(f"https://pypi.org{path}", headers={"Accept": accept, "User-Agent": "erudition-mcp"})
            try:
                with urllib.request.urlopen(request, timeout=60) as said:
                    self.kept[path, accept] = said.status, said.headers.get("Content-Type", ""), said.read()
            except urllib.error.HTTPError as exc:
                self.kept[path, accept] = exc.code, exc.headers.get("Content-Type", ""), exc.read()
        return self.kept[path, accept]

    def _ours(self, path: str) -> tuple[int, str, bytes] | None:
        def is_said(said: object) -> tuple[int, str, bytes]:
            return 200, "application/json", json.dumps(said).encode()

        if path == "/pypi/erudition-mcp/json":
            return is_said(self._release(max(self.releases)))
        for version, wheel in self.releases.items():
            if path == f"/pypi/erudition-mcp/{version}/json":
                return is_said(self._release(version))
            if path.startswith(f"/integrity/erudition-mcp/{version}/"):
                return is_said(PROVENANCE_ANSWER)
            if path == f"/packages/erudition_mcp-{version}-py3-none-any.whl":
                return 200, "application/octet-stream", wheel
        return None

    def _release(self, version: str) -> dict[str, Any]:
        said = json.loads(json.dumps(RELEASE_ANSWER).replace("0.20.0", version))
        wheel, name = self.releases[version], said["urls"][0]["filename"]
        said["urls"][0] |= {"digests": {"sha256": hashlib.sha256(wheel).hexdigest()}, "size": len(wheel), "url": f"https://pypi.org/packages/{name}"}
        return said


def names_its_server(claude: Path) -> None:
    """The tests' stand-in for `claude`, which keeps what `bootstrap` adds,
    also says it to the doctor that asks, so that nothing is left to do."""
    kept = claude.rename(claude.with_name("claude-that-keeps"))
    claude.write_text(f"""#!/bin/sh
[ "$1 $2" = "mcp get" ] || exec "{kept}" "$@"
exec "{sys.executable}" -c 'import json, os, sys
with open(os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.environ["HOME"], ".claude.json")) as file:
    server = json.load(file)["mcpServers"][sys.argv[1]]
print("%s:\\n  Scope: User config\\n  Type: stdio\\n  Command: %s\\n  Args: %s" % (sys.argv[1], server["command"], " ".join(server["args"])))' "$3"
""", encoding="utf-8")
    claude.chmod(0o755)


class Machine:
    """A home with a vault, one version in use and a page."""

    def __init__(self, folder: Path, network: Network, uv_cache: Path, version: str, pin: str, port: int) -> None:
        self.folder, self.network, self.port = folder.resolve(), network, port
        self.vault, home, self.programs = (self.folder / name for name in ("vault", "home", "programs"))
        self.versions = self.folder / "share" / "erudition"
        for one in (self.vault / "System", home / ".claude-work" / ".claude", home / "Code", self.programs, self.versions):
            one.mkdir(parents=True)
        for name in ("git", "uv"):
            (self.programs / name).symlink_to(shutil.which(name) or "")
        a_claude(self.programs)
        names_its_server(self.programs / "claude")
        what_bootstrap_takes(self.vault)
        text = MANIFEST.replace("tundra", "acme").replace("Tundra", "Acme").format(root=home / "Code", version=version)
        ui_world.write(self.vault, "System/machines.toml", text)
        ui_world.write(self.vault, ".erudition/ui-address.json", json.dumps({"port": port}))
        self.pins(pin)
        self.program = self.programs / "erudition"
        self.env = {
            "HOME": str(home), "PATH": f"{self.programs}:/usr/bin:/bin", "LANG": "en_US.UTF-8", "TMPDIR": tempfile.gettempdir(), "USER": os.environ["USER"],
            "XDG_CONFIG_HOME": str(home / ".config"), "XDG_DATA_HOME": str(home / "data"), "XDG_CACHE_HOME": str(home / "cache"),
            "ERUDITION_HOME": str(self.versions), "ERUDITION_HOST": "thisbox", "ERUDITION_VAULT_PATH": str(self.vault),
            "UV_CACHE_DIR": str(uv_cache), "UV_TOOL_DIR": str(home / "uv" / "tools"), "UV_TOOL_BIN_DIR": str(home / "uv" / "bin"),
            "UV_PYTHON": os.path.realpath(sys.executable), "UV_PYTHON_DOWNLOADS": "never",
            "HTTPS_PROXY": network.address, "https_proxy": network.address, "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost",
            "SSL_CERT_FILE": str(network.trusted), "FAKE_CLAUDE_LOG": str(self.folder / "claude.jsonl"), "T3CODE_CLI_PATH": str(self.folder / "no-t3"),
            "PYTHONIOENCODING": "utf-8"}
        self._run([sys.executable, "-P", "-c", FIRST_INSTALL, str(REPO), version, str(self.programs / "uv"), str(self.program), str(self.vault)])
        for account in ([], ["--scope", "acme"]):
            self.erudition("bootstrap", "--yes", *account)

    def pins(self, version: str) -> None:
        ui_world.write(self.vault, "System/pins.toml", f'[erudition]\nversion = "{version}"\n')

    def _run(self, argv: list[str], ends_with: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess[str]:
        done = subprocess.run(argv, env=self.env, cwd=self.folder, capture_output=True, text=True, encoding="utf-8", timeout=600, stdin=subprocess.DEVNULL)
        assert done.returncode in ends_with, (argv[-3:], done.returncode, done.stdout, done.stderr)
        return done

    def erudition(self, *args: str, ends_with: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess[str]:
        return self._run([str(self.program), *args, "--vault", str(self.vault)], ends_with)

    def link(self) -> str:
        """To the page, which has the asked port only when that is one of Erudition's and free."""
        said = self._run([str(self.program), "ui", "--link"]).stdout
        [(link, port)] = re.findall(r"(http://127\.0\.0\.1:(\d+)/\S*)", said)
        self.port = int(port)
        return link

    def in_use(self) -> str:
        return (self.versions / "current").read_text(encoding="utf-8").strip()

    def runs(self) -> str:
        return self._run([str(self.program), "--version"]).stdout.strip().removeprefix("erudition ")

    @contextlib.contextmanager
    def watched(self, version: str) -> Iterator[Path]:
        """The file in which the marks of this version's install are written."""
        out = self.folder / f"marks-{version}-{time.time_ns()}.jsonl"
        out.touch()
        size = len(self.network.releases.get(version, b""))
        argv = [sys.executable, "-I", "-c", MARKS, str(self.versions), version, str(size), str(self.port), str(self.vault), str(out)]
        with subprocess.Popen(argv, stdout=subprocess.PIPE, text=True, cwd=self.folder) as looks:
            assert looks.stdout and looks.stdout.readline() == "looking\n"
            try:
                yield out
            finally:
                looks.kill()

    def close(self) -> None:
        with contextlib.suppress(OSError, ValueError, KeyError):
            server = json.loads((self.vault / ".erudition" / "ui.json").read_text(encoding="utf-8"))
            os.kill(server["pid"], signal.SIGTERM)


def marks_of(path: Path, who: str) -> dict[str, float]:
    last = {what: at for one, what, at in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if one == who}
    return {what: at for what, at in last.items() if at is not None}


def until(holds: Callable[[], object], within: float, page: Page | None = None) -> None:
    end = time.monotonic() + within
    while not holds():
        assert time.monotonic() < end, "it didn't come"
        page.wait_for_timeout(50) if page else time.sleep(0.05)


Told = list[tuple[float, dict[str, Any]]]


def opened(browser: Browser, machine: Machine) -> tuple[Page, Told]:
    """The page, and what its window and its messages say from now on, each
    with its time."""
    page, told = browser.new_page(viewport={"width": 1280, "height": 900}), list[tuple[float, dict[str, Any]]]()
    page.set_default_timeout(8000)
    page.expose_function("pageSays", lambda at, said: told.append((at, json.loads(said))))
    page.add_init_script(WATCHES_THE_PAGE)
    page.goto(machine.link())
    page.locator('[data-k^="install "]').first.wait_for()
    return page, told


def pressed(page: Page, version: str) -> float:
    page.locator(f'[data-k^="install {version} "]').first.click()
    yes = page.locator('[data-k^="install yes "]')
    yes.first.wait_for()
    at = time.time()
    yes.first.click()
    return at


def ticked(told: Told, begun: float) -> dict[str, float]:
    """Since when the window shows each step as done."""
    since: dict[str, float] = {}
    for at, said in told:
        steps = said["steps"] if at >= begun else []
        done = [next(key for key, words in STEPS.items() if name.startswith(words)) for name, state in steps if state == "done"]
        since = {key: since.get(key, at) for key in done} if steps else since
    return since


def last_steps(told: Told, begun: float) -> dict[str, str]:
    """Each step with the state in which the window left it."""
    lines = next((said["steps"] for at, said in reversed(told) if at >= begun and said["steps"]), [])
    return {next(key for key, words in STEPS.items() if name.startswith((words, AT_WORK[key]))): state for name, state in lines}


def late(marks: dict[str, float], record: dict[str, float], window: dict[str, float]) -> dict[str, float]:
    """How long after the record the window ticked a step. The time in which
    no server answered doesn't count: nobody could tell the page then."""
    def unanswered(since: float, until: float) -> float:
        return max(0.0, min(until, marks["page"]) - max(since, marks["away"])) if marks.keys() >= {"page", "away"} else 0.0

    return {key: at - record[key] - unanswered(record[key], at) for key, at in window.items() if key in record}


def table(begun: float, columns: dict[str, dict[str, float]], keys: list[str]) -> str:
    rows = [["Step", *columns], ["---"] * (len(columns) + 1)]
    rows += [[key, *(f"{column[key] - begun:.2f}" if key in column else "none" for column in columns.values())] for key in keys]
    return "\n".join(f"| {' | '.join(row)} |" for row in rows)


def times(network: Network, folder: Path, cache: Path, port: int, rounds: int, released: str) -> None:
    """Each from a home of its own, in which only the version that does it differs."""
    took: dict[str, list[float]] = {released: [], BEFORE: []}
    for number in range(rounds):
        for version in took if number % 2 else reversed(took):
            machine = Machine(folder / f"times-{version}-{number}", network, cache, version, AFTER, port)
            try:
                began = time.monotonic()
                machine.erudition("upgrade", "--to", AFTER)
                took[version].append(time.monotonic() - began)
                assert machine.runs() == AFTER
            finally:
                machine.close()
            print(f"{version} -> {AFTER}: {took[version][-1]:.2f} s", flush=True)
    for version, those in took.items():
        print(f"{version}: middle {statistics.median(those):.2f} s, from {min(those):.2f} to {max(those):.2f}")


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("what", choices=["press", "back", "breaks", "times", "released"])
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--cache", type=Path, help="uv's cache, kept for the next run")
    parser.add_argument("--port", type=int, default=21690)
    asked = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="install-proof-") as made:
        folder = Path(made)
        cache = (asked.cache or folder / "uv-cache").resolve()
        needed = {"breaks": (BEFORE, BROKEN), "released": (AFTER,)}.get(asked.what, (BEFORE, AFTER))
        with ThreadPoolExecutor() as side_by_side:
            made_now = side_by_side.map(lambda version: built(version, folder, breaks=version == BROKEN), needed)
            network = Network(folder, dict(zip(needed, made_now, strict=True)))
        with urllib.request.urlopen("https://pypi.org/pypi/erudition-mcp/json", timeout=60) as answer:
            released = json.load(answer)["info"]["version"]
        if asked.what == "times":
            times(network, folder, cache, asked.port, asked.rounds, released)
            return 0
        with sync_playwright() as playwright, contextlib.closing(playwright.chromium.launch()) as browser:
            for number in range(asked.rounds):
                machine = Machine(folder / f"{asked.what}-{number}", network, cache, released if asked.what == "released" else BEFORE,
                                  BROKEN if asked.what == "breaks" else AFTER, asked.port)
                try:
                    one_round(asked.what, machine, browser, asked.shots, number)
                finally:
                    machine.close()
    return 0


def one_round(what: str, machine: Machine, browser: Browser, shots: Path | None, number: int) -> None:
    to = BROKEN if what == "breaks" else AFTER
    before = machine.in_use()
    page, told = opened(browser, machine)
    installs(what, machine, page, told, to, shots, number)
    if what in ("back", "released"):
        installs(f"{what}, going back", machine, page, told, before, shots, number)
    page.close()
    if what == "press":
        says_the_same_without_the_record(machine)
    if what == "breaks":
        said = machine.erudition("upgrade", "--to", to, ends_with=(1,)).stdout
        assert f"{to} wasn't installed" in said and machine.in_use() == before, said
        print("from a terminal: exit 1")
    if what == "back":
        machine.erudition("upgrade", "--to", to)
        assert machine.in_use() == to
        machine.erudition("upgrade", "--back")
        assert machine.in_use() == before
        print("from a terminal, there and back: exit 0 and exit 0")


def says_the_same_without_the_record(machine: Machine) -> None:
    def said() -> list[tuple[int, str]]:
        ran = [machine.erudition(*args, ends_with=(0, 1)) for args in (("doctor",), ("upgrade", "--check"))]
        return [(one.returncode, one.stdout) for one in ran]

    record = machine.versions / "steps.json"
    beside_it, kept = said(), record.rename(record.with_name("kept-aside"))
    without = said()
    kept.rename(record)
    assert beside_it == without, (beside_it, without)
    print("doctor and upgrade --check say the same without steps.json:", *(f"exit {code}, {len(text.splitlines())} lines" for code, text in without))


def installs(what: str, machine: Machine, page: Page, told: Told, to: str, shots: Path | None, number: int) -> None:
    """The button for `to` is pressed, on Home or else in Health, and what
    came of it is said and held to the ticket."""
    if page.locator(f'[data-k^="install {to} "]').count() == 0:
        page.locator("nav").get_by_text("Health", exact=True).first.click()
    has_window, fails, goes_back = page.locator("#steps").count() == 1, what == "breaks", what.endswith("going back")
    with machine.watched(to) as out:
        begun = pressed(page, to)
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
            page.wait_for_timeout(1200)
            page.screenshot(path=shots / f"{what}-{number}-during.png")
        until(lambda: "over" in marks_of(out, "mark"), 60, page)
        over = time.time()
        page.wait_for_timeout(3000)
        if shots:
            page.screenshot(path=shots / f"{what}-{number}-after.png")
        if has_window and not fails:
            until(lambda: told[-1][1]["title"] is None, 15, page)
        marks, record = marks_of(out, "mark"), marks_of(out, "record")
    window, left_at = ticked(told, begun), last_steps(told, begun)
    titles = [title for title in dict.fromkeys(said["title"] for at, said in told if at >= begun) if title]
    stood = next((said["message"] for at, said in reversed(told) if at < begun), None)
    messages = [said for said in dict.fromkeys(said["message"] for at, said in told if at >= begun) if said and said != stood]
    state = json.loads((machine.versions / "state.json").read_text(encoding="utf-8"))
    behind = late(marks, record, window)
    print(f"\n{what}, {number + 1}: {machine.in_use()} in use, the launcher runs {machine.runs()}, the run ended as {state['result']!r}")
    print(table(begun, {"mark": marks, "record": record, "window": window}, ["listed", *STEPS, "away"]))
    print(f"window's titles: {titles}; messages: {messages}; its last state: {left_at}")
    if window:
        closed = "" if fails else f"; the window closed {told[-1][0] - over:.1f} s after the run's end"
        print(f"behind the record by {', '.join(f'{key} {seconds:.2f}' for key, seconds in behind.items())}{closed}", flush=True)
    assert machine.runs() == machine.in_use() == (BEFORE if fails else to) and state["result"] == ("failed" if fails else "back" if goes_back else "installed"), state
    # Outside nothing tells who published it, nor that a folder which was there was checked again.
    # One that never gets its name has only the list of what was installed.
    awaited = {"listed" if fails and key == "installed" else key for key in record} - {"published", *(["checked"] if goes_back else [])}
    assert marks.keys() >= {*awaited, "over"} and (record or not has_window), ("a mark never came", marks, record)
    for key in STEPS.keys() & marks.keys() & record.keys():
        assert abs(marks[key] - record[key]) <= MARKS_AGREE, (key, marks[key] - record[key])
    assert all(-0.05 <= seconds <= LATE_AT_MOST for seconds in behind.values()), behind
    if not has_window or page.locator("#steps").count() == 0:
        # One of the two versions has no window, and its page tells the end by a message.
        assert messages[-1] == f"Erudition {to} is in use now." and len(messages) == (1 if has_window else 2), messages
        assert bool(titles) == has_window, titles
    else:
        assert messages == [], messages
        assert titles[-1] == (f"{to} wasn't installed" if fails else f"{to} is in use"), titles
        assert set(window) == set(record), (window, record)
        failed_at = next(key for key in left_at if key not in record) if fails else None
        assert left_at == {key: "done" if key in record else "failed" if key == failed_at else "to-come" for key in left_at}, (left_at, record)
        assert set(left_at) == (set(STEPS) if to == AFTER or fails else set(record)), left_at


if __name__ == "__main__":
    sys.exit(main())
