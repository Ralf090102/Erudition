"""Who counts as the personal account for the commands only it may run (v21/22).

One Claude config folder can be the personal one in a vault and a work
account's in another. It is personal for a command only when every vault
concerned says so: this machine's own, and the one the command would read.
The vaults and the home are built here; the commands themselves are stood in
for by `ran`, except `digest`, which asks for `--stats` alone."""

from __future__ import annotations

import dataclasses
import itertools
import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from erudition import access, cli, verdicts
from erudition.access import write_lock
from erudition.manifest import load_manifest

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


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Machine:
    machine = Machine(tmp_path_factory.mktemp("accounts").resolve())
    assert "pytest-of" in str(machine.root)
    other = machine.root / "claude-other"
    machine.shell.mkdir()
    with pytest.MonkeyPatch.context() as patch:
        patch.delenv("CLAUDE_CONFIG_DIR", raising=False)
        for name, personal, acme in (("mine", machine.shell, other), ("works", None, machine.shell), ("strange", None, other),
                                     ("spoiled", machine.shell, other), ("bare", machine.shell, other)):
            system = machine.vault(name) / "System"
            system.mkdir(parents=True)
            (system / "machines.toml").write_text(MANIFEST.format(
                personal=f"config_dir = '{personal}'" if personal else "", acme=acme), encoding="utf-8")
            write_lock(machine.vault(name), load_manifest(machine.vault(name)).access)
    (machine.vault("bare") / access.LOCK_PATH).unlink()
    (machine.vault("spoiled") / access.LOCK_PATH).write_text("not = [toml\n", encoding="utf-8")
    return machine


@pytest.fixture
def machine(built, tmp_path, monkeypatch) -> Machine:
    """The shell in an empty folder and an empty home, with no vault configured."""
    for name in [*os.environ]:
        if name.startswith(("ERUDITION_", "CLAUDE_")) or name == "ERU_AUTOMATION":
            monkeypatch.delenv(name)
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    (tmp_path / "here").mkdir()
    monkeypatch.chdir(tmp_path / "here")
    assert "pytest-of" in str(Path.home())
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(built.shell))
    for command in ("bootstrap", "doctor", "pending", "upgrade"):
        monkeypatch.setitem(cli.RUNNERS, command, (__name__, "ran"))
    monkeypatch.setattr(verdicts, "stats", lambda vault, days: "the stats")
    return built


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
    """"runs", or the account that the refusal says this is."""
    capsys.readouterr()
    with pytest.raises(SystemExit) as end:
        cli.main([*command.split(), *options])
    out = capsys.readouterr().out
    if end.value.code == RAN or (command == "digest --stats" and end.value.code == 0 and out == "the stats\n"):
        return "runs"
    refused = f"Refused: only the personal account can run erudition {command} (this is "
    assert end.value.code == 1 and out.startswith(refused), out
    return out.removeprefix(refused).removesuffix(").\n")


SAID = {
    ("mine", "mine"): "runs", ("mine", "works"): "acme", ("mine", "strange"): "foreign", ("mine", "bare"): "foreign",
    ("mine", "spoiled"): "foreign", ("mine", "gone"): "foreign", ("mine", None): "runs",
    ("works", "mine"): "acme", ("works", "works"): "acme", ("works", "strange"): "acme", ("works", None): "acme",
    ("strange", "mine"): "foreign", ("strange", "works"): "foreign", ("bare", "mine"): "foreign", ("spoiled", "mine"): "foreign",
    ("spoiled", None): "foreign", ("gone", "mine"): "runs", ("gone", "works"): "acme", ("gone", None): "foreign",
    (None, "mine"): "runs", (None, "works"): "acme", (None, "spoiled"): "foreign", (None, None): "foreign",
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
                assert outcome(capsys, command) == said
        assert outcome(capsys, command) == "foreign"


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
    assert outcome(capsys, command) == "foreign"
    for own, said in (("works", "acme"), ("mine", "runs")):
        names_its_vault(monkeypatch, "the home's config", machine.vault(own))
        assert outcome(capsys, command) == said
    for named, said in (("works", "acme"), ("spoiled", "foreign")):
        (Path.cwd() / "erudition.toml").write_text(f"vault_path = '{machine.vault(named)}'\n", encoding="utf-8")
        assert outcome(capsys, command) == (said if reads_it else "runs")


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
    for options in (["--home", str(tmp_path / "other")], [f"--home={tmp_path / 'other'}"]):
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
