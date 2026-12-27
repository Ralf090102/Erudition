"""`access approve`, `zone grant` and `zone revoke`, run over built vaults and
compared with what the code before v21/19 said and did: the output, the exit
code, the order of the writes and every written byte. The recordings are in
`fixtures/access_runs/`, one file a run, with the clock passed in.

A run goes through the commands' own entry points, in this process. Its
terminal is a stand-in that writes each answer into the output, so a recording
also holds the questions and their order. A path in the temp folder reads
`<vault>` or `<home>`, and what `tomllib` says of broken text, which differs
between Pythons, `<tomllib>`.

Four of them were recorded again for one thing, the record of an account's deny
rules, which is now also written before the settings that gain a rule:
`approve-first-yes`, `approve-first-answered-yes`, `approve-first-offers-taken`
and `approve-no-change-a-deny-rule-gone`.

Two more, `approve-settings-not-json` and `approve-template-gone`, ended with 0
though an account's deny rules or CLAUDE.md weren't written. That was decided
otherwise on 2026-12-24: the command says that the approval stands and what is
missing, and ends with 1. No written byte differs.

The three first approvals were recorded a third time for the order of their
writes alone: what an approval denies anew is written before the lock (v21/19,
fifth round), and the record of the rules once more after it.
`approve-settings-not-json` has a line on stderr since: the account whose rules
can't be written is named before the lock is.

Eight were recorded for what they show (v21/19, the security review): the six
`approve-first-…`, `approve-lock-in-conflict` and `approve-lock-edited-by-hand`
list all that the table opens below the line that says there is no approved one
to compare it with. Nothing else in them differs.
And the seventeen that write a record of deny rules have in it the other
accounts' config folders, which stay closed when an account leaves its folder,
and the home folder and the projects folder the rules are of and the name the
machine had then, which a run with another home or another name, or while the
projects folder is away, asks for.
`approve-settings-not-json` is without its line on stderr again: what couldn't
be written before the lock is named once, when the try after it failed too.

The two `approve-many-changes-…` were recorded for two things (v21/19, the
second security look): a zone that goes is shown with all it held, and the
repos that open are named right before the question. No written byte differs
once `~/Work`, where one of the changes moves the projects folder, is there.

`RECORD_ACCESS_RUNS=1` writes the recordings again and fails every run, so
that a recording made by accident is noticed.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import tomllib
import types
from collections.abc import Callable
from pathlib import Path

import own_temp
import pytest

from erudition import access, access_cli, dailynote, denyrules, refusals
from erudition.bootstrap import vault_rule
from erudition.manifest import host_key, load_manifest

RECORDINGS = Path(__file__).resolve().parent / "fixtures" / "access_runs"
BEFORE = dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone.utc)
NOW = dt.datetime(2026, 12, 24, 9, 30, tzinfo=dt.timezone.utc)
HOST = "testbox"

ACME_OWN = '  { zone = "professional/acme", allow = ["read", "write", "log"] },\n'
ALPHA = '  { zone = "shared/alpha", allow = ["read"] },\n'
BETA = '  { zone = "shared/beta", allow = ["read", "log"] },\n'

MANIFEST = f"""\
# Machine manifest: this comment stays.
[notes]
interface = "System/note-interface.toml"   # so does this one

[hosts.testbox]
projects_root = "~/Code"

[automation]
deny_terms = ["Exampleco"]

[access]
schema = 2

[accounts.personal]
github = ["someone"]

# acme's table loses this comment only when it is rewritten
[accounts.acme]
config_dir = "~/.claude-acme/.claude"
claude_md = "System/Claude/CLAUDE.scope.md"
grants = [
{ACME_OWN}]

[accounts.zed]
config_dir = "~/.claude-zed/.claude"
grants = [{{ zone = "professional/zed", allow = ["read", "write", "log"] }}]

[zones."professional/acme"]
notes = ["01-Projects/Acme"]
remotes = ["github.com/acme-corp"]

[zones."professional/zed"]
notes = ["01-Projects/Zed"]

[zones."shared/alpha"]
notes = ["Shared/Alpha"]   # the shared notes

[zones."shared/beta"]
notes = ["Shared/Beta"]

[zones."shared/garden"]
notes = ["01-Projects/Garden"]
repos = ["Garden"]
"""

FILES = {
    "System/note-interface.toml": '[folders]\nprojects = "01-Projects"\ndaily = "Daily/{yyyy}-{mm}-{dd}.md"\n'
                                  'daily_template = "Templates/Daily.md"\n',
    "System/Claude/CLAUDE.scope.md": "# Work setup ({scope})\n\nNotes:\n{notes}\nShared:\n{shared}\n"
                                     "Projects: {projects}\nVault: {vault}\n",
    "Templates/Daily.md": "---\ntype: daily\n---\n\n## Log\n",
    "Templates/Project.md": "---\ntype: project\nstatus: building\n---\n\n# {{title}}\n",
    "Shared/Alpha/Alpha.md": "# Alpha\n\nSee [[Linked]] and [[One]].\n",
    "Shared/Alpha/More.md": "# More\n\nPlain words.\n",
    "Shared/Beta/One.md": "# One\n",
    "Shared/Beta/Two.md": "# Two\n",
    "Notes/Linked.md": "# Linked\n\nA plain note.\n",
    "Notes/Second.md": "# Second\n",
    "A/Dup.md": "# Dup\n",
    "B/Dup.md": "# Dup\n",
    "01-Projects/Acme/Acme.md": "---\ntype: project\n---\n\n# Acme\n",
    "01-Projects/Zed/Zed.md": "---\ntype: project\n---\n\n# Zed\n",
    "01-Projects/Garden/Garden.md": "---\ntype: project\n---\n\n# Garden\n\nA planting planner.\n",
    "02-Areas/Rowing/Rowing.md": "---\ntype: area\n---\n\n# Rowing\n",
}


@dataclasses.dataclass
class World:
    vault: Path
    home: Path

    @property
    def manifest(self) -> Path:
        return self.vault / "System" / "machines.toml"

    @property
    def lock(self) -> Path:
        return self.vault / access.LOCK_PATH

    @property
    def acme(self) -> Path:
        return self.home / ".claude-acme" / ".claude"

    def write(self, rel: str, text: str) -> None:
        path = self.vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def swap(self, old: str, new: str, rel: str = "System/machines.toml") -> None:
        text = (self.vault / rel).read_bytes().decode("utf-8")
        assert text.count(old) == 1, f"{old!r} is {text.count(old)} times in {rel}"
        self.write(rel, text.replace(old, new))

    def approve(self) -> None:
        """What an earlier `access approve` left, without the commands."""
        access.write_lock(self.vault, load_manifest(self.vault).access, now=BEFORE)
        denyrules.refresh(self.vault)

    def tree(self) -> dict[str, bytes]:
        return {f"<{name}>/{p.relative_to(root).as_posix()}": p.read_bytes()
                for name, root in (("vault", self.vault), ("home", self.home)) for p in sorted(root.rglob("*"))
                if p.is_file() and ".git" not in p.parts}


def refused(monkeypatch, path: Path, times: int) -> list[int]:
    """The next `times` reads of `path` fail as they do on Windows while
    another program holds the file; returns what is left of them."""
    left = [1] * times

    def refusing(read):
        def held(self, *args, **kwargs):
            if self == path and left:
                left.pop()
                raise PermissionError(13, "Permission denied", str(path))
            return read(self, *args, **kwargs)

        return held

    for name in ("read_bytes", "read_text"):
        monkeypatch.setattr(Path, name, refusing(getattr(Path, name)))
    return left


def clock(monkeypatch) -> list[float]:
    """The time as `denyrules` and `dailynote` see it; only their sleep moves it."""
    now = [1000.0]
    fake = types.SimpleNamespace(monotonic=lambda: now[0], sleep=lambda seconds: now.__setitem__(0, now[0] + seconds))
    monkeypatch.setattr(dailynote, "time", fake)
    monkeypatch.setattr(denyrules, "time", fake)
    return now


@contextlib.contextmanager
def really_held(path: Path, seconds: float | None = None):
    """`path` opened by a program that shares it with nobody, for `seconds` or
    as long as the block runs. Windows only."""
    import _winapi

    handle = _winapi.CreateFile(str(path), _winapi.GENERIC_READ, 0, 0, _winapi.OPEN_EXISTING, 0, 0)
    if seconds is not None:
        threading.Timer(seconds, _winapi.CloseHandle, [handle]).start()
    try:
        yield
    finally:
        if seconds is None:
            _winapi.CloseHandle(handle)


def in_pytests_folder(tmp: Path) -> None:
    assert own_temp.holds(Path.home(), tmp), "only on a built vault, with a temp home"


def build(tmp: Path, monkeypatch) -> World:
    """A vault with two work accounts, whose config folders are on this
    machine, and one repo in a shared zone; nothing approved yet."""
    world = World(tmp.resolve() / "vault", tmp.resolve() / "home")
    for name in [n for n in os.environ if n.startswith(("ERUDITION_", "CLAUDE_", "T3CODE_"))]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(world.home))
    monkeypatch.setenv("USERPROFILE", str(world.home))
    monkeypatch.setenv("ERUDITION_HOST", HOST)
    in_pytests_folder(tmp)
    for rel, text in {**FILES, "System/machines.toml": MANIFEST}.items():
        world.write(rel, text)
    for folder in (world.acme, world.home / ".claude-zed" / ".claude", world.home / "Code" / "Private"):
        folder.mkdir(parents=True)
    (world.acme / "settings.json").write_bytes(
        b'{\n  "model": "opus",\n  "permissions": {\n    "deny": [\n      "Read(//etc/**)"\n    ]\n  }\n}\n')
    _repo(world.home / "Code" / "Garden", monkeypatch)
    return world


def _repo(repo: Path, monkeypatch) -> None:
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "Dev")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "dev@example.invalid")
        monkeypatch.setenv(f"GIT_{who}_DATE", "2026-11-01T10:00:00+00:00")
    repo.mkdir(parents=True)
    (repo / "README.md").write_bytes(b"# Garden\n\nA planting planner.\n")
    for args in (("init", "-q"), ("config", "core.autocrlf", "false"), ("config", "commit.gpgsign", "false"),
                 ("add", "-A"), ("commit", "-q", "-m", "Port the Exampleco importer")):
        subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True, timeout=60)


class Terminal(io.StringIO):
    """A terminal whose user types `answers`, each shown where it was typed,
    then ends the input."""

    def __init__(self, answers: tuple[str, ...], shown: io.StringIO) -> None:
        super().__init__()
        self.answers, self.shown = list(answers), shown

    def isatty(self) -> bool:
        return True

    def readline(self, *_size) -> str:
        said = self.answers.pop(0) if self.answers else None
        self.shown.write("<end of input>\n" if said is None else f"<{said}>\n")
        return "" if said is None else f"{said}\n"


@dataclasses.dataclass(frozen=True)
class Run:
    """One command. `answers` None: no terminal. `approved`: whether an
    earlier approval is in place before `edit` changes the vault."""

    command: str
    answers: tuple[str, ...] | None = None
    edit: Callable[[World], None] = lambda _world: None
    approved: bool = True
    account: str | None = None


def wider(world: World) -> None:
    world.swap(ACME_OWN, ACME_OWN + ALPHA)


def _then(*edits: Callable[[World], None]) -> Callable[[World], None]:
    def all_of(world: World) -> None:
        for edit in edits:
            edit(world)

    return all_of


def _swap(old: str, new: str, rel: str = "System/machines.toml") -> Callable[[World], None]:
    return lambda world: world.swap(old, new, rel)


def _write(rel: str, text: str) -> Callable[[World], None]:
    return lambda world: world.write(rel, text)


def _crlf(world: World) -> None:
    world.manifest.write_bytes(world.manifest.read_bytes().replace(b"\n", b"\r\n"))


def _narrower(world: World) -> None:
    world.swap(ACME_OWN, '  { zone = "professional/acme", allow = ["read"] },\n')


def _a_rule_gone(world: World) -> None:
    settings = json.loads((world.acme / "settings.json").read_text(encoding="utf-8"))
    settings["permissions"]["deny"] = settings["permissions"]["deny"][:-1]
    (world.acme / "settings.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8", newline="\n")


def another_table(world: World) -> None:
    world.swap('[zones."shared/garden"]\nnotes = ["01-Projects/Garden"]\nrepos = ["Garden"]\n', "")
    world.swap("[accounts.zed]", '[accounts.yew]\ngrants = [{ zone = "shared/beta", allow = ["log"] }]\n\n[accounts.zed]')
    world.swap("grants = [\n", 'deny = ["01-Projects/Acme/Contracts"]\ngrants = [\n')
    (world.home / "Work").mkdir()
    world.swap('projects_root = "~/Code"', 'projects_root = "~/Work"')


def _no_config_folders(world: World) -> None:
    for name in ("acme", "zed"):
        shutil.rmtree(world.home / f".claude-{name}")


def _nothing_derived(world: World) -> None:
    shutil.rmtree(world.vault / ".erudition")


HITS = _write("Shared/Alpha/More.md", "# More\n\nWrite to someone@example.com.\nAsk Zed about Rowing.\n")
LINKED_HIT = _write("Notes/Linked.md", "# Linked\n\nFrom the Rowing plan.\n")
NO_LINKS = _write("Shared/Alpha/Alpha.md", "# Alpha\n\nNo links.\n")
ZED_IN_PARTS = _swap('grants = [{ zone = "professional/zed", allow = ["read", "write", "log"] }]\n',
                     '\n[[accounts.zed.grants]]\nzone = "professional/zed"\nallow = ["read", "write", "log"]\n'
                     '\n[[accounts.zed.grants]]\nzone = "shared/alpha"\nallow = ["read"]\n')

RUNS = {
    "approve-first-yes": Run("access approve --yes", approved=False),
    "approve-first-answered-yes": Run("access approve", ("y",), approved=False),
    "approve-first-answered-no": Run("access approve", ("n",), approved=False),
    "approve-first-no-terminal": Run("access approve", approved=False),
    "approve-first-end-of-input": Run("access approve", (), approved=False),
    "approve-first-offers-taken": Run("access approve", ("y", "y", "y"), edit=wider, approved=False),
    "approve-no-manifest": Run("access approve --yes", edit=lambda w: w.manifest.unlink(), approved=False),
    "approve-no-change": Run("access approve"),
    "approve-no-change-a-deny-rule-gone": Run("access approve", edit=_a_rule_gone),
    "approve-no-change-a-new-template": Run(
        "access approve", edit=_swap("# Work setup", "# Set up", "System/Claude/CLAUDE.scope.md")),
    "approve-no-change-no-config-folder": Run("access approve", edit=_then(_no_config_folders, _nothing_derived)),
    "approve-wider-yes": Run("access approve --yes", edit=_then(wider, NO_LINKS)),
    "approve-narrower-answered-yes": Run("access approve", ("yes",), edit=_narrower),
    "approve-many-changes-yes": Run("access approve --yes", edit=another_table),
    "approve-many-changes-answered-no": Run("access approve", ("",), edit=another_table),
    "approve-offers-taken": Run("access approve", ("y", "y", "y"), edit=wider),
    "approve-offers-refused": Run("access approve", ("n", "n", "y"), edit=wider),
    "approve-offers-listed-yes": Run("access approve --yes", edit=wider),
    "approve-offers-no-terminal": Run("access approve", edit=wider),
    "approve-offers-end-of-input": Run("access approve", ("y",), edit=wider),
    "approve-offer-taken-then-no": Run("access approve", ("y", "n", "n"), edit=wider),
    "approve-offer-taken-then-end-of-input": Run("access approve", ("y", "y"), edit=wider),
    "approve-offer-with-a-hit-shared-anyway": Run("access approve", ("n", "y", "y", "y"), edit=_then(wider, LINKED_HIT)),
    "approve-offer-with-a-hit-refused": Run("access approve", ("n", "y", "n", "y"), edit=_then(wider, LINKED_HIT)),
    "approve-offer-with-a-hit-end-of-input": Run("access approve", ("n", "y"), edit=_then(wider, LINKED_HIT)),
    "approve-offer-made-moot-by-another": Run(
        "access approve", ("y", "n", "y"),
        edit=_then(_swap(ACME_OWN, ACME_OWN + ALPHA + BETA), _write("Shared/Beta/One.md", "# One\n\n[[Linked]] [[Second]]\n"))),
    "approve-links-not-offered": Run(
        "access approve", ("y",),
        edit=_then(wider, _swap("grants = [\n", 'deny = ["Shared/Beta/One.md"]\ngrants = [\n'),
                   _swap(ACME_OWN, ACME_OWN + BETA),
                   _write("Shared/Alpha/Alpha.md", "# Alpha\n\n[[Nowhere]] [[Dup]] [[Zed]] [[One]]\n"))),
    "approve-crlf-offers-taken": Run("access approve", ("y", "y", "y"), edit=_then(wider, _crlf)),
    "approve-not-toml": Run("access approve --yes", edit=_write("System/machines.toml", "[not toml")),
    "approve-old-format": Run("access approve --yes", edit=_write("System/machines.toml", '[scopes]\nshared = ["A"]\n')),
    "approve-overlapping-zones": Run(
        "access approve --yes", edit=_swap('notes = ["Shared/Beta"]', 'notes = ["Shared/Alpha/Deep"]')),
    "approve-lock-in-conflict": Run(
        "access approve --yes", edit=lambda w: w.write(access.LOCK_PATH, "<<<<<<< ours\nschema = 2\n>>>>>>> theirs\n")),
    "approve-lock-edited-by-hand": Run(
        "access approve", ("n", "n", "y"),
        edit=_then(wider, _swap('label = "beta"', 'label = "gamma"', access.LOCK_PATH))),
    "approve-settings-not-json": Run(
        "access approve --yes", edit=_then(wider, lambda w: (w.acme / "settings.json").write_bytes(b"{ not json"))),
    "approve-template-gone": Run(
        "access approve --yes", edit=_then(wider, lambda w: (w.vault / "System/Claude/CLAUDE.scope.md").unlink())),
    "approve-as-a-work-account": Run("access approve --yes", edit=wider, account="acme"),
    "grant-offers-taken": Run("zone grant acme shared/alpha read", ("y", "y")),
    "grant-offers-refused": Run("zone grant acme shared/alpha read,write", ("n", "")),
    "grant-offers-listed-yes": Run("zone grant acme shared/alpha read --yes"),
    "grant-no-terminal": Run("zone grant zed shared/alpha read"),
    "grant-hits-shared-anyway": Run("zone grant acme shared/alpha read", ("y", "n", "n"), edit=HITS),
    "grant-hits-refused": Run("zone grant acme shared/alpha read", ("n",), edit=HITS),
    "grant-hits-no-terminal": Run("zone grant acme shared/alpha read", edit=HITS),
    "grant-hits-yes": Run("zone grant acme shared/alpha read --yes", edit=HITS),
    "grant-a-repo-with-a-hit": Run("zone grant acme shared/garden read,log", ("y",)),
    "grant-log-only": Run("zone grant acme shared/alpha log", ("y",)),
    "grant-what-is-held": Run("zone grant acme professional/acme read"),
    "grant-more-of-a-zone": Run("zone grant acme shared/alpha log,write", ("y",), edit=_then(wider, NO_LINKS)),
    "grant-another-orgs-zone": Run("zone grant acme professional/zed read", ("y",)),
    "grant-before-any-approval": Run("zone grant acme shared/alpha read", ("n", "n"), approved=False),
    "grant-offer-that-cant-be-written": Run("zone grant acme shared/alpha read", ("y", "y"), edit=ZED_IN_PARTS),
    "grant-to-the-personal-account": Run("zone grant personal shared/alpha nothing"),
    "grant-to-nobody": Run("zone grant nobody shared/alpha read"),
    "grant-on-no-zone": Run("zone grant acme shared/nowhere nothing"),
    "grant-no-action": Run("zone grant acme shared/alpha read,delete"),
    "grant-an-account-in-parts": Run("zone grant zed shared/alpha read", edit=ZED_IN_PARTS),
    "grant-manifest-broken-elsewhere": Run(
        "zone grant acme professional/zed read", edit=_swap('deny_terms = ["Exampleco"]', "deny_terms = 5")),
    "grant-shared-manifest-broken-elsewhere": Run(
        "zone grant acme shared/alpha read", edit=_swap('deny_terms = ["Exampleco"]', "deny_terms = 5")),
    "grant-not-toml": Run("zone grant acme shared/alpha read", edit=_write("System/machines.toml", "[not toml")),
    "grant-crlf": Run("zone grant acme shared/alpha read", ("n", "y"), edit=_crlf),
    "grant-mixed-line-ends": Run(
        "zone grant acme professional/acme log", edit=_swap("# Machine manifest", "# One CRLF\r\n# Machine manifest")),
    "grant-as-a-work-account": Run("zone grant acme shared/alpha read --yes", account="acme"),
    "revoke-a-zone": Run("zone revoke acme shared/alpha", edit=wider),
    "revoke-one-action": Run("zone revoke acme professional/acme write"),
    "revoke-an-action-not-held": Run("zone revoke acme shared/alpha write,log", edit=wider),
    "revoke-every-action-by-name": Run("zone revoke acme professional/acme read,write,log"),
    "revoke-what-was-never-granted": Run("zone revoke acme shared/alpha"),
    "revoke-no-action": Run("zone revoke acme professional/acme all"),
    "revoke-from-the-personal-account": Run("zone revoke personal shared/alpha"),
    "revoke-old-format": Run("zone revoke acme shared/alpha", edit=_write("System/machines.toml", "[scopes]\n")),
    "revoke-as-a-work-account": Run("zone revoke acme professional/acme", account="acme"),
    "zone-add": Run("zone add professional/yew --notes 01-Projects/Yew --remotes github.com/yew --allow-missing"),
    "zone-add-not-there": Run("zone add professional/yew --notes 01-Projects/Yew Notes --repos Yew --remotes github.com/yew"),
    "zone-add-hits-refused": Run("zone add shared/letters --label Letters --notes Notes", ("n",), edit=LINKED_HIT),
    "zone-add-hits-yes": Run("zone add shared/letters --notes Notes --yes", edit=LINKED_HIT),
    "zone-add-overlap": Run("zone add professional/yew --notes Shared"),
    "scope-add": Run("scope add Yew"),
    "scope-add-again": Run("scope add Acme"),
    "suggest-taken": Run("access suggest shared/alpha", ("y", "y"), edit=wider),
    "suggest-no-terminal": Run("access suggest shared/alpha", edit=wider),
    "suggest-nothing": Run("access suggest shared/beta", ("y",)),
}

_ENTRY = {"access": lambda argv: access_cli.run(argv), "zone": lambda argv: access_cli.run_zone(argv),
          "scope": lambda argv: access_cli.run_scope(argv)}


def _lines(text: str) -> list[str]:
    return text.splitlines(keepends=True)


def placed(world: World, text: str) -> str:
    """`text` with the temp folder's paths, in every spelling, by name."""
    for name, root in (("<vault>", world.vault), ("<home>", world.home)):
        text = text.replace(vault_rule(root), f"/{name}")
        for spelling in (json.dumps(str(root))[1:-1], str(root), root.as_posix()):
            text = text.replace(spelling, name)
    if sys.platform == "win32":
        text = re.sub(r"(<(?:vault|home)>)((?:\\+[\w.~-]+)+)", lambda m: m[1] + re.sub(r"\\+", "/", m[2]), text)
    try:
        tomllib.loads(world.manifest.read_text(encoding="utf-8")) if world.manifest.is_file() else None
    except tomllib.TOMLDecodeError as exc:
        text = text.replace(str(exc), "<tomllib>")
    return text


def _fingerprints(world: World) -> dict[str, str]:
    """Each account's deny record hashes the temp folder's path: its value
    reads `<the lock's>` where it is the approved table's own, on this disk."""
    lock = access.load_lock(world.vault)
    if not isinstance(lock, access.AccessTable):
        return {}
    sha, host = denyrules.lock_sha(lock), host_key()
    repos, live, *_ = denyrules._Found.on(host, world.vault, lock)
    return {denyrules.fingerprint(sha, host, repos, live, world.vault, denyrules.outside_rules(
        lock, account, world.vault, host, repos, denyrules.Seen(), live)): "<the lock's>"
        for account in lock.accounts if account != access.PERSONAL}


def played(world: World, run: Run, monkeypatch) -> dict:
    """What `run` said, answered with, and wrote."""
    if run.approved:
        world.approve()
    run.edit(world)
    if run.account:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.home / f".claude-{run.account}" / ".claude"))
    write_lock, write = access.write_lock, dailynote.write_bytes_atomic
    writes: list[str] = []

    def noted(vault: Path, target: Path, *rest) -> None:
        writes.append(placed(world, Path(os.path.realpath(target)).as_posix()))
        write(vault, target, *rest)

    monkeypatch.setattr(access, "write_lock", lambda vault, table, host=None, now=None: write_lock(vault, table, host, NOW))
    monkeypatch.setattr(dailynote, "write_bytes_atomic", noted)
    out, err, before = io.StringIO(), io.StringIO(), world.tree()
    monkeypatch.setattr(sys, "stdin", io.StringIO() if run.answers is None else Terminal(run.answers, out))
    program, *argv = run.command.split(" ")
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = _ENTRY[program]([argv[0], "--vault", str(world.vault), *argv[1:]] if program != "scope"
                               else [*argv, "--vault", str(world.vault)])
    after, stamps = world.tree(), _fingerprints(world)

    def content(data: bytes) -> list[str]:
        text = data.decode("utf-8", errors="surrogateescape")
        for stamp, name in stamps.items():
            text = text.replace(stamp, name)
        return _lines(placed(world, text))

    return {
        "command": run.command,
        "account": run.account or "personal",
        "answers": None if run.answers is None else list(run.answers),
        "exit": code,
        "stdout": _lines(placed(world, out.getvalue())),
        "stderr": _lines(placed(world, err.getvalue())),
        "writes": writes,
        "files": {rel: content(after[rel]) if rel in after else None
                  for rel in sorted(before.keys() | after.keys()) if before.get(rel) != after.get(rel)},
    }


@pytest.mark.parametrize("name", RUNS)
def test_a_run_says_and_writes_what_it_did_before(tmp_path, monkeypatch, name):
    said = played(build(tmp_path, monkeypatch), RUNS[name], monkeypatch)
    recording = RECORDINGS / f"{name}.json"
    if os.environ.get("RECORD_ACCESS_RUNS"):
        recording.parent.mkdir(exist_ok=True)
        recording.write_text(json.dumps(said, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        pytest.fail(f"recorded {name}; run again without RECORD_ACCESS_RUNS")
    assert said == json.loads(recording.read_text(encoding="utf-8"))


def test_every_recording_has_its_run():
    assert {p.stem for p in RECORDINGS.glob("*.json")} == set(RUNS)


# What a work account may name, printed

LINK = "up\x1bM\x9b2Khid \u202eden"
"""As much as a link's text may hold: no bracket and no line break."""
FILE = "to \u202eok\x9b4F" if sys.platform == "win32" else f"{LINK}\r\x1b[4F\x1b[8m\nFORGED"
WORD = FILE.replace(" ", "_")


def crafted(world: World) -> None:
    """Every place whose text the commands show holds signs that move or hide
    what is on a terminal, as far as the system lets a file be called so."""
    quoted, garden = json.dumps(FILE), world.home / "Code/Garden"
    linked = "Linked" if sys.platform == "win32" else f"t{LINK}"
    world.write(f"Shared/Alpha/{FILE}.md", f"[[{LINK}]] [[{linked}]] [[z{linked}]] [[d{linked}]]\n"
                                           f"someone@example.com about {LINK} and Rowing\n")
    for folder in ("Notes/", "Shared/Beta/z", "A/d", "B/d"):
        world.write(f"{folder}{linked}.md", f"# {LINK}\n\nsomeone@example.com\n")
    world.write(f"02-Areas/Rowing/{LINK if sys.platform != 'win32' else FILE}.md", "# Rowing\n")
    world.write(f"01-Projects/Garden/{FILE}.md", f"[[{linked}]]\n")
    world.write(f"01-Projects/Acme/{FILE}.md", "---\ntouched_by: [acme]\n---\n")
    world.write("Daily/2026-12-01.md", f"---\ntype: daily\n---\n\n## Log\n- [[Acme]] {LINK} (acme)\n")
    (garden / f"{FILE}.txt").write_text("someone@example.com\n", encoding="utf-8")
    for args in (("add", "-A"), ("commit", "-q", "-m", f"Ask someone@example.com\n\n{LINK} someone@example.com")):
        subprocess.run(["git", "-C", str(garden), *args], capture_output=True, check=True, timeout=60)
    world.swap('notes = ["01-Projects/Acme"]\n', f'notes = ["01-Projects/Acme"]\nlabel = {quoted}\nrepos = [{quoted}]\n')
    world.swap('config_dir = "~/.claude-zed/.claude"\n',
               f'config_dir = {json.dumps(f"~/.claude-zed/{FILE}")}\nclaude_md = {quoted}\nskills = [{quoted}]\ndeny = [{quoted}]\n')
    config = world.home / ".claude-zed" / FILE
    config.mkdir(parents=True)
    (config / "settings.json").write_text("{ not json", encoding="utf-8")
    refusals.record(world.vault, account="acme", action="read", path=FILE, zone=None, rule=FILE, surface="mcp")


CRAFTED = {
    **{name: run for name, run in RUNS.items() if "not-toml" not in name and "old-format" not in name and name not in (
        "approve-no-manifest", "approve-no-change-no-config-folder")},
    "show": Run(f"access show acme --path {WORD}"),
    "show-another": Run("access show zed"),
    "show-nobody": Run(f"access show {WORD}"),
    "purge": Run("access purge acme"),
    "purge-apply": Run("access purge acme --apply", ("y",)),
    "export": Run(f"access export professional/acme ~/{WORD}"),
    "zone-add-crafted": Run(f"zone add shared/new --notes Notes 02-Areas --repos {WORD} --allow-missing", ("y",)),
    "zone-add-crafted-notes": Run(f"zone add professional/new --notes 01-Projects/Acme/{WORD}"),
    "zone-add-crafted-not-there": Run(f"zone add professional/new --notes 01-Projects/{WORD} --repos {WORD}"),
    "scope-add-crafted": Run(f"scope add Yew --config-dir {WORD}"),
    "scope-add-no-name": Run(f"scope add {WORD}"),
}


@pytest.mark.parametrize("name", CRAFTED)
def test_nothing_a_work_account_names_moves_or_hides_what_is_printed(tmp_path, monkeypatch, name):
    """A note's link or file name could take the lines above it off the
    screen, so that the yes was given to a grant nobody saw."""
    run = CRAFTED[name]
    said = played(build(tmp_path, monkeypatch), dataclasses.replace(run, edit=_then(crafted, run.edit)), monkeypatch)
    lines = "".join([*said["stdout"], *said["stderr"]]).split("\n")
    assert [line for line in lines if not line.isprintable() or line.startswith("FORGED")] == []


def test_a_crafted_name_is_shown_by_its_signs_and_any_other_as_it_is(tmp_path, monkeypatch):
    plain = 'Zoë’s plan — "50 %" (2)'
    edits = _then(wider, _write("Shared/Alpha/Alpha.md", f"[[{LINK}]] [[{plain}]]\n"))
    said = played(build(tmp_path, monkeypatch), Run("access approve", ("n",), edit=edits), monkeypatch)
    assert said["stdout"][:4] == [
        "+ grant acme shared/alpha read\n", "Links not offered:\n",
        f"  {plain}: unresolved (linked from Shared/Alpha/Alpha.md)\n",
        "  up\\x1bM\\x9b2Khid \\u202eden: unresolved (linked from Shared/Alpha/Alpha.md)\n"]
