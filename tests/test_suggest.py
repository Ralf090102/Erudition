"""Grant suggestions (v7 ticket 04): the link scan of granted shared notes, the
two suggestion kinds, and where they are offered (approve, `zone grant`,
`access suggest`, `access show`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from access_world import World

from erudition import suggest
from erudition.manifest import load_manifest

HOST = "testbox"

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


@pytest.mark.parametrize(("body", "target"), [
    ("[[Linked]]", "Notes/Linked.md"),
    ("[[Linked|the linked note]]", "Notes/Linked.md"),
    ("[[Linked#A heading]]", "Notes/Linked.md"),
    ("[[Linked#^block1]]", "Notes/Linked.md"),
    ("![[Linked]]", "Notes/Linked.md"),
    ("![[pic.png]]", "Notes/pic.png"),
    ("[[Notes/Linked]]", "Notes/Linked.md"),
], ids=["wiki", "alias", "heading", "block", "md-embed", "png-embed", "path"])
def test_counted_link_forms(world, body, target):
    link_from_alpha(world, f"See {body} here.")
    assert kinds(world) == {target: "personal"}


def test_a_frontmatter_property_link_counts(world):
    (world.vault / "Shared/Alpha/Alpha.md").write_text(
        '---\nrelated: "[[Linked]]"\n---\n\n# Alpha\n', encoding="utf-8")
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
