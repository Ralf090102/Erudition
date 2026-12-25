"""A temp vault with one of everything the home screen shows (v13/04 to 07):
a failed check here and on another machine, machines that went quiet, an
access change waiting, a blocked project, drafts, and a Log with manual,
session, git, account-tagged and odd lines. Every time in it is fixed:
`NOW` is the moment the page is opened."""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from erudition import doctor, lint, vaultscan
from erudition.access import LOCK_PATH, write_lock
from erudition.config import EruditionConfig, load_config
from erudition.manifest import DEFAULT_MANIFEST_PATH, load_manifest

NOW = dt.datetime(2026, 3, 10, 9, 0, tzinfo=dt.timezone(dt.timedelta(hours=1)))
HOST = "my-laptop"

MANIFEST = """\
erudition_version = "0.13.0"

[notes]
interface = "System/note-interface.toml"

[git_sync]
enabled = true

[hosts.my-laptop]
[hosts.desk-pc]
[hosts.old-pc]
[hosts.attic]

[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme"
grants = [{ zone = "professional/acme", allow = ["read", "write", "log"] }]

[zones."professional/acme"]
notes = ["01-Projects/Bakery"]
remotes = ["github.com/acme/shop-site"]
"""
RECIPES = '\n[zones."shared/recipes"]\nnotes = ["01-Projects/Garden"]\n'

INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}-{dd}.md"

[log]
sources = ["manual", "session", "auto:*"]
"""

LOG = {
    "2026-03-10": """\
- [[Garden]] Checked the frost dates → Last frost around 20 April (manual) ^g1
- [[Bakery]] Fixed the order form → Live, two orders resent (session, acme) ^s1
- [[Bakery]] 22 commits → latest: tidy the form (auto:git) ^git-1
- [[Bakery]] Fixed the form rejecting long names (manual)
""",
    "2026-03-08": "- [[Garden]] 1 commit → latest: add the seed list (auto:git) ^git-2\n",
    "2026-03-05": "- [[Garden]] Moved the seed list → Old list archived → kept a copy (manual) ^g2\n- a line by hand\n",
    "2026-02-20": "- [[Garden]] Too old for the page (manual) ^old\n",
}
DRAFTS = {
    "2026-03-10": "- [[Garden]] Labelled the photos → 41 photos (auto:session) ^d2\n",
    "2026-03-05": "- [[Bakery]] Planned the holiday menu (auto:session, acme) ^d1\n",
}


def write(vault: Path, rel: str, text: str) -> Path:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def daily(vault: Path, day: str, log: str, drafts: str = "") -> Path:
    waiting = f"\n## Log (pending)\n{drafts}" if drafts else ""
    return write(vault, f"Daily/{day}.md", f"---\ntype: daily\n---\n\n# {day}\n\n## Log\n{log}{waiting}")


def project(status: str, blocked: str, objectives: str) -> str:
    return f"---\ntype: project\nstatus: {status}\nblocked: {blocked}\n---\n\n## Objectives\n{objectives}\n## Links\n"


def check(id: str, status: str, detail: str, fix: str | None = None) -> dict:
    return {"id": id, "status": status, "subject": None, "detail": detail, "fix": fix}


def doctor_result(vault: Path, checks: list[dict], hours_ago: float = 2, account: str = "personal") -> None:
    """A cached doctor result of this machine, as a run leaves it."""
    stamp = (NOW - dt.timedelta(hours=hours_ago)).astimezone(dt.timezone.utc).strftime(doctor.CACHE_TIME)
    doctor.write_cache(vault, account, {
        "schema": 1, "erudition": "0.13.0", "generated_at": stamp, "host": HOST, "scope": None,
        "vault": str(vault), "checks": checks, "failed": any(c["status"] == "fail" for c in checks)})


def machine(vault: Path, host: str, checked_at: str, failed: list[str], warned: list[str], **others: list[str]) -> None:
    """`others`: another account's failed checks there, from the same moment."""
    accounts = {"personal": {"checked_at": checked_at, "failed": failed, "warned": warned}}
    accounts |= {name: {"checked_at": checked_at, "failed": found, "warned": []} for name, found in others.items()}
    write(vault, f"System/health/{host}.json", json.dumps({
        "schema": 1, "host": host, "erudition": "0.12.0", "accounts": accounts}))


def build(tmp: Path, monkeypatch) -> Path:
    """The vault, with this process on `my-laptop` as the personal account."""
    home, vault = tmp / "home", tmp / "my-vault"
    home.mkdir()
    for name in ("CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE", "ERUDITION_CONFIG", "CLAUDE_PROJECT_DIR"):
        monkeypatch.delenv(name, raising=False)
    for name, value in (("HOME", home), ("USERPROFILE", home), ("ERUDITION_VAULT_PATH", vault), ("ERUDITION_HOST", HOST)):
        monkeypatch.setenv(name, str(value))

    write(vault, "System/note-interface.toml", INTERFACE)
    manifest = write(vault, "System/machines.toml", MANIFEST)
    write_lock(vault, load_manifest(vault).access)
    grant = '{ zone = "professional/acme", allow = ["read", "write", "log"] }'
    manifest.write_text(MANIFEST.replace(grant, f'{grant}, {{ zone = "shared/recipes", allow = ["read"] }}') + RECIPES,
                        encoding="utf-8")

    write(vault, "01-Projects/Bakery/Bakery.md", project(
        "paused", "Waiting for the price list", "- [x] Order form ✅ 2026-03-10\n- [ ] Holiday menu page\n"))
    write(vault, "01-Projects/Garden/Garden.md", project(
        "building", "", "### Now\n- [ ] Check the two beds\n- [ ] Order seeds\n### Later\n- [ ] Compost\n- [ ] Fence\n"))
    for day, log in LOG.items():
        daily(vault, day, log, DRAFTS.get(day, ""))

    doctor_result(vault, [check("skills", "fail", "not linked: recipes", "erudition bootstrap"),
                          check("commands", "fail", "git not found", "install it: brew install git"),
                          check("version", "warn", "0.12.0 installed, the vault expects 0.13.0"),
                          check("host", "ok", "listed")])
    machine(vault, "desk-pc", "2026-03-09T20:00:00Z", ["settings"], ["version"])
    machine(vault, "old-pc", "2026-03-01T07:00:00Z", ["settings"], [])
    lint.write_state(vault, [], {})
    stamp = (NOW - dt.timedelta(hours=5)).timestamp()
    os.utime(vault / ".erudition" / "lint.json", (stamp, stamp))
    return vault


def with_acme(vault: Path) -> None:
    """Change the vault so the work account has results of its own."""
    doctor_result(vault, [check("settings", "fail", "~/.claude-acme/settings.json is stale", "erudition bootstrap --scope acme"),
                          check("version", "warn", "0.12.0 installed")], hours_ago=3, account="acme")
    machine(vault, "desk-pc", "2026-03-09T20:00:00Z", ["settings"], ["version"], acme=["skills"])
    lint.write_state(vault, [], {}, "lint-acme")
    stamp = (NOW - dt.timedelta(hours=1)).timestamp()
    os.utime(vault / ".erudition" / "lint-acme.json", (stamp, stamp))


def quiet(vault: Path) -> None:
    """Change the vault so nothing needs its owner and nothing happened."""
    for note in (vault / "Daily").glob("*.md"):
        note.unlink()
    write(vault, "01-Projects/Bakery/Bakery.md", project("building", "", "- [ ] Holiday menu page\n"))
    write_lock(vault, load_manifest(vault).access)
    doctor_result(vault, [check("host", "ok", "listed")])
    for host in ("desk-pc", "old-pc", "attic"):
        machine(vault, host, "2026-03-10T07:00:00Z", [], [])


def break_lock(vault: Path) -> None:
    (vault / LOCK_PATH).write_text("<<<<<<< ours\n", encoding="utf-8")


def drop_interface(vault: Path) -> None:
    manifest = vault / DEFAULT_MANIFEST_PATH
    manifest.write_text(manifest.read_text(encoding="utf-8").replace('interface = "System/note-interface.toml"\n', ""),
                        encoding="utf-8")


def shift_clock() -> None:
    """Make `datetime.now()` start at NOW and run on from there, so a child
    process that serves this vault finds its notes recent."""
    real = dt.datetime
    late = real.now(dt.timezone.utc) - NOW

    class Shifted(real):
        @classmethod
        def now(cls, tz=None):
            return real.now(tz) - late

    dt.datetime = Shifted


def config() -> EruditionConfig:
    return load_config(in_cwd=False)


def let_the_clock_tick() -> None:
    """Until the stamp of all that is written by now tells it from what is
    written later. A document that is built on a younger one is built again
    at the next look, so a test that expects a kept one waits here first."""
    written = time.time_ns()
    while time.time_ns() < written + 2 * vaultscan._FINE_TICK:
        time.sleep(0.01)


def link(path: Path, target: Path) -> None:
    """`path` leads to `target`: a junction for a folder on Windows, where
    only some accounts may make a link."""
    if sys.platform != "win32":
        path.symlink_to(target, target_is_directory=target.is_dir())
    elif target.is_dir():
        import _winapi

        _winapi.CreateJunction(str(target), str(path))  # type: ignore[attr-defined]
    else:
        pytest.skip("a link to a file needs a right the CI account hasn't got")


def link_in_a_circle(one: Path, two: Path) -> None:
    """Each leads to the other, and so nowhere."""
    if sys.platform != "win32":
        one.symlink_to(two)
        two.symlink_to(one)
        return
    import _winapi

    two.mkdir()
    link(one, two)
    two.rmdir()
    _winapi.CreateJunction(str(one), str(two))  # type: ignore[attr-defined]


def is_link(path: Path) -> bool:
    """Whether something like what `link` makes lies there, wherever it leads."""
    return path.is_symlink() or (sys.platform == "win32" and bool(os.lstat(path).st_reparse_tag))


# --- two machines of one tailnet (v22/01) ------------------------------------------------

TAILNET = "tail0000.ts.net"
OWNER = "someone@example.com"
STAND_IN = '''\
"""Stands in for `tailscale`: this machine's part of a made-up tailnet is the
JSON file it is given, which each change of an entry writes. It answers as
1.106 does, writes down what it was asked, and plays the states its file names
in `plays`: `silent` and `denied` for a change, `mute` for any question."""
import json, os, sys, time

path, asked = sys.argv[1], sys.argv[2:]
with open(path + ".calls", "a", encoding="utf-8") as log:
    log.write(json.dumps(asked) + "\\n")
with open(path, encoding="utf-8") as file:
    me = json.load(file)
plays, name = me["plays"], me["name"]


def ends(code, said):
    print(said, file=sys.stderr)
    sys.exit(code)


def answers(document):
    print(json.dumps(document))
    sys.exit(0)


if "mute" in plays:
    time.sleep(60)
if "no daemon" in plays:
    ends(1, "failed to connect to local Tailscale service; is Tailscale running?")
if asked == ["status", "--json"]:
    folder, others = os.path.dirname(path), {}
    for other in sorted(os.listdir(folder)):
        if other.endswith(".json") and os.path.join(folder, other) != path:
            with open(os.path.join(folder, other), encoding="utf-8") as file:
                peer = json.load(file)
            others[f"nodekey:{peer['name']}"] = {"HostName": peer["name"], "DNSName": peer["name"] + ".", "UserID": 7, "Online": peer["online"]}
    answers({"Version": "1.106.4", "BackendState": me["backend"], "MagicDNSSuffix": name.partition(".")[2],
             "Self": {"HostName": name, "DNSName": name + ".", "UserID": 7, "Online": True, **({"Tags": ["tag:x"]} if "tagged" in plays else {})},
             "CertDomains": me["certs"], "Peer": others, "User": {"7": {"ID": 7, "LoginName": me["login"]}}})
if me["backend"] != "Running":
    ends(1, "Tailscale is stopped.")
if asked == ["serve", "status", "--json"]:
    answers(me["serve"])
if asked[0] != "serve" or not any(word.startswith("--https=") for word in asked):
    ends(2, "the stand-in knows no such command")
if "silent" in plays:
    time.sleep(60)
if "denied" in plays:
    ends(1, "sending serve config: Access denied: serve config denied\\n\\nUse 'sudo tailscale serve' to not require root.")
port = next(word for word in asked if word.startswith("--https=")).partition("=")[2]
serve, at = me["serve"], f"{name}:{port}"
if asked[-1] == "off":
    if at not in serve.get("Web", {}):
        ends(1, "error: failed to remove web serve: handler does not exist")
    del serve["Web"][at], serve["TCP"][port]
else:
    serve.setdefault("TCP", {})[port] = {"HTTPS": True}
    serve.setdefault("Web", {}).setdefault(at, {"Handlers": {}})["Handlers"]["/"] = {"Proxy": asked[-1]}
me["serve"] = {part: held for part, held in serve.items() if held}
with open(f"{path}.{os.getpid()}", "w", encoding="utf-8") as file:
    json.dump(me, file)
os.replace(f"{path}.{os.getpid()}", path)
if "after" in plays:
    time.sleep(60)
print("Available within your tailnet:")
'''


class Tailscale:
    """One machine's stand-in for `tailscale`, in `folder` with those of its
    tailnet: what it was asked, and what the machine is and does."""

    def __init__(self, folder: Path, machine: str, login: str = OWNER):
        folder.mkdir(parents=True, exist_ok=True)
        self.machine, self.path, self.script = machine, folder / f"{machine}.json", folder / "tailscale.py"
        self.script.write_text(STAND_IN, encoding="utf-8")
        name = f"{machine}.{TAILNET}"
        self._write({"name": name, "login": login, "backend": "Running", "certs": [name], "online": True, "serve": {}, "plays": []})

    @property
    def command(self) -> tuple[str, ...]:
        return sys.executable, "-I", str(self.script), str(self.path)

    @property
    def is_now(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, me: dict) -> None:
        temp = self.path.with_suffix(".new")
        temp.write_text(json.dumps(me), encoding="utf-8")
        os.replace(temp, self.path)

    def becomes(self, **changed: object) -> None:
        self._write({**self.is_now, **changed})

    def plays(self, *parts: str) -> None:
        self.becomes(plays=list(parts))

    def entry(self, port: int, to: str, host: str = "", **more: object) -> None:
        """An entry that somebody made in `tailscale serve`, beside those there."""
        serve = self.is_now["serve"]
        serve.setdefault("TCP", {})[str(port)] = {"HTTPS": True}
        serve.setdefault("Web", {})[f"{host or self.is_now['name']}:{port}"] = {"Handlers": {"/": {"Proxy": to}, **more}}
        self.becomes(serve=serve)

    @property
    def entries(self) -> dict[str, dict]:
        """Where each entry leads, by its machine's name and port."""
        return {at: {path: to.get("Proxy") for path, to in web["Handlers"].items()} for at, web in self.is_now["serve"].get("Web", {}).items()}

    @property
    def asked(self) -> list[list[str]]:
        calls = Path(f"{self.path}.calls")
        return [json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()] if calls.exists() else []

    @property
    def changes(self) -> list[list[str]]:
        return [words for words in self.asked if words[0] == "serve" and words[1] != "status"]


def until(fact: Callable[[], object], within: float = 20) -> None:
    """Wait for what another thread or process does."""
    last = time.monotonic() + within
    while not fact():
        assert time.monotonic() < last, "it didn't happen"
        time.sleep(0.02)
