"""Regressions from the v7 bug sweep (`main...v7/build`): grant suggestions
on a 0.6.x manifest, a deny-only target, an offer that can't be written, and
approve's exits after suggestions were written."""

from __future__ import annotations

import pytest
from test_suggest import ALPHA_GRANT, MANIFEST, Answers, grant, make, zone_notes
from test_suggest import terminal as terminal  # noqa: F401

from erudition import access, access_cli, suggest
from erudition.manifest import load_manifest

SCOPES_V5 = """\
[notes]
interface = "System/note-interface.toml"

[hosts.testbox]
projects_root = '{code}'

[scopes]
shared = ["Shared/Alpha"]

[scopes.acme]
notes = ["01-Projects/Acme"]
config_dir = "~/.claude-acme/.claude"
"""


def test_approve_on_a_0_6_x_manifest_approves_nothing_and_says_why(tmp_path, monkeypatch, terminal):  # noqa: F811
    world = make(tmp_path, monkeypatch, SCOPES_V5, {"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]]\n"})
    manifest = world.vault / "System/machines.toml"
    before = manifest.read_bytes()
    answers = Answers("y", "y")

    with pytest.raises(access_cli.AccessCliError) as excinfo:
        access_cli.approve(world.vault, ask=answers)

    assert str(excinfo.value) == (
        f"Nothing approved: {manifest}: [scopes] is the 0.6.x format, which erudition 0.12 no longer reads. "
        "Install erudition-mcp==0.11.0, run its access migrate command, then upgrade."
    )
    assert answers.prompts == []
    assert manifest.read_bytes() == before and not (world.vault / access.LOCK_PATH).exists()


def test_a_target_denied_to_a_reader_of_its_zone_is_reported_not_offered(tmp_path, monkeypatch):
    manifest = MANIFEST.replace(
        ALPHA_GRANT + "]\n", ALPHA_GRANT + '  {{ zone = "shared/beta", allow = ["read"] }},\n]\n'
        'deny = ["Shared/Beta/One.md"]\n')
    world = make(tmp_path, monkeypatch, manifest, {"Shared/Alpha/Alpha.md": "# Alpha\n\n[[One]] [[Two]]\n"})
    found = suggest.find(world.vault, load_manifest(world.vault).access, ["shared/alpha"])

    assert found.zone_offers == ()
    assert found.kinds() == {"Shared/Beta/One.md": suggest.DENIED}
    assert [r.line() for r in found.reports] == [
        "Shared/Beta/One.md: denied by an account's deny list: grant by hand (linked from Shared/Alpha/Alpha.md)"]


def test_a_denied_target_in_a_zone_the_reader_lacks_is_still_offered(tmp_path, monkeypatch):
    manifest = MANIFEST.replace(ALPHA_GRANT + "]\n", ALPHA_GRANT + ']\ndeny = ["Shared/Beta/One.md"]\n')
    world = make(tmp_path, monkeypatch, manifest, {"Shared/Alpha/Alpha.md": "# Alpha\n\n[[One]] [[Two]]\n"})
    found = suggest.find(world.vault, load_manifest(world.vault).access, ["shared/alpha"])

    assert [(o.zone, o.readers) for o in found.zone_offers] == [("shared/beta", ("acme",))]


ZED_ARRAY_OF_TABLES = MANIFEST.replace(
    '[accounts.zed]\nconfig_dir = "~/.claude-zed/.claude"\ngrants = [\n'
    '  {{ zone = "professional/zed", allow = ["read", "write", "log"] }},\n]\n',
    '[accounts.zed]\nconfig_dir = "~/.claude-zed/.claude"\n\n'
    '[[accounts.zed.grants]]\nzone = "professional/zed"\nallow = ["read", "write", "log"]\n\n'
    '[[accounts.zed.grants]]\nzone = "shared/alpha"\nallow = ["read"]\n')


def test_an_offer_that_cant_be_written_is_reported_and_the_rest_go_on(tmp_path, monkeypatch, terminal, capsys):  # noqa: F811
    assert ZED_ARRAY_OF_TABLES != MANIFEST
    world = make(tmp_path, monkeypatch, ZED_ARRAY_OF_TABLES,
                 {"Shared/Alpha/Alpha.md": "# Alpha\n\n[[One]] [[Linked]]\n"})

    out = access_cli.zone_grant(world.vault, "acme", "shared/alpha", "read", ask=Answers("y", "y"))

    printed = capsys.readouterr().out
    assert "not applied: [accounts.zed] isn't one plain table" in printed
    assert out.splitlines()[-1] == "Granted read on shared/alpha to acme. Run `erudition access approve` to apply it."
    assert "Notes/Linked.md" in zone_notes(world, "shared/alpha")
    assert grant(world, "acme", "shared/beta") is None


def test_end_of_input_at_the_final_confirm_says_the_manifest_was_updated(tmp_path, monkeypatch, terminal):  # noqa: F811
    world = make(tmp_path, monkeypatch, files={"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]]\n"})
    answers = iter(["y"])

    def ask(_prompt: str) -> str:
        try:
            return next(answers)
        except StopIteration:
            raise EOFError from None

    with pytest.raises(access_cli.AccessCliError) as caught:
        access_cli.approve(world.vault, ask=ask)

    assert "Manifest updated with 1 suggestion(s); the lock was not written." in str(caught.value)
    assert caught.value.code == 2
    assert "Notes/Linked.md" in zone_notes(world, "shared/alpha")
    assert not (world.vault / access.LOCK_PATH).exists()
