"""Grant suggestions (v7 ticket 04): the link scan of granted shared notes, the
two suggestion kinds, and where they are offered (approve, `zone grant`,
`access suggest`, `access show`)."""

from __future__ import annotations

import hashlib
import os
import sys
import tomllib
from pathlib import Path

import pytest
from access_world import World, cli, env

from erudition import access, access_cli, suggest
from erudition.manifest import load_manifest

HOST = "testbox"
ALPHA_GRANT = '  {{ zone = "shared/alpha", allow = ["read", "write"] }},\n'
ZED_GRANTS = '  {{ zone = "professional/zed", allow = ["read", "write", "log"] }},\n'

MANIFEST = """\
[notes]
interface = "System/note-interface.toml"

[hosts.testbox]
projects_root = '{code}'

[automation]
deny_terms = ["Exampleco"]

[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme/.claude"
grants = [
  {{ zone = "professional/acme", allow = ["read", "write", "log"] }},
  {{ zone = "shared/alpha", allow = ["read", "write"] }},
]

[accounts.zed]
config_dir = "~/.claude-zed/.claude"
grants = [
  {{ zone = "professional/zed", allow = ["read", "write", "log"] }},
]

[zones."professional/acme"]
notes = ["01-Projects/Acme"]

[zones."professional/zed"]
notes = ["01-Projects/Zed"]

[zones."shared/alpha"]
notes = ["Shared/Alpha"]

[zones."shared/beta"]
notes = ["Shared/Beta"]
"""

INTERFACE = """\
[folders]
projects = "01-Projects"
daily = "Daily/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"
"""

FILES = {
    "System/note-interface.toml": INTERFACE,
    "Templates/Daily.md": "---\ntype: daily\n---\n\n## Log\n",
    "Shared/Alpha/Alpha.md": "# Alpha\n\nShared notes.\n",
    "Shared/Alpha/Other.md": "# Other\n",
    "Shared/Beta/One.md": "# One\n",
    "Shared/Beta/Two.md": "# Two\n",
    "Notes/Linked.md": "# Linked\n\nA personal note.\n",
    "Notes/Second.md": "# Second\n",
    "Notes/pic.png": "not really a png",
    "01-Projects/Acme/Acme.md": "---\ntype: project\n---\n\n# Acme\n",
    "01-Projects/Zed/Zed.md": "---\ntype: project\n---\n\n# Zed\n",
    "02-Areas/Gardening/Gardening.md": "---\ntype: area\n---\n\n# Gardening\n",
    "A/Dup.md": "# Dup\n",
    "B/Dup.md": "# Dup\n",
    ".obsidian/workspace.md": "hidden\n",
}


def build(tmp: Path, manifest: str = MANIFEST, files: dict[str, str] | None = None) -> World:
    world = World(tmp / "vault", tmp / "home", tmp / "Code")
    world.home.mkdir(parents=True)
    world.code.mkdir(parents=True)
    for rel, text in {**FILES, **(files or {})}.items():
        path = world.vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    world.manifest.parent.mkdir(parents=True, exist_ok=True)
    world.manifest.write_text(manifest.format(code=world.code.as_posix()), encoding="utf-8")
    return world


def link_from_alpha(world: World, body: str) -> None:
    (world.vault / "Shared/Alpha/Alpha.md").write_text(f"# Alpha\n\n{body}\n", encoding="utf-8")


def kinds(world: World, zone: str = "shared/alpha") -> dict[str, str]:
    table = load_manifest(world.vault).access
    return suggest.find(world.vault, table, [zone]).kinds()


@pytest.fixture
def world(tmp_path):
    return build(tmp_path)


def test_a_wiki_link_to_a_personal_note_is_a_personal_suggestion(world):
    link_from_alpha(world, "See [[Linked]].")
    assert kinds(world) == {"Notes/Linked.md": "personal"}


def test_a_note_whose_ending_is_in_capitals_is_searched_for_links_too(world):
    (world.vault / "Shared/Alpha/UP.MD").write_text("# Up\n\nSee [[Second]].\n", encoding="utf-8")
    assert kinds(world) == {"Notes/Second.md": "personal"}


@pytest.mark.parametrize(("body", "target"), [
    ("[[Linked]]", "Notes/Linked.md"),
    ("[[Linked|the linked note]]", "Notes/Linked.md"),
    ("[[Linked#A heading]]", "Notes/Linked.md"),
    ("[[Linked#^block1]]", "Notes/Linked.md"),
    ("![[Linked]]", "Notes/Linked.md"),
    ("![[pic.png]]", "Notes/pic.png"),
    ("[[Notes/Linked]]", "Notes/Linked.md"),
    ("x\naliases: [[Linked]]\n---\ny", "Notes/Linked.md"),
], ids=["wiki", "alias", "heading", "block", "md-embed", "png-embed", "path", "body-aliases-line"])
def test_counted_link_forms(world, body, target):
    link_from_alpha(world, f"See {body} here.")
    assert kinds(world) == {target: "personal"}


def test_a_frontmatter_property_link_counts(world):
    (world.vault / "Shared/Alpha/Alpha.md").write_text(
        '---\nrelated: "[[Linked]]"\n---\n\n# Alpha\n', encoding="utf-8")
    assert kinds(world) == {"Notes/Linked.md": "personal"}
    for text in ('---\ntype: note\nrelated: "[[Linked]]"\n---\n', "---\nSee [[Linked]], no closing line\n"):
        (world.vault / "Shared/Alpha/Alpha.md").write_text(text, encoding="utf-8")
        assert kinds(world) == {"Notes/Linked.md": "personal"}


@pytest.mark.parametrize("body", [
    "```\n[[Linked]]\n```",
    "Inline `[[Linked]]` code.",
    "A [markdown link](../../Notes/Linked.md).",
    "An image ![shot](../../Notes/pic.png).",
    "A URL https://example.com/Notes/Linked and [[https://example.com/Linked]].",
], ids=["fenced", "inline-code", "md-link", "md-image", "url"])
def test_not_counted_forms(world, body):
    link_from_alpha(world, body)
    assert kinds(world) == {}


def test_frontmatter_aliases_are_not_links(world):
    (world.vault / "Shared/Alpha/Alpha.md").write_text(
        "---\naliases:\n  - \"[[Linked]]\"\n---\n\n# Alpha\n", encoding="utf-8")
    assert kinds(world) == {}
    for text in ('---\naliases: ["[[Linked]]"]\n---\n', '---\naliases:\n  - Other\n  - "[[Linked]]"\n---\n'):
        (world.vault / "Shared/Alpha/Alpha.md").write_text(text, encoding="utf-8")
        assert kinds(world) == {}


def test_unresolved_targets_are_listed_once_including_dot_folders(world):
    link_from_alpha(world, "[[Nowhere]] [[Nowhere]] [[.obsidian/workspace]] [[.erudition/x]]")
    found = suggest.find(world.vault, load_manifest(world.vault).access, ["shared/alpha"])
    assert found.kinds() == {".erudition/x": "unresolved", ".obsidian/workspace": "unresolved", "Nowhere": "unresolved"}
    assert [r.line() for r in found.reports if r.target == "Nowhere"] == [
        "Nowhere: unresolved (linked from Shared/Alpha/Alpha.md)"]
    assert found.offers() == []


def test_an_ambiguous_basename_is_never_offered(world):
    link_from_alpha(world, "[[Dup]]")
    found = suggest.find(world.vault, load_manifest(world.vault).access, ["shared/alpha"])
    assert found.kinds() == {"Dup": "ambiguous"} and found.offers() == []
    assert found.reports[0].line() == "Dup: ambiguous: grant by hand (linked from Shared/Alpha/Alpha.md)"


def test_a_hard_denied_target_is_never_grantable(world):
    target = "System/" + "machines" + ".toml"
    link_from_alpha(world, f"[[{target}]]")
    found = suggest.find(world.vault, load_manifest(world.vault).access, ["shared/alpha"])
    assert found.kinds() == {target: "never grantable"} and found.offers() == []


def test_a_professional_target_is_another_orgs_zone(world):
    link_from_alpha(world, "[[Zed]]")
    found = suggest.find(world.vault, load_manifest(world.vault).access, ["shared/alpha"])
    assert found.kinds() == {"01-Projects/Zed/Zed.md": "another org's zone"} and found.offers() == []
    assert found.reports[0].line() == (
        "01-Projects/Zed/Zed.md: another org's zone: grant by hand (linked from Shared/Alpha/Alpha.md)")


def test_own_zone_and_reachable_targets_are_skipped(world):
    link_from_alpha(world, "[[Other]] [[Acme]]")
    assert kinds(world) == {}
    grants = '  { zone = "shared/alpha", allow = ["read", "write"] },\n]\n'
    text = world.manifest.read_text(encoding="utf-8")
    world.manifest.write_text(text.replace(grants, grants + 'deny = ["Shared/Alpha/Other.md"]\n'), encoding="utf-8")
    assert load_manifest(world.vault).access.accounts["acme"].deny == ("Shared/Alpha/Other.md",)
    assert kinds(world) == {}


# The commands, run in process as the personal account.


class Answers:
    """A fake `input`: answers in order, then "n"; records every prompt."""

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.prompts: list[str] = []

    def __call__(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.answers.pop(0) if self.answers else "n"


def as_personal(world: World, monkeypatch) -> World:
    for key, value in env(world).items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    return world


@pytest.fixture
def terminal(monkeypatch):
    monkeypatch.setattr(access_cli.sys.stdin, "isatty", lambda: True, raising=False)


def make(tmp_path, monkeypatch, manifest: str = MANIFEST, files: dict[str, str] | None = None) -> World:
    return as_personal(build(tmp_path, manifest, files), monkeypatch)


def zone_notes(world: World, zone: str) -> list[str]:
    return list(load_manifest(world.vault).access.zones[zone].notes)


def grant(world: World, account: str, zone: str) -> tuple[str, ...] | None:
    spec = load_manifest(world.vault).access.accounts[account]
    return next((g.allow for g in spec.grants if g.zone == zone), None)


def lock_of(world: World) -> tuple[bytes, str]:
    path = world.vault / access.LOCK_PATH
    loaded = access.load_lock(world.vault)
    assert isinstance(loaded, access.AccessTable)
    return access.canonical(loaded), tomllib.loads(path.read_text(encoding="utf-8"))["sha256"]


def test_accepting_a_personal_target_adds_it_to_the_zone(tmp_path, monkeypatch, terminal):
    world = make(tmp_path, monkeypatch, files={"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]]\n"})
    answers = Answers("y")
    out = access_cli.suggest_zone(world.vault, "shared/alpha", ask=answers)
    assert zone_notes(world, "shared/alpha") == ["Shared/Alpha", "Notes/Linked.md"]
    assert len(answers.prompts) == 1
    prompt = answers.prompts[0]
    assert "⚠ widens into personal" in prompt and "acme (read,write)" in prompt
    assert "access export shared/alpha will carry this file" in prompt and "Shared/Alpha/Alpha.md" in prompt
    assert "Run `erudition access approve` to apply it." in out


@pytest.mark.parametrize(("second", "joined"), [("y", True), ("n", False)])
def test_a_personal_target_with_a_scan_hit_asks_again(tmp_path, monkeypatch, terminal, second, joined):
    world = make(tmp_path, monkeypatch, files={
        "Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]]\n",
        "Notes/Linked.md": "# Linked\n\nNotes from the Gardening plan.\n",
    })
    answers = Answers("y", second)
    access_cli.suggest_zone(world.vault, "shared/alpha", ask=answers)
    assert len(answers.prompts) == 2 and "1 hit(s) in Notes/Linked.md" in answers.prompts[1]
    assert ("Notes/Linked.md" in zone_notes(world, "shared/alpha")) is joined


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a folder its own user can't list")
def test_a_personal_target_asks_again_when_the_projects_names_cant_be_read(tmp_path, monkeypatch, terminal):
    world = make(tmp_path, monkeypatch, files={"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]]\n", "01-Projects/Garden/Garden.md": "# Garden\n"})
    answers = Answers("y", "n")
    try:
        (world.vault / "01-Projects").chmod(0o111)
        access_cli.suggest_zone(world.vault, "shared/alpha", ask=answers)
    finally:
        (world.vault / "01-Projects").chmod(0o700)
    assert len(answers.prompts) == 2 and "1 file(s) not scanned in Notes/Linked.md" in answers.prompts[1]
    assert "Notes/Linked.md" not in zone_notes(world, "shared/alpha")


def test_two_targets_in_one_shared_zone_are_one_prompt_unioned_with_a_log_grant(tmp_path, monkeypatch, terminal):
    manifest = MANIFEST.replace(ALPHA_GRANT, ALPHA_GRANT + '  {{ zone = "shared/beta", allow = ["log"] }},\n')
    world = make(tmp_path, monkeypatch, manifest, {"Shared/Alpha/Alpha.md": "# Alpha\n\n[[One]] and [[Two]]\n"})
    answers = Answers("y")
    access_cli.suggest_zone(world.vault, "shared/alpha", ask=answers)
    assert len(answers.prompts) == 1
    assert "shared/beta (2 file(s))" in answers.prompts[0] and "Grant read on shared/beta to acme?" in answers.prompts[0]
    assert "\n  linked from Shared/Alpha/Alpha.md\n" in answers.prompts[0]
    assert grant(world, "acme", "shared/beta") == ("read", "log")


def test_a_target_one_reader_can_read_is_offered_to_the_other_only(tmp_path, monkeypatch, terminal):
    manifest = MANIFEST.replace(ALPHA_GRANT, ALPHA_GRANT + '  {{ zone = "shared/beta", allow = ["read"] }},\n')
    manifest = manifest.replace(ZED_GRANTS, ZED_GRANTS + '  {{ zone = "shared/alpha", allow = ["read"] }},\n')
    world = make(tmp_path, monkeypatch, manifest, {"Shared/Alpha/Alpha.md": "# Alpha\n\n[[One]]\n"})
    answers = Answers("y")
    access_cli.suggest_zone(world.vault, "shared/alpha", ask=answers)
    assert "Grant read on shared/beta to zed?" in answers.prompts[0]
    assert grant(world, "zed", "shared/beta") == ("read",) and grant(world, "acme", "shared/beta") == ("read",)


def test_a_log_only_account_is_no_reader_and_gains_no_offer(tmp_path, monkeypatch, terminal):
    manifest = MANIFEST.replace(ZED_GRANTS, ZED_GRANTS + '  {{ zone = "shared/alpha", allow = ["log"] }},\n')
    world = make(tmp_path, monkeypatch, manifest, {"Shared/Alpha/Alpha.md": "# Alpha\n\n[[One]]\n"})
    table = load_manifest(world.vault).access
    assert suggest.readers(table, "shared/alpha") == ("acme",)
    answers = Answers("y")
    access_cli.suggest_zone(world.vault, "shared/alpha", ask=answers)
    assert [p.splitlines()[-1] for p in answers.prompts] == ["Grant read on shared/beta to acme? [y/N] "]
    assert grant(world, "zed", "shared/beta") is None and grant(world, "acme", "shared/beta") == ("read",)


def test_end_of_input_at_an_offer_accepts_nothing(tmp_path, monkeypatch, terminal, capsys):
    world = make(tmp_path, monkeypatch, files={"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]] [[One]]\n"})
    before = world.manifest.read_bytes()
    prompts = []

    def eof(prompt: str) -> str:
        prompts.append(prompt)
        raise EOFError

    assert access_cli.suggest_zone(world.vault, "shared/alpha", ask=eof) == "No suggestion accepted; nothing changed."
    assert len(prompts) == 1
    out = capsys.readouterr().out
    assert "Suggestions (not applied, needs an interactive run):" in out and "Notes/Linked.md" in out
    assert world.manifest.read_bytes() == before


def test_a_denied_target_is_not_reachable_so_it_is_reported(tmp_path, monkeypatch):
    manifest = MANIFEST.replace(
        ALPHA_GRANT + "]\n", ALPHA_GRANT + '  {{ zone = "shared/beta", allow = ["read"] }},\n]\n'
        'deny = ["Shared/Beta/One.md"]\n')
    world = make(tmp_path, monkeypatch, manifest, {"Shared/Alpha/Alpha.md": "# Alpha\n\n[[One]] [[Two]]\n"})
    table = load_manifest(world.vault).access
    assert table.accounts["acme"].deny == ("Shared/Beta/One.md",)
    found = suggest.find(world.vault, table, ["shared/alpha"])
    assert found.zone_offers == ()
    assert found.kinds() == {"Shared/Beta/One.md": suggest.DENIED}


def test_approve_with_an_unchanged_table_offers_nothing(tmp_path, monkeypatch, terminal):
    world = make(tmp_path, monkeypatch, files={"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]]\n"})
    access_cli.approve(world.vault, yes=True)
    answers = Answers()
    assert "already approved" in access_cli.approve(world.vault, ask=answers)
    assert answers.prompts == []


def test_approve_offers_only_the_zone_a_new_read_grant_reaches(tmp_path, monkeypatch, terminal):
    world = make(tmp_path, monkeypatch, files={
        "Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]]\n",
        "Shared/Beta/One.md": "# One\n\n[[Second]]\n",
    })
    access_cli.approve(world.vault, yes=True)
    text = world.manifest.read_text(encoding="utf-8")
    world.manifest.write_text(text.replace(ALPHA_GRANT.replace("{{", "{").replace("}}", "}"), ALPHA_GRANT.replace(
        "{{", "{").replace("}}", "}") + '  { zone = "shared/beta", allow = ["read"] },\n'), encoding="utf-8")
    answers = Answers()
    with pytest.raises(access_cli.AccessCliError):
        access_cli.approve(world.vault, ask=answers)
    offers = answers.prompts[:-1]
    assert len(offers) == 1 and "Notes/Second.md" in offers[0] and "Notes/Linked.md" not in offers[0]
    assert answers.prompts[-1].startswith("Approve these changes?")


def test_approve_offers_the_links_of_notes_newly_added_to_a_zone(tmp_path, monkeypatch, terminal):
    world = make(tmp_path, monkeypatch, files={"Extra/Plan.md": "# Plan\n\n[[Second]]\n"})
    access_cli.approve(world.vault, yes=True)
    text = world.manifest.read_text(encoding="utf-8")
    world.manifest.write_text(text.replace('notes = ["Shared/Alpha"]', 'notes = ["Shared/Alpha", "Extra"]'),
                              encoding="utf-8")
    answers = Answers()
    with pytest.raises(access_cli.AccessCliError):
        access_cli.approve(world.vault, ask=answers)
    assert len(answers.prompts) == 2 and "Add Notes/Second.md to shared/alpha?" in answers.prompts[0]


def test_an_offer_an_earlier_accept_made_moot_is_skipped(tmp_path, monkeypatch, terminal):
    manifest = MANIFEST.replace(ALPHA_GRANT, ALPHA_GRANT + '  {{ zone = "shared/beta", allow = ["read"] }},\n')
    world = make(tmp_path, monkeypatch, manifest, {
        "Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]]\n",
        "Shared/Beta/One.md": "# One\n\n[[Linked]]\n",
    })
    answers = Answers("y", "n")
    with pytest.raises(access_cli.AccessCliError):
        access_cli.approve(world.vault, ask=answers)
    assert len(answers.prompts) == 2 and "Add Notes/Linked.md to shared/alpha?" in answers.prompts[0]
    assert answers.prompts[1].startswith("Approve these changes?")


def test_approve_after_a_new_log_only_grant_offers_nothing(tmp_path, monkeypatch, terminal):
    world = make(tmp_path, monkeypatch, files={"Shared/Beta/One.md": "# One\n\n[[Second]]\n"})
    access_cli.approve(world.vault, yes=True)
    text = world.manifest.read_text(encoding="utf-8")
    world.manifest.write_text(text.replace(ZED_GRANTS.replace("{{", "{").replace("}}", "}"), ZED_GRANTS.replace(
        "{{", "{").replace("}}", "}") + '  { zone = "shared/beta", allow = ["log"] },\n'), encoding="utf-8")
    answers = Answers("y")
    access_cli.approve(world.vault, ask=answers)
    assert [p for p in answers.prompts if not p.startswith("Approve these changes?")] == []


def test_approve_yes_lists_the_suggestions_and_applies_none(tmp_path, monkeypatch, capsys):
    world = make(tmp_path, monkeypatch, files={"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]] [[One]]\n"})
    before = world.manifest.read_bytes()
    access_cli.approve(world.vault, yes=True)
    out = capsys.readouterr().out
    assert "Suggestions (not applied, needs an interactive run):" in out
    assert "  read on shared/beta for acme" in out and "  ⚠ widens into personal: Notes/Linked.md" in out
    assert world.manifest.read_bytes() == before
    assert lock_of(world)[0] == access.canonical(load_manifest(world.vault).access)


def test_declining_the_confirm_after_accepting_keeps_the_manifest_and_writes_no_lock(tmp_path, monkeypatch, terminal,
                                                                                     capsys):
    world = make(tmp_path, monkeypatch, files={"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]]\n"})
    with pytest.raises(access_cli.AccessCliError) as caught:
        access_cli.approve(world.vault, ask=Answers("y", "n"))
    assert str(caught.value) == ("Manifest updated with 1 suggestion(s); the lock was not written. "
                                 "Run `erudition access approve` again to apply it.")
    assert caught.value.code == 1
    assert "Diff with the accepted suggestions:" in capsys.readouterr().out
    assert "Notes/Linked.md" in zone_notes(world, "shared/alpha")
    assert not (world.vault / access.LOCK_PATH).exists()


def test_declining_every_suggestion_approves_what_yes_approves(tmp_path, monkeypatch, terminal):
    files = {"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]] [[One]]\n"}
    world = make(tmp_path, monkeypatch, files=files)
    answers = Answers("n", "n", "y")
    access_cli.approve(world.vault, ask=answers)
    assert len(answers.prompts) == 3
    declined = lock_of(world)
    (world.vault / access.LOCK_PATH).unlink()
    access_cli.approve(world.vault, yes=True)
    assert lock_of(world) == declined
    assert declined[1] == hashlib.sha256(declined[0]).hexdigest()


def test_zone_grant_offers_after_writing_the_grant(tmp_path, monkeypatch, terminal):
    world = make(tmp_path, monkeypatch, files={"Shared/Alpha/Alpha.md": "# Alpha\n\n[[One]]\n"})
    seen = []

    def ask(prompt: str) -> str:
        seen.append((prompt, grant(world, "zed", "shared/alpha")))
        return "y"

    out = access_cli.zone_grant(world.vault, "zed", "shared/alpha", "read", ask=ask)
    assert [(p.splitlines()[-1], g) for p, g in seen] == [
        ("Grant read on shared/beta to acme, zed? [y/N] ", ("read",))]
    assert grant(world, "zed", "shared/beta") == ("read",)
    assert out.splitlines()[-1] == "Granted read on shared/alpha to zed. Run `erudition access approve` to apply it."


def test_zone_grant_without_read_offers_nothing(tmp_path, monkeypatch, terminal, capsys):
    world = make(tmp_path, monkeypatch, files={"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]] [[One]] [[Nowhere]]\n"})
    answers = Answers("y")
    out = access_cli.zone_grant(world.vault, "acme", "shared/alpha", "log", ask=answers)
    assert answers.prompts == []
    assert out == "Granted log on shared/alpha to acme. Run `erudition access approve` to apply it."
    printed = capsys.readouterr().out
    assert "Suggestions" not in printed and "Links not offered" not in printed
    assert zone_notes(world, "shared/alpha") == ["Shared/Alpha"]


def test_an_accepted_suggestion_reaches_the_lock_and_the_second_diff(tmp_path, monkeypatch, terminal, capsys):
    world = make(tmp_path, monkeypatch, MANIFEST.replace(ALPHA_GRANT, ""),
                 {"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]]\n"})
    access_cli.approve(world.vault, yes=True)
    text = world.manifest.read_text(encoding="utf-8")
    world.manifest.write_text(text.replace("grants = [\n", 'grants = [\n  { zone = "shared/alpha", allow = ["read"] },\n',
                                           1), encoding="utf-8")
    capsys.readouterr()
    access_cli.approve(world.vault, ask=Answers("y", "y"))
    out = capsys.readouterr().out
    second = out[out.index("Diff with the accepted suggestions:"):]
    assert "~ notes shared/alpha Shared/Alpha -> Notes/Linked.md,Shared/Alpha" in second
    assert "+ grant acme shared/alpha read" in second
    locked = access.load_lock(world.vault)
    assert isinstance(locked, access.AccessTable)
    assert locked.zones["shared/alpha"].notes == ("Shared/Alpha", "Notes/Linked.md")
    assert locked.accounts["acme"].allows("shared/alpha", "read")


def test_zone_grant_with_yes_lists_and_applies_none(tmp_path, monkeypatch, capsys):
    world = make(tmp_path, monkeypatch, files={"Shared/Alpha/Alpha.md": "# Alpha\n\n[[One]]\n"})
    access_cli.zone_grant(world.vault, "zed", "shared/alpha", "read", yes=True)
    assert "Suggestions (not applied, needs an interactive run):" in capsys.readouterr().out
    assert grant(world, "zed", "shared/beta") is None


def test_access_suggest_without_a_terminal_lists_and_exits_0(tmp_path):
    world = build(tmp_path, files={"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]]\n"})
    before = world.manifest.read_bytes()
    result = cli(world, "access", "suggest", "shared/alpha")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Suggestions (not applied, needs an interactive run):" in result.stdout
    assert "⚠ widens into personal: Notes/Linked.md" in result.stdout
    assert world.manifest.read_bytes() == before
    link_from_alpha(world, "[[Nowhere]]")
    result = cli(world, "access", "suggest", "shared/alpha")
    assert ("Links not offered:\n  Nowhere: unresolved (linked from Shared/Alpha/Alpha.md)\n"
            "No suggestions for shared/alpha.") in result.stdout


@pytest.mark.parametrize("zone", ["personal", "professional/acme", "professional/x", "shared/nope"])
def test_access_suggest_refuses_anything_but_a_shared_zone(tmp_path, zone):
    result = cli(build(tmp_path), "access", "suggest", zone)
    assert result.returncode == 2 and "not a shared zone" in result.stdout


def test_show_lists_links_not_granted_until_one_is_accepted_and_approved(tmp_path, monkeypatch, terminal):
    world = make(tmp_path, monkeypatch, files={
        "Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]] [[One]] [[Dup]] [[Zed]] [[Nowhere]]\n"})
    out = access_cli.show(world.vault, "acme")
    assert ("Linked, not granted:\n"
            "  01-Projects/Zed/Zed.md (another org's zone)\n"
            "  Dup (ambiguous)\n"
            "  Notes/Linked.md (personal)\n"
            "  Shared/Beta/One.md (zone shared/beta)\n") in out
    assert "Nowhere" not in out
    assert "Linked, not granted: none" in access_cli.show(world.vault, "zed")
    access_cli.suggest_zone(world.vault, "shared/alpha", ask=Answers("n", "y"))
    access_cli.approve(world.vault, yes=True)
    after = access_cli.show(world.vault, "acme")
    assert "Notes/Linked.md (personal)" not in after and "Shared/Beta/One.md (zone shared/beta)" in after


def test_a_crash_between_manifest_and_lock_is_completed_by_the_next_approve(tmp_path, monkeypatch, terminal, capsys):
    manifest = MANIFEST.replace(ALPHA_GRANT, "")
    world = make(tmp_path, monkeypatch, manifest, {"Shared/Alpha/Alpha.md": "# Alpha\n\n[[Linked]]\n"})
    access_cli.approve(world.vault, yes=True)
    text = world.manifest.read_text(encoding="utf-8")
    world.manifest.write_text(text.replace("grants = [\n", 'grants = [\n  { zone = "shared/alpha", allow = ["read"] },\n',
                                           1), encoding="utf-8")
    capsys.readouterr()

    def crash(*_args, **_kwargs):
        raise OSError("crashed before the lock")

    real = access.write_lock
    monkeypatch.setattr(access, "write_lock", crash)
    with pytest.raises(access_cli.AccessCliError, match=r"^Nothing was approved: crashed before the lock\. Manifest updated with 1"):
        access_cli.approve(world.vault, ask=Answers("y", "y"))
    assert "Notes/Linked.md" in zone_notes(world, "shared/alpha")
    monkeypatch.setattr(access, "write_lock", real)
    capsys.readouterr()
    answers = Answers("y")
    access_cli.approve(world.vault, ask=answers)
    out = capsys.readouterr().out
    assert "+ grant acme shared/alpha read" in out
    assert "~ notes shared/alpha Shared/Alpha -> Notes/Linked.md,Shared/Alpha" in out
    assert [p.startswith("Approve these changes?") for p in answers.prompts] == [True]
    again = Answers()
    assert "already approved" in access_cli.approve(world.vault, ask=again) and again.prompts == []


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


def test_approve_on_a_0_6_x_manifest_approves_nothing_and_says_why(tmp_path, monkeypatch, terminal):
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


def test_an_offer_that_cant_be_written_is_reported_and_the_rest_go_on(tmp_path, monkeypatch, terminal, capsys):
    assert ZED_ARRAY_OF_TABLES != MANIFEST
    world = make(tmp_path, monkeypatch, ZED_ARRAY_OF_TABLES,
                 {"Shared/Alpha/Alpha.md": "# Alpha\n\n[[One]] [[Linked]]\n"})

    out = access_cli.zone_grant(world.vault, "acme", "shared/alpha", "read", ask=Answers("y", "y"))

    printed = capsys.readouterr().out
    assert "not applied: [accounts.zed] isn't one plain table" in printed
    assert out.splitlines()[-1] == "Granted read on shared/alpha to acme. Run `erudition access approve` to apply it."
    assert "Notes/Linked.md" in zone_notes(world, "shared/alpha")
    assert grant(world, "acme", "shared/beta") is None


def test_end_of_input_at_the_final_confirm_says_the_manifest_was_updated(tmp_path, monkeypatch, terminal):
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
