"""Who counts as the personal account for the commands only it may run (v21/22).

One Claude config folder can be the personal one in a vault and a work
account's in another. It is personal for a command only when every vault
concerned says so: this machine's own, and the one the command would read.
The vaults and the home are built here; the commands themselves are stood in
for by `ran`, except `digest`, which asks for `--stats` alone."""

from __future__ import annotations

import argparse
import dataclasses
import io
import itertools
import json
import os
import shutil
import sys
import tomllib
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path

import own_temp
import pytest

from erudition import access, bootstrap, cli, digest, doctor, hooks, lint, pending, upgrade, verdicts
from erudition.access import write_lock
from erudition.manifest import load_manifest
from test_lint_scope import NOBODY_SAYS, _link

MANIFEST = """\
[access]
schema = 2

[accounts.personal]
{personal}

[accounts.acme]
config_dir = '{acme}'
grants = [{{ zone = "professional/acme", allow = ["read"] }}]

[zones."professional/acme"]
notes = ["01-Projects/Acme"]
"""

RAN = 7


def ran(argv: list[str]) -> int:
    return RAN


@dataclasses.dataclass
class Machine:
    """A shell whose Claude config folder is `shell`. `mine` calls that
    folder personal, `works` calls it acme's, `strange` knows it not, `bare`
    has no lock, `spoiled` one that can't be read, and `gone` isn't there."""

    root: Path

    def vault(self, name: str) -> Path:
        return self.root / name

    @property
    def shell(self) -> Path:
        return self.root / "claude-x"


def approved(vault: Path, personal: Path | None, acme: Path) -> None:
    """Makes it a vault whose lock gives the accounts these config folders."""
    (vault / "System").mkdir(parents=True, exist_ok=True)
    (vault / "System/machines.toml").write_text(MANIFEST.format(
        personal=f"config_dir = '{personal}'" if personal else "", acme=acme), encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.delenv("CLAUDE_CONFIG_DIR", raising=False)
        write_lock(vault, load_manifest(vault).access)


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Machine:
    machine = Machine(tmp_path_factory.mktemp("accounts").resolve())
    assert own_temp.holds(machine.root)
    other = machine.root / "claude-other"
    machine.shell.mkdir()
    for name, personal, acme in (("mine", machine.shell, other), ("works", None, machine.shell), ("strange", None, other),
                                 ("spoiled", machine.shell, other), ("bare", machine.shell, other)):
        approved(machine.vault(name), personal, acme)
    (machine.vault("bare") / access.LOCK_PATH).unlink()
    (machine.vault("spoiled") / access.LOCK_PATH).write_text("not = [toml\n", encoding="utf-8")
    return machine


@pytest.fixture
def shell(built, tmp_path, monkeypatch) -> Machine:
    """The shell in an empty folder and an empty home, with no vault configured."""
    for name in [*os.environ]:
        if name.startswith(("ERUDITION_", "CLAUDE_")) or name == "ERU_AUTOMATION":
            monkeypatch.delenv(name)
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    (tmp_path / "here").mkdir()
    monkeypatch.chdir(tmp_path / "here")
    assert own_temp.holds(Path.home())
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(built.shell))
    return built


@pytest.fixture
def machine(shell, monkeypatch) -> Machine:
    """The shell with the commands stood in for."""
    for command in ("bootstrap", "doctor", "pending", "upgrade"):
        monkeypatch.setitem(cli.RUNNERS, command, (__name__, "ran"))
    monkeypatch.setattr(verdicts, "stats", lambda vault, days: "the stats")
    return shell


def names_its_vault(patch: pytest.MonkeyPatch, how: str, vault: Path) -> None:
    config = Path.home().parent / "config.toml" if how == "ERUDITION_CONFIG" else Path.home() / ".config/erudition/erudition.toml"
    if how == "ERUDITION_VAULT_PATH":
        patch.setenv(how, str(vault))
        return
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(f"vault_path = '{vault}'\n", encoding="utf-8")
    if how == "ERUDITION_CONFIG":
        patch.setenv(how, str(config))


def outcome(capsys, command: str, *options: str) -> str:
    """"runs", or the account that the refusal says this is, if anything does."""
    capsys.readouterr()
    with pytest.raises(SystemExit) as end:
        cli.main([*command.split(), *options])
    out = capsys.readouterr().out
    if end.value.code == RAN or (command == "digest --stats" and end.value.code == 0 and out == "the stats\n"):
        return "runs"
    if out == NOBODY_SAYS:
        return "nobody says"
    refused = f"Refused: only the personal account can run erudition {command} (this is "
    assert end.value.code == 1 and out.startswith(refused), out
    return out.removeprefix(refused).removesuffix(").\n")


SAID = {
    ("mine", "mine"): "runs", ("mine", "works"): "acme", ("mine", "strange"): "foreign", ("mine", "bare"): "foreign",
    ("mine", "spoiled"): "foreign", ("mine", "gone"): "foreign", ("mine", None): "runs",
    ("works", "mine"): "acme", ("works", "works"): "acme", ("works", "strange"): "acme", ("works", None): "acme",
    ("strange", "mine"): "foreign", ("strange", "works"): "foreign", ("bare", "mine"): "foreign", ("spoiled", "mine"): "foreign",
    ("spoiled", None): "nobody says", ("gone", "mine"): "runs", ("gone", "works"): "acme", ("gone", None): "nobody says",
    (None, "mine"): "runs", (None, "works"): "acme", (None, "spoiled"): "foreign", (None, None): "nobody says",
}
"""Per (this machine's own vault, the one named with `--vault`) what comes of it."""


def spellings(vault: Path, other: Path) -> Iterator[list[str]]:
    yield ["--vault", str(vault)]
    yield [f"--vault={vault}"]
    yield ["--vault", str(other), "--vault", str(vault)]
    yield [f"--vault={other}", f"--vault={vault}"]
    yield ["--vault", str(other), f"--vault={vault}"]
    yield ["--vau", str(vault)]
    yield [f"--v={vault}"]


@pytest.mark.parametrize("how", ["ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "the home's config"])
@pytest.mark.parametrize("command", ["bootstrap", "doctor", "pending", "upgrade"])
def test_a_shell_is_personal_only_where_every_vault_says_so(machine, monkeypatch, capsys, command, how):
    for (own, named), expected in SAID.items():
        ways = spellings(machine.vault(named), machine.vault("works" if named == "mine" else "mine")) if named else [[]]
        with monkeypatch.context() as patch:
            if own:
                names_its_vault(patch, how, machine.vault(own))
            for options in ways:
                assert outcome(capsys, command, *options) == expected, (own, options)
        (Path.home() / ".config/erudition/erudition.toml").unlink(missing_ok=True)


@pytest.mark.parametrize("command", ["bootstrap", "doctor", "upgrade"])
def test_the_config_of_a_vault_that_was_moved_can_be_mended(machine, monkeypatch, capsys, command):
    """In the vault's new place, or naming it: the old place holds nothing."""
    config = Path.home() / ".config/erudition/erudition.toml"
    config.parent.mkdir(parents=True)
    for text in (f"vault_path = '{machine.vault('gone')}'\n", "vault_path = \n"):
        config.write_text(text, encoding="utf-8")
        for name, said in (("mine", "runs"), ("works", "acme"), ("bare", "foreign")):
            assert outcome(capsys, command, "--vault", str(machine.vault(name))) == said
            with monkeypatch.context() as patch:
                patch.chdir(machine.vault(name))
                assert outcome(capsys, command) == (said if name != "bare" else "nobody says")
        assert outcome(capsys, command) == "nobody says"


def test_no_vault_with_a_lock_is_told_the_same_whatever_is_there_instead(machine, monkeypatch, capsys, tmp_path):
    """An account can have any folder named, and isn't told whether it is there."""
    (tmp_path / "a file.md").write_text("x\n", encoding="utf-8")
    (tmp_path / "a folder").mkdir()
    for command in ("pending", "digest --stats", "doctor"):
        for name in ("a file.md", "a folder", "nothing"):
            for how in ("ERUDITION_VAULT_PATH", "the home's config"):
                with monkeypatch.context() as patch:
                    names_its_vault(patch, how, tmp_path / name)
                    assert lint_says(capsys) == (1, NOBODY_SAYS)
                    assert outcome(capsys, command) == "nobody says", (name, how)


def test_the_commands_mend_the_config_of_a_vault_that_was_moved(shell, monkeypatch, capsys, tmp_path):
    """The commands themselves, in the personal account's shell with a config
    folder of its own, which only the lock in the new place knows."""
    config, moved = Path.home() / ".config/erudition/erudition.toml", tmp_path / "new place"
    shutil.copytree(shell.vault("mine"), moved)
    names_its_vault(monkeypatch, "the home's config", tmp_path / "old place")

    def says(*argv: str) -> str:
        with pytest.raises(SystemExit):
            cli.main([*argv])
        return capsys.readouterr().out

    (left := tmp_path / "old place/.obsidian").mkdir(parents=True)
    assert "leave nothing in its old place" in says("pending")
    assert says("bootstrap", "--vault", str(moved)).startswith("Refused")
    left.rmdir()
    left.parent.rmdir()
    for command in ("doctor", "bootstrap", "doctor"):
        assert str(moved) in says(command, "--vault", str(moved)).splitlines()[0]
    assert tomllib.loads(config.read_text(encoding="utf-8")) == {"vault_path": moved.as_posix()}
    for command in ("pending", "lint", "doctor"):
        assert "Refused" not in says(command)


@pytest.mark.parametrize("own, expected", [(own, said) for (own, named), said in SAID.items() if named is None])
def test_the_stats_are_for_the_personal_account_of_this_machines_vault(machine, monkeypatch, capsys, own, expected):
    if own:
        names_its_vault(monkeypatch, "ERUDITION_VAULT_PATH", machine.vault(own))
    assert outcome(capsys, "digest --stats") == expected


@pytest.mark.parametrize("command, reads_it", [
    ("pending", True), ("digest --stats", True), ("doctor", False), ("bootstrap", False), ("upgrade", False)])
def test_a_config_in_the_working_folder_makes_nobody_personal(machine, monkeypatch, capsys, command, reads_it):
    """And where the command would read the vault it names, that one is asked too."""
    (Path.cwd() / "erudition.toml").write_text(f"vault_path = '{machine.vault('mine')}'\n", encoding="utf-8")
    assert outcome(capsys, command) == "nobody says"
    for own, said in (("works", "acme"), ("mine", "runs")):
        names_its_vault(monkeypatch, "the home's config", machine.vault(own))
        assert outcome(capsys, command) == said
    for named, said in (("works", "acme"), ("spoiled", "foreign")):
        (Path.cwd() / "erudition.toml").write_text(f"vault_path = '{machine.vault(named)}'\n", encoding="utf-8")
        assert outcome(capsys, command) == (said if reads_it else "runs")


NOT_VALID = pytest.mark.parametrize("broken", [b"not = [toml\n", "vault_path = 'x'\n".encode("utf-16")], ids=["no TOML", "utf-16"])


@NOT_VALID
def test_a_config_in_the_working_folder_that_isnt_valid_makes_nobody_personal(machine, monkeypatch, capsys, broken):
    (Path.cwd() / "erudition.toml").write_bytes(broken)
    assert outcome(capsys, "pending") == "nobody says"
    for own, said in (("works", "acme"), ("strange", "foreign"), ("spoiled", "nobody says"), ("mine", "runs")):
        names_its_vault(monkeypatch, "the home's config", machine.vault(own))
        assert (own, outcome(capsys, "pending")) == (own, said)


@NOT_VALID
@pytest.mark.parametrize("command", ["pending", "lint", "digest --stats"])
def test_a_command_says_which_config_isnt_valid_to_the_personal_account_alone(shell, monkeypatch, capsys, command, broken):
    """And ends there, whatever the vault of this machine holds."""
    config = Path.cwd() / "erudition.toml"
    config.write_bytes(broken)
    for own in ("works", "mine"):
        names_its_vault(monkeypatch, "the home's config", shell.vault(own))
        capsys.readouterr()
        with pytest.raises(SystemExit) as end:
            cli.main(command.split())
        said = "".join(capsys.readouterr())
        assert end.value.code != 0 or (own, command) == ("works", "lint"), said
        assert (str(config) in said) is (own == "mine"), said
    lines = [line for line in said.splitlines() if line]
    assert len(lines) == 1 and lines[0].startswith("⚠️ ") and "line 1" in lines[0], said


@pytest.mark.parametrize("command, reads_it", [("doctor", True), ("bootstrap", True), ("upgrade", True), ("pending", False)])
def test_the_vault_a_command_finds_by_itself_is_asked(machine, monkeypatch, capsys, command, reads_it):
    """`doctor`, `bootstrap` and `upgrade` take the folder they are run in,
    or the one in the home's config, before what the environment names."""
    names_its_vault(monkeypatch, "ERUDITION_VAULT_PATH", machine.vault("mine"))
    expected = "acme" if reads_it else "runs"
    names_its_vault(monkeypatch, "the home's config", machine.vault("works"))
    assert outcome(capsys, command) == expected
    names_its_vault(monkeypatch, "the home's config", machine.vault("mine"))
    assert outcome(capsys, command) == "runs"
    monkeypatch.chdir(machine.vault("works"))
    assert outcome(capsys, command) == expected


@pytest.mark.parametrize("command", ["doctor", "bootstrap"])
def test_another_homes_vault_is_asked(machine, monkeypatch, capsys, tmp_path, command):
    names_its_vault(monkeypatch, "ERUDITION_VAULT_PATH", machine.vault("mine"))
    config = tmp_path / "other/.config/erudition/erudition.toml"
    config.parent.mkdir(parents=True)
    config.write_text(f"vault_path = '{machine.vault('works')}'\n", encoding="utf-8")
    spelled = f"{tmp_path / 'other'} " if sys.platform == "win32" else f"{tmp_path}/gone/../other"
    assert Path(spelled).resolve() == tmp_path / "other"
    for options in (["--home", str(tmp_path / "other")], [f"--home={tmp_path / 'other'}"], ["--home", spelled]):
        assert outcome(capsys, command, *options) == "acme"


def test_a_folder_named_with_a_tilde_is_asked_in_both_its_readings(machine, monkeypatch, capsys):
    """`doctor` takes `~` for a folder's name, `lint` for the home."""
    names_its_vault(monkeypatch, "ERUDITION_VAULT_PATH", machine.vault("mine"))
    for folder, name in ((Path.home(), "mine"), (Path.cwd() / "~", "works")):
        (folder / "v/System").mkdir(parents=True)
        (folder / "v" / access.LOCK_PATH).write_bytes((machine.vault(name) / access.LOCK_PATH).read_bytes())
    assert outcome(capsys, "doctor", "--vault=~/v") == "acme"
    assert outcome(capsys, "doctor", "--vault=~nobody-here/v") == "foreign"


def lint_says(capsys, *options: str) -> tuple[object, str]:
    capsys.readouterr()
    with pytest.raises(SystemExit) as end:
        cli.main(["lint", *options])
    return end.value.code, capsys.readouterr().out


@pytest.mark.parametrize("given, beside", [
    ("./~/v", "{here}/~/v"), (".//~/v", "{here}/~/v"),
    pytest.param("{home}/v ", "\\\\?\\{home}\\v ",
                 marks=pytest.mark.skipif(sys.platform != "win32", reason="elsewhere the space is part of the name"))])
def test_the_folder_that_is_opened_is_the_one_that_is_asked(machine, monkeypatch, capsys, given, beside):
    """The home's `v` calls this account acme; the folder that the text could
    be taken for calls it personal, as this machine's own vault does."""
    names_its_vault(monkeypatch, "ERUDITION_VAULT_PATH", machine.vault("mine"))
    places = {"here": Path.cwd(), "home": Path.home()}
    for folder, name in ((str(Path.home() / "v"), "works"), (beside.format(**places), "mine")):
        os.makedirs(os.path.join(folder, "System"))
        with open(os.path.join(folder, *access.LOCK_PATH.split("/")), "wb") as lock:
            lock.write((machine.vault(name) / access.LOCK_PATH).read_bytes())
    code, out = lint_says(capsys, "--vault", given.format(**places))
    assert code == 1 and out.startswith("Refused: "), out
    config = Path.home() / ".config/erudition/erudition.toml"
    config.parent.mkdir(parents=True)
    config.write_text(f"vault_path = '{given.format(**places)}'\n", encoding="utf-8")
    assert outcome(capsys, "doctor") == "acme"


def test_the_default_folder_stays_personal_where_no_lock_gives_it_away(machine, monkeypatch, capsys):
    """A shell without CLAUDE_CONFIG_DIR, or with Claude Code's own default."""
    for folder in (None, Path.home() / ".claude"):
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder)) if folder else monkeypatch.delenv("CLAUDE_CONFIG_DIR")
        for command, name in itertools.product(("doctor", "upgrade"), ("mine", "works", "bare", "spoiled", "gone")):
            assert outcome(capsys, command, "--vault", str(machine.vault(name))) == "runs"


def test_an_option_without_its_value_is_the_commands_to_refuse(machine, monkeypatch, capsys):
    names_its_vault(monkeypatch, "ERUDITION_VAULT_PATH", machine.vault("mine"))
    assert outcome(capsys, "doctor", "--vault") == "runs"
    assert outcome(capsys, "doctor", "--vault=") == "runs"


# --- the folder that is opened --------------------------------------------------------------

_opened: list[str] | None = None


def _note_what_is_opened(event: str, args: tuple[object, ...]) -> None:
    if _opened is not None and event in ("open", "os.listdir", "os.scandir") and isinstance(args[0], (str, os.PathLike)):
        _opened.append(os.path.realpath(args[0]))


@pytest.fixture(scope="module")
def audited() -> None:
    sys.addaudithook(_note_what_is_opened)


def opened_by(run: Callable[[], object], *vaults: Path) -> set[str]:
    """What `run` opens in the vaults, vault-relative, whoever's code does it."""
    global _opened
    _opened = []
    try:
        run()
    finally:
        paths, _opened = _opened, None
    return {Path(path).relative_to(vault).as_posix() for path in paths for vault in vaults if Path(path).is_relative_to(vault)}


def by_option(patch: pytest.MonkeyPatch, place: Path) -> list[str]:
    return ["--vault", str(place)]


def by_the_folder_it_runs_in(patch: pytest.MonkeyPatch, place: Path) -> list[str]:
    patch.chdir(place)
    return []


def by_the_homes_config(patch: pytest.MonkeyPatch, place: Path) -> list[str]:
    names_its_vault(patch, "the home's config", place)
    return []


def by_another_home(patch: pytest.MonkeyPatch, place: Path) -> list[str]:
    config = Path.home().parent / "other/.config/erudition/erudition.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(f"vault_path = '{place}'\n", encoding="utf-8")
    return ["--home", str(Path.home().parent / "other")]


def by_the_environment(patch: pytest.MonkeyPatch, place: Path) -> list[str]:
    patch.setenv("ERUDITION_VAULT_PATH", str(place))
    return []


def by_a_config_in_the_working_folder(patch: pytest.MonkeyPatch, place: Path) -> list[str]:
    (Path.cwd() / "erudition.toml").write_text(f"vault_path = '{place}'\n", encoding="utf-8")
    return []


def by_the_answer(patch: pytest.MonkeyPatch, place: Path) -> list[str]:
    patch.setattr(sys, "stdin", io.StringIO(f"{place}\n"))
    return []


def pinned(argv: list[str]) -> int:
    """`upgrade` up to where it has read the vault's pin: no uv is found."""
    return upgrade.run(["--to", "1.2.3", *argv], upgrade.Host(which=lambda name: None))


def linted(argv: list[str]) -> int:
    """The personal account's lint, past the question that `run` asks first."""
    try:
        return lint._run_whole(argparse.Namespace(paths=[], scope=None, vault=argv[1] if argv else None))
    except access.AccessRefused as exc:
        print(f"Refused: {exc}.")
        return 1


COMMANDS: dict[str, Callable[[list[str]], int]] = {
    "doctor": doctor.run, "bootstrap": lambda argv: bootstrap.run(["--dry-run", *argv]), "upgrade": pinned,
    "lint": linted, "pending": pending.run,
    "digest --stats": lambda argv: digest.run(["--stats", *argv]),
}
WAYS = [(command, way) for command, ways in {
    "doctor": (by_option, by_the_folder_it_runs_in, by_the_homes_config, by_another_home),
    "bootstrap": (by_option, by_the_folder_it_runs_in, by_the_environment, by_the_homes_config, by_another_home, by_the_answer),
    "upgrade": (by_option, by_the_folder_it_runs_in, by_the_homes_config),
    "lint": (by_option, by_the_environment, by_the_homes_config, by_a_config_in_the_working_folder),
    "pending": (by_the_environment, by_the_homes_config, by_a_config_in_the_working_folder),
    "digest --stats": (by_the_environment, by_the_homes_config, by_a_config_in_the_working_folder),
}.items() for way in ways]
"""Every way in which a command that only the personal account runs comes to
a vault."""


def where_this_machines_vault_is_named(command: str) -> str:
    """Where it doesn't outrank what the command itself looks at."""
    return "ERUDITION_CONFIG" if command in ("doctor", "bootstrap", "upgrade") else "the home's config"


@pytest.mark.parametrize("command, way", WAYS, ids=lambda part: part if isinstance(part, str) else part.__name__)
def test_a_command_opens_only_a_vault_that_calls_the_account_personal(shell, monkeypatch, capsys, audited, command, way):
    """Started past the question that comes first, as when that one was
    answered for another folder: a prompt was answered since, or Windows
    opens another home for the text it was given. A link is as good as the
    folder it leads to."""
    link = Path.cwd().parent / "link"
    _link(link, shell.vault("mine"))
    for name, said in (("mine", None), ("a link to mine", None), ("works", "acme"), ("strange", "foreign"), ("bare", "foreign")):
        with monkeypatch.context() as patch:
            names_its_vault(patch, where_this_machines_vault_is_named(command), shell.vault("mine"))
            place, name = (link, "mine") if name == "a link to mine" else (shell.vault(name), name)
            argv = way(patch, place)
            opened = opened_by(partial(COMMANDS[command], argv), shell.vault(name))
        out = capsys.readouterr().out
        if said is None:
            assert opened - {access.LOCK_PATH}, out
        else:
            assert opened <= {access.LOCK_PATH} and (f"(this is {said})" in out or name == "bare" and out == NOBODY_SAYS), (opened, out)


def test_a_link_is_asked_once_as_the_folder_it_leads_to(shell, monkeypatch):
    """A path that has become one after it was followed isn't opened: it can
    lead elsewhere by then."""
    link = Path.cwd().parent / "link"
    _link(link, shell.vault("mine"))
    by_the_homes_config(monkeypatch, link)
    assert cli.named_vault(str(link)) == cli._vaults_doctor_finds(Path.home()) == [shell.vault("mine")]
    assert cli.why_not_opened(shell.vault("mine")) is None and cli.why_not_opened(link) == f"{link} is not a folder"


def at_each_look(run: Callable[[], object], act: Callable[[int], None]) -> int:
    """Runs `run`, with `act(n)` right before its nth call of the system: each
    of its looks at the disk is one. Returns how many there were. Python 3.11
    can't resolve a link that goes while it follows it: that ends the run too."""
    looks = 0

    def before(frame: object, event: str, called: object) -> None:
        nonlocal looks
        if event == "c_call" and getattr(called, "__module__", None) in ("posix", "nt", "_io", "io") \
                and called.__name__ not in ("fspath", "text_encoding", "_path_normpath", "_path_splitroot_ex"):
            act(looks)
            looks += 1

    sys.setprofile(before)
    try:
        run()
    except (SystemExit, OSError):
        pass
    finally:
        sys.setprofile(None)
    return looks


class Place:
    """A path in a config or an option, and what is there: a link to a vault,
    a vault itself (a copy of `works`), or nothing."""

    def __init__(self, path: Path, machine: Machine) -> None:
        self.path, self.machine, self.away = path, machine, path.with_name("away")
        for rel in ("System/machines.toml", access.LOCK_PATH):
            (self.away / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.away / rel).write_bytes((machine.vault("works") / rel).read_bytes())

    def holds(self, what: str | None) -> None:
        if self.path.is_symlink() or lint.is_junction(self.path):
            self.path.unlink()
        elif self.path.exists():
            self.path.rename(self.away)
        if what == "a folder":
            self.away.rename(self.path)
        elif what:
            _link(self.path, self.machine.vault(what))


def opened_while_exchanged(
    argv: list[str], place: Place, first: str | None, becomes: dict[int, str | None], *vaults: Path,
) -> tuple[int, set[str]]:
    """How often the command looked at the disk, and what it opened in the
    vaults besides their locks, when the place becomes this at those looks."""
    looks: list[int] = []
    place.holds(first)

    def act(look: int) -> None:
        if look in becomes:
            place.holds(becomes[look])

    opened = opened_by(lambda: looks.append(at_each_look(lambda: cli.main(argv), act)), *vaults)
    return looks[0], opened - {access.LOCK_PATH}


EXCHANGES = {
    "a link that leads elsewhere": ("mine", ["works"]), "a link made again": ("works", [None, "works"]),
    "a link that comes back elsewhere": ("mine", [None, "works"]), "a link made late": (None, ["works"]),
    "a folder made again": ("a folder", [None, "a folder"]), "a folder made late": (None, ["a folder"]),
    "a link that becomes a folder": ("mine", ["a folder"]), "a folder that is a link for a moment": ("a folder", ["mine", "a folder"]),
}
"""What is at the place first, and what it becomes in turn."""


@pytest.mark.parametrize("first, then", EXCHANGES.values(), ids=EXCHANGES)
@pytest.mark.parametrize("command, way", [
    ("doctor", by_another_home), ("bootstrap", by_the_answer), ("upgrade", by_the_homes_config), ("lint", by_option),
    ("lint --scope acme", by_option), ("pending", by_the_environment), ("digest --stats", by_a_config_in_the_working_folder)],
    ids=lambda part: part if isinstance(part, str) else part.__name__)
def test_no_vault_is_opened_that_was_not_asked_whenever_it_is_exchanged(shell, monkeypatch, capsys, audited, tmp_path, command, way, first, then):
    """`works` calls the account acme, and nothing of it but its lock may be
    opened. The place that the command is given is exchanged at each look it
    takes at the disk, in turn, and where it comes back, a few looks later.
    What this doesn't hold off: a vault that calls the account personal and is
    itself, not a link to it, replaced by another one after it was asked last."""
    monkeypatch.setitem(cli.RUNNERS, "upgrade", (__name__, "pinned"))
    names_its_vault(monkeypatch, where_this_machines_vault_is_named(command), shell.vault("mine"))
    place = Place(tmp_path / "place", shell)

    look, looks = 0, 20
    while look < looks:
        argv = [*command.split(), *way(monkeypatch, place.path), *(["--dry-run"] if command == "bootstrap" else [])]
        becomes = dict(zip((look, look + 6), then, strict=False))
        looks, opened = opened_while_exchanged(argv, place, first, becomes, shell.vault("works"), place.path)
        assert opened == set(), look
        look += 1
    assert look >= 20, "it looked at the disk less often than any of the commands does"


def test_an_accounts_lint_opens_the_vault_whose_lock_it_was_judged_by(shell, monkeypatch, capsys, audited, tmp_path):
    """acme's shell, and a vault in the environment that knows no acme."""
    place = Place(tmp_path / "place", shell)
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(place.path))
    look, looks = 0, 20
    while look < looks:
        looks, opened = opened_while_exchanged(["lint"], place, "works", {look: "strange"}, shell.vault("strange"))
        assert opened == set(), look
        look += 1
    assert "Lint is off" in capsys.readouterr().out, "none of them got as far as the vault"


def test_a_link_that_was_away_when_its_path_was_resolved_is_still_a_link(shell, monkeypatch, capsys, audited, tmp_path):
    """The path then stands for itself, and what it leads to can change
    between the look at the lock and the notes. Windows looks more than once
    before it takes a link for gone, so the link stays away for some looks."""
    place, by_the_link, load_lock = Place(tmp_path / "place", shell), [], access.load_lock

    def loaded(vault: Path) -> access.AccessTable | access.LockProblem:
        lock = load_lock(vault)
        if vault == place.path:
            by_the_link.append(vault)
            place.holds("strange")
        return lock

    monkeypatch.setattr(access, "load_lock", loaded)
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(place.path))
    look, looks = 0, 20
    while look < looks:
        looks, opened = opened_while_exchanged(["lint"], place, "works", {look: None, look + 6: "works"}, shell.vault("strange"))
        assert opened == set(), look
        look += 1
    assert by_the_link, "no path was resolved while the link was away"


@pytest.mark.skipif(sys.platform != "win32", reason="elsewhere the end is part of the name")
@pytest.mark.parametrize("command", ["doctor", "bootstrap --dry-run"])
@pytest.mark.parametrize("end", [" ", ".", ". ."])
def test_another_home_is_the_one_that_windows_opens(shell, monkeypatch, capsys, audited, command, end):
    """Windows drops spaces and dots at the end of a path."""
    names_its_vault(monkeypatch, "ERUDITION_VAULT_PATH", shell.vault("mine"))
    option, other = by_another_home(monkeypatch, shell.vault("works"))
    with pytest.raises(SystemExit):
        opened_by(lambda: cli.main([*command.split(), option, other + end]), shell.vault("works"))
    assert "(this is acme)" in capsys.readouterr().out


# --- a configured vault that can't be opened ------------------------------------------------


@pytest.fixture(params=["a number", "a list", "under a closed folder"])
def unusable(request, shell, tmp_path) -> Iterator[None]:
    """What the home's config names as its vault."""
    config, closed = Path.home() / ".config/erudition/erudition.toml", tmp_path / "closed"
    config.parent.mkdir(parents=True)
    texts = {"a number": "5", "a list": "['x']", "under a closed folder": f"'{closed / 'vault'}'"}
    config.write_text(f"vault_path = {texts[request.param]}\n", encoding="utf-8")
    (closed / "vault").mkdir(parents=True)
    if request.param == "under a closed folder":
        if sys.platform == "win32" or os.geteuid() == 0:
            pytest.skip("mode 000 closes a folder only for a non-root POSIX user")
        closed.chmod(0)
    yield
    closed.chmod(0o755)


@pytest.mark.parametrize("command", [
    "doctor", "bootstrap --yes", "upgrade", "pending", "digest --stats", "digest --backfill", "lint", "lint --scope acme"])
def test_a_configured_vault_that_cant_be_opened_is_told_in_a_line(unusable, monkeypatch, capsys, command):
    monkeypatch.setitem(cli.RUNNERS, "upgrade", (__name__, "pinned"))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    with pytest.raises(SystemExit) as end:
        cli.main(command.split())
    said = "".join(capsys.readouterr())
    assert end.value.code in (1, 2) and said.startswith(("❌ vault: ", "❌ upgrade: ", "⚠️ ")) and said.count("\n") == 1, said


@pytest.mark.parametrize("command", ["doctor", "bootstrap", "upgrade", "pending", "digest --stats", "lint"])
def test_a_configured_vault_that_cant_be_opened_makes_nobody_personal(unusable, capsys, command):
    with pytest.raises(SystemExit) as end:
        cli.main(command.split())
    out, err = capsys.readouterr()
    assert (end.value.code, err) == (1, "") and out.startswith("Refused: ") and out.count("\n") == 1


def test_a_config_whose_vault_cant_be_opened_can_be_mended(unusable, machine, capsys):
    for command, (name, said) in itertools.product(("bootstrap", "doctor", "upgrade"), (("mine", "runs"), ("works", "acme"))):
        assert outcome(capsys, command, "--vault", str(machine.vault(name))) == said


def hook(capsys, name: str, **given: object) -> tuple[int, str, str]:
    code = hooks.run_hook_cli(["hook", name], stdin_text=json.dumps(given))
    return code, *capsys.readouterr()


def test_hooks_carry_on_where_the_configured_vault_cant_be_opened(unusable, monkeypatch, capsys):
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    for name in ("session-start", "stop"):
        code, out, err = hook(capsys, name)
        assert code == 0 and {*json.loads(out)} <= {"systemMessage"} and f"erudition hook {name} failed: " in err, (out, err)


def test_git_guard_refuses_an_account_where_the_configured_vault_cant_be_opened(unusable, monkeypatch, capsys):
    """Nothing says which repos it may write to, so it can't judge."""
    asked = {"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": str(Path.cwd())}
    code, _, err = hook(capsys, "git-guard", **asked)
    assert code == 2 and "BLOCKED: " in err, err
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    assert hook(capsys, "git-guard", **asked)[0] == 0
