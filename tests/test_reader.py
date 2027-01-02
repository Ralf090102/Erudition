"""The reader (v15/03): a note as a tree the page draws, its images, and one
search over notes, memories and Log lines. `acme` is an account that may read
Bakery and nothing else; everything it may not learn about carries MARKER."""

from __future__ import annotations

import datetime as dt
import os
import re
import sqlite3
import time
import unicodedata
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from test_search_index import damaged
from within import in_short
from erudition import reader, search_index
from erudition.access import AccountView
from erudition.interface import load_interface
from erudition.manifest import load_manifest

MARKER = "HIDDEN7f3a"
TODAY = dt.date.today()
MANIFEST = """\
[notes]
interface = "System/note-interface.toml"

[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme"
grants = [{ zone = "professional/acme", allow = ["read", "write", "log"] }]

[zones."professional/acme"]
notes = ["01-Projects/Bakery"]
"""
TAGS = set("h1 h2 h3 h4 h5 h6 p ul ol li blockquote pre code table thead tbody tr th td strong em del mark hr br "
           "a note image check gap".split())
ATTRS = {"a": {"href"}, "note": {"path", "at"}, "image": {"path", "alt"}, "check": {"done"}, "th": {"align"},
         "td": {"align"}, "pre": {"lang"}, "gap": {"what"}, "ol": {"start"}}


def write(vault: Path, rel: str, text: str | bytes) -> Path:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode() if isinstance(text, str) else text)
    return path


def daily(vault: Path, days_ago: int, lines: str) -> str:
    day = TODAY - dt.timedelta(days=days_ago)
    rel = f"Daily/{day}.md"
    write(vault, rel, f"---\ntype: daily\n---\n\n# {day}\n\n## Log\n{lines}")
    return rel


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    vault = tmp_path / "my-vault"
    write(vault, "System/machines.toml", MANIFEST)
    write(vault, "System/note-interface.toml", '[folders]\ndaily = "Daily/{yyyy}-{mm}-{dd}.md"\n')
    write(vault, "01-Projects/Bakery/Bakery.md", "---\ntype: project\n---\n# Bakery\nBread and buns.\n")
    write(vault, "01-Projects/Garden/Garden.md", f"---\ntype: project\n---\n# Garden\nBeds and {MARKER}.\n")
    return vault


@pytest.fixture
def acme(vault: Path) -> AccountView:
    return AccountView("acme", load_manifest(vault).access, vault)


def interface(vault: Path):
    return load_interface(vault, load_manifest(vault))


def search(vault: Path, query: str, view: AccountView | None = None, **more) -> dict:
    return reader.search(vault, view, interface(vault), query, **more)


def blocks(vault: Path, text: str, view: AccountView | None = None) -> list:
    write(vault, "01-Projects/Bakery/Page.md", text)
    return reader.note(vault, "01-Projects/Bakery/Page.md", view)["blocks"]


def symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks need a privilege here")


# A note


EVERYTHING = """\
---
type: resource
tags: [bread, "old dough"]
---
# The *oven*

Some **bold**, ~~gone~~, ==marked **twice**== and `x == y`.
Second line<b>raw</b> #tag ✅ 2026-01-02

%% not
shown %%
See [[Bakery]], [[Bakery|the shop]], [[Bakery#Rye bread]], [[Nowhere]] and [[#Below]].
[site](https://example.com/a?b=1), <mailto:a@example.com>, [bad](javascript:alert(1)), https://example.org/x.

![[oven.png|The oven]] ![[Bakery]] ![small|200](oven.png) ![far](https://example.com/p.png)

> [!tip] Keep **warm**
> Inside

> plain

- [ ] open
  - [x] done [[Bakery]]
1. one

| Left | Mid |
|:-----|:---:|
| [[Bakery\\|shop]] | b |

```python
%% kept %%
```

```dataview
LIST
```

![[Plan.canvas]]

---
## Below
"""
SHOP = "01-Projects/Bakery/Bakery.md"


def test_a_note_with_one_of_everything(vault):
    write(vault, "01-Projects/Bakery/oven.png", b"png")
    oven = "01-Projects/Bakery/oven.png"
    write(vault, "01-Projects/Bakery/Oven.md", EVERYTHING)
    write(vault, "Linker.md", "# Who links\n[[Oven]]\n")
    page = reader.note(vault, "01-Projects/Bakery/Oven.md")
    assert dt.datetime.fromisoformat(page.pop("modified")).tzinfo is not None
    tree = page.pop("blocks")
    assert page == {
        "path": "01-Projects/Bakery/Oven.md", "title": "The oven", "folder": "01-Projects/Bakery",
        "properties": [["type", "resource"], ["tags", "bread, old dough"]],
        "linked_from": [{"path": "Linker.md", "title": "Who links"}], "cut": False,
    }
    assert tree == [
        ["h1", {}, ["The ", ["em", {}, ["oven"]]]],
        ["p", {}, ["Some ", ["strong", {}, ["bold"]], ", ", ["del", {}, ["gone"]], ", ",
                   ["mark", {}, ["marked ", ["strong", {}, ["twice"]]]], " and ", ["code", {}, ["x == y"]], ".",
                   ["br", {}, []], "Second line<b>raw</b> #tag ✅ 2026-01-02"]],
        ["p", {}, ["See ", ["note", {"path": SHOP}, ["Bakery"]], ", ", ["note", {"path": SHOP}, ["the shop"]], ", ",
                   ["note", {"path": SHOP, "at": "Rye bread"}, ["Bakery > Rye bread"]], ", Nowhere and ",
                   ["note", {"path": "01-Projects/Bakery/Oven.md", "at": "Below"}, ["Below"]], ".", ["br", {}, []],
                   ["a", {"href": "https://example.com/a?b=1"}, ["site"]], ", ",
                   ["a", {"href": "mailto:a@example.com"}, ["mailto:a@example.com"]], ", bad, ",
                   ["a", {"href": "https://example.org/x"}, ["https://example.org/x"]], "."]],
        ["p", {}, [["image", {"path": oven, "alt": "The oven"}, []], " ", ["note", {"path": SHOP}, ["Bakery"]], " ",
                   ["image", {"path": oven, "alt": "small"}, []], " ",
                   ["a", {"href": "https://example.com/p.png"}, ["far"]]]],
        ["blockquote", {}, [["strong", {}, ["Keep ", ["strong", {}, ["warm"]]]], ["p", {}, ["Inside"]]]],
        ["blockquote", {}, [["p", {}, ["plain"]]]],
        ["ul", {}, [["li", {}, [["check", {"done": False}, []], "open", ["ul", {}, [
            ["li", {}, [["check", {"done": True}, []], "done ", ["note", {"path": SHOP}, ["Bakery"]]]]]]]]]],
        ["ol", {}, [["li", {}, ["one"]]]],
        ["table", {}, [
            ["thead", {}, [["tr", {}, [["th", {"align": "left"}, ["Left"]], ["th", {"align": "center"}, ["Mid"]]]]]],
            ["tbody", {}, [["tr", {}, [["td", {"align": "left"}, [["note", {"path": SHOP}, ["shop"]]]],
                                       ["td", {"align": "center"}, ["b"]]]]]]]],
        ["pre", {"lang": "python"}, ["%% kept %%"]],
        ["gap", {"what": "dataview"}, ["LIST"]],
        ["p", {}, [["gap", {"what": "canvas"}, ["![[Plan.canvas]]"]]]],
        ["hr", {}, []],
        ["h2", {}, ["Below"]],
    ]


def check_tree(kids: list) -> None:
    for node in kids:
        if isinstance(node, str):
            continue
        tag, attrs, inner = node
        assert tag in TAGS
        assert set(attrs) <= ATTRS.get(tag, set())
        if tag == "a":
            assert re.match(r"(?i)https?://|mailto:", attrs["href"])
        if tag in ("note", "image"):
            assert not attrs["path"].startswith(("/", "..")) and ":" not in attrs["path"]
        check_tree(inner)


PIECES = st.sampled_from([
    "[", "]", "(", ")", "[[", "]]", "![[", "|", "\\|", "#", "==", "**", "_", "~~", "`", "```", "\n", "\n\n", "> ", "- ",
    "1. ", "[ ] ", "[x] ", "%%", "---\n", "| a | b |\n|:-|-:|\n", "<script>", "<img src=x onerror=alert(1)>", "&lt;",
    "javascript:alert(1)", "JaVa\tscript:x", "data:text/html,x", "file:///etc/passwd", "vbscript:", "//evil.example",
    "https://example.com", "mailto:", "obsidian://open", "[x](", "![x](", "<javascript:x>", "<https://a.b>", "[a]: ",
    "Bakery", "../", "../../../x.md", "oven.png", "[!note] ", "```mermaid\n", "    ", "\x00", "\x07", "é", "🚀", "\\",
])


@given(st.lists(st.one_of(PIECES, st.text(max_size=8)), max_size=40).map("".join))
@settings(max_examples=300)
def test_no_markdown_yields_a_tag_attribute_or_scheme_off_the_list(tmp_path_factory, text):
    vault = tmp_path_factory.getbasetemp() / "generated-vault"
    write(vault, SHOP, "# Bakery\n")
    write(vault, "oven.png", b"png")
    check_tree(blocks(vault, text))


@pytest.mark.parametrize("href", ["javascript:alert(1)", "JAVASCRIPT:x", "&#106;avascript:x", "data:text/html,x",
                                  "file:///etc/passwd", "obsidian://open?vault=x", "//evil.example/x", "c:/x.md",
                                  "../../../outside.md", "/etc/passwd"])
def test_a_link_the_page_may_not_follow_is_its_text(vault, href):
    write(vault.parent, "outside.md", "x")
    assert blocks(vault, f"[**go** on]({href})") == [["p", {}, [["strong", {}, ["go"]], " on"]]]


def test_a_numbered_list_keeps_its_first_number(vault):
    write(vault, "Steps.md", "1. one\n\nBetween\n\n2. two\n3. three\n")
    assert reader.note(vault, "Steps.md")["blocks"] == [
        ["ol", {}, [["li", {}, ["one"]]]], ["p", {}, ["Between"]],
        ["ol", {"start": 2}, [["li", {}, ["two"]], ["li", {}, ["three"]]]]]


@pytest.mark.parametrize("text, url", [
    ("https://example.org/Rust_(language) is", "https://example.org/Rust_(language)"),
    ("https://example.org/a_(b)/c.", "https://example.org/a_(b)/c"),
    ("(see https://example.org/x)", "https://example.org/x"),
    ("(https://example.org/a_(b))", "https://example.org/a_(b)"),
    ("https://example.org/x(open", "https://example.org/x"),
])
def test_a_bare_address_keeps_its_own_brackets(vault, text, url):
    write(vault, "Link.md", text)
    [[_, _, kids]] = reader.note(vault, "Link.md")["blocks"]
    assert [kid for kid in kids if isinstance(kid, list)] == [["a", {"href": url}, [url]]]


def test_relative_markdown_links_start_from_the_notes_folder(vault):
    write(vault, "01-Projects/Bakery/Other note.md", "near")
    write(vault, "01-A/Other note.md", "far")
    near, far = "01-Projects/Bakery/Other note.md", "01-A/Other note.md"
    assert blocks(vault, "[x](Other%20note.md#Rye%20bread) [y](<../../01-A/Other note.md>)") == [
        ["p", {}, [["note", {"path": near, "at": "Rye bread"}, ["x"]], " ", ["note", {"path": far}, ["y"]]]]]


def test_file_names_with_odd_characters(vault):
    for name in ("C# notes", "100% rye", "a%20b"):
        write(vault, f"{name}.md", "x")
    assert blocks(vault, "[[C# notes]] [[100% rye]] [[a%20b]] [c](C%23%20notes.md)") == [["p", {}, [
        ["note", {"path": "C# notes.md"}, ["C# notes"]], " ", ["note", {"path": "100% rye.md"}, ["100% rye"]], " ",
        ["note", {"path": "a%20b.md"}, ["a%20b"]], " ", ["note", {"path": "C# notes.md"}, ["c"]]]]]
    for name in ("C# notes", "100% rye", "a%20b"):
        assert [n["title"] for n in reader.note(vault, f"{name}.md")["linked_from"]] == ["Page"]


def test_a_note_asked_for_in_the_other_unicode_form_is_the_same_note(vault, acme):
    write(vault, "01-Projects/Bakery/Caf\u00e9.md", "[[Bakery]]")
    write(vault, "01-Projects/Bakery/Menu.md", "[[Caf\u00e9]]")
    asked = "01-Projects/Bakery/Cafe\u0301.md"
    if not (vault / asked).is_file():
        pytest.skip("two names are two files here")
    found = reader.note(vault, asked, acme)
    assert found["path"] == "01-Projects/Bakery/Caf\u00e9.md"
    assert [n["title"] for n in found["linked_from"]] == ["Menu"]


def test_a_long_note_is_cut(vault):
    write(vault, "Long.md", "word " * 200_000)
    write(vault, "Short.md", "word")
    long = reader.note(vault, "Long.md")
    assert long["cut"] and len(str(long["blocks"])) < 420_000
    assert not reader.note(vault, "Short.md")["cut"]


@pytest.mark.parametrize("source", ["---\ntitle: x\nno end\n", "---\n: [broken\nplain words\n---\nBody\n",
                                    "---\nabout: >\n  folded words\n---\nBody\n"])
def test_frontmatter_that_cannot_be_read_is_shown(vault, source):
    write(vault, "Broken.md", source)
    page = reader.note(vault, "Broken.md")
    assert page["properties"] == []
    words = [word for word in re.findall(r"\w+", source)]
    assert [word for word in words if word not in str(page["blocks"])] == []


def test_windows_newlines_read_the_same(vault):
    assert blocks(vault, EVERYTHING.replace("\n", "\r\n")) == blocks(vault, EVERYTHING)


def paragraphs(piece: str) -> str:
    """As much of `piece` as one note shows, in paragraphs just short enough
    to be parsed."""
    return (piece * (49_000 // len(piece)) + "\n\n") * 8


HOSTILE = pytest.mark.parametrize("source", [
    *(paragraphs(piece) for piece in ("[", "![", "[[", "![[a", "[a](", "==", "==a ", "*a_ ", "`a ", "%%`", "https://a")),
    "[" * 400_000, "![[a" * 100_000, "[[" + "#" * 200_000 + "]]", "> " * 50_000, "- " * 50_000, "- a\n" * 80_000,
    "|a|b|\n|-|-|\n" + "|\n" * 100_000,
], ids=lambda source: source[:6].strip())


@HOSTILE
def test_a_hostile_note_neither_hangs_nor_crashes(vault, source):
    """How long it takes is the next test's."""
    check_tree(blocks(vault, in_short(source)))


@pytest.mark.speed
@HOSTILE
def test_a_long_hostile_note_neither_hangs_nor_crashes(vault, within, source):
    """The slowest takes 35 passes over a megabyte of text (`pace`); without
    `MAX_SCAN` four of them take 210 or more."""
    check_tree(within.passes(lambda: blocks(vault, source), 150))


# What an account may not learn


def test_every_note_an_account_may_not_read_gives_one_error(vault, acme):
    write(vault.parent, "outside.md", MARKER)
    write(vault, "01-Projects/Bakery/list.txt", "x")
    write(vault, "01-Projects/Bakery/folder.md/inner.md", "x")
    link, out = vault / "01-Projects/Bakery/link.md", vault / "01-Projects/Bakery/out.md"
    symlink(link, vault / "01-Projects/Garden/Garden.md")
    symlink(out, vault.parent / "outside.md")
    refused = ["01-Projects/Garden/Garden.md", "01-Projects/Bakery/Missing.md", "Missing.md", "../outside.md",
               str(vault / SHOP), "01-Projects/Bakery/list.txt", "01-Projects/Bakery/folder.md", "System/machines.toml",
               "01-Projects/Bakery/link.md", "01-Projects/Bakery/out.md", "", "\x00.md", "x" * 5000 + ".md",
               "01-Projects/Bakery/../Garden/Garden.md"]
    messages = set()
    for rel in refused:
        for read in (reader.note, reader.image):
            with pytest.raises(reader.NoNote) as caught:
                read(vault, rel, acme)
            messages.add(str(caught.value))
    assert len(messages) == 1
    assert reader.note(vault, SHOP, acme)["title"] == "Bakery"


def test_the_personal_page_reads_nothing_outside_the_vault(vault):
    write(vault.parent, "outside.md", MARKER)
    symlink(vault / "out.md", vault.parent / "outside.md")
    for rel in ("out.md", "../outside.md"):
        with pytest.raises(reader.NoNote):
            reader.note(vault, rel)
    assert [hit["path"] for hit in search(vault, MARKER)["results"]] == ["01-Projects/Garden/Garden.md"]


def test_a_link_to_a_hidden_note_looks_like_one_to_a_missing_note(vault, acme):
    write(vault, "Private/Secret.md", "x")
    write(vault, "Private/secret.png", b"x")
    forms = ["[[{}]]", "[[{}|label]]", "[[{}#Part]]", "![[{}]]", "[label]({}.md)", "[label](../../Private/{}.md)",
             "![[{}.png]]", "![alt]({}.png)", "[[Private/{}]]", "![[{}.canvas]]"]
    text = "\n\n".join(forms)
    hidden = blocks(vault, text.replace("{}", "Secret"), acme)
    missing = blocks(vault, text.replace("{}", "Absent"), acme)
    assert str(hidden).replace("Secret", "Absent") == str(missing)
    assert "Private/Secret.md" in str(blocks(vault, text.replace("{}", "Secret")))


def test_a_hidden_note_of_the_same_name_neither_hides_nor_shows(vault, acme):
    """`00-First` sorts before the readable one, so the resolver would pick it."""
    write(vault, "00-First/Recipes.md", "[[Bakery]]")
    write(vault, "01-Projects/Bakery/Recipes.md", "x")
    readable = "01-Projects/Bakery/Recipes.md"
    assert blocks(vault, "[[Recipes]]", acme) == [["p", {}, [["note", {"path": readable}, ["Recipes"]]]]]
    assert [n["title"] for n in reader.note(vault, readable, acme)["linked_from"]] == ["Page"]
    assert reader.note(vault, readable)["linked_from"] == []


def test_backlinks_hold_only_notes_the_account_may_read(vault, acme):
    write(vault, f"Private/{MARKER}.md", "[[Bakery]]")
    write(vault, "01-Projects/Bakery/Menu.md", "# Menu\n[shop](Bakery.md)")
    assert reader.note(vault, SHOP, acme)["linked_from"] == [{"path": "01-Projects/Bakery/Menu.md", "title": "Menu"}]
    assert len(reader.note(vault, SHOP)["linked_from"]) == 2


def test_backlinks_stop_at_fifty_by_title(vault):
    for n in range(60):
        write(vault, f"L/{59 - n}.md", f"# T{n:02}\n[[Bakery]]")
    assert [n["title"] for n in reader.note(vault, SHOP)["linked_from"]] == [f"T{n:02}" for n in range(50)]


def test_a_damaged_index_hides_no_note_and_no_link(vault):
    write(vault, "01-Projects/Bakery/Menu.md", "# Menu\nrye\n[shop](Bakery.md)")
    damaged(vault)
    assert [hit["path"] for hit in search(vault, "rye")["results"]] == ["01-Projects/Bakery/Menu.md"]
    assert reader.note(vault, SHOP)["linked_from"] == [{"path": "01-Projects/Bakery/Menu.md", "title": "Menu"}]


def test_images(vault, acme):
    write(vault, "01-Projects/Bakery/oven.JPG", b"jpeg")
    write(vault, "01-Projects/Bakery/oven.svg", b"<svg/>")
    write(vault, "Attachments/plan.png", b"png")
    assert reader.image(vault, "01-Projects/Bakery/oven.JPG", acme) == ("image/jpeg", b"jpeg")
    assert reader.image(vault, "01-Projects/Bakery/oven.svg", acme) == ("image/svg+xml", b"<svg/>")
    assert reader.image(vault, "Attachments/plan.png") == ("image/png", b"png")
    blocks(vault, "![[plan.png]]", acme)
    with pytest.raises(reader.NoNote):
        reader.image(vault, "Attachments/plan.png", acme)
    with (vault / "big.png").open("wb") as big:
        big.truncate(20 * 1024 * 1024 + 1)
    with pytest.raises(reader.NoNote):
        reader.image(vault, "big.png")


# Search


def test_a_search_tells_an_account_nothing_about_hidden_matches(vault, acme):
    write(vault, "01-Projects/Bakery/Menu.md", "# Menu\nrye loaves\n")
    daily(vault, 1, f"- [[Garden]] rye {MARKER} (manual)\n- [[Bakery]] Baked rye → Sold (manual)\n")
    before = search(vault, "rye", acme)
    for n in range(50):
        write(vault, f"Private/rye {MARKER} {n}.md", f"# rye {MARKER}\nrye {MARKER}\n")
    after = search(vault, "rye", acme)
    assert before == after == {"more": False, "projects": ["Bakery"], "results": [
        {"kind": "note", "path": "01-Projects/Bakery/Menu.md", "title": "Menu", "where": "01-Projects/Bakery",
         "line": [["rye", True], [" loaves", False]]},
        {"kind": "log", "path": None, "title": str(TODAY - dt.timedelta(days=1)), "where": "Bakery",
         "line": [["Baked ", False], ["rye", True], [" → Sold", False]], "date": str(TODAY - dt.timedelta(days=1))},
    ]}
    nothing = {"results": [], "more": False, "projects": ["Bakery"]}
    assert search(vault, MARKER, acme) == search(vault, "rye", acme, project="Garden") == nothing
    assert search(vault, "rye")["more"]


@pytest.mark.parametrize("indexed", [True, False])
def test_the_work_of_a_search_does_not_grow_with_hidden_matches(vault, acme, monkeypatch, indexed):
    """How long an answer takes tells of hidden notes too. Counts the texts a
    search reads and scores, since a clock can't gate it; the access check
    itself still runs once a hidden match."""
    if not indexed:
        def no_fts(path):
            raise search_index.SearchIndexUnavailable("no FTS5")
        monkeypatch.setattr(search_index, "open_index", no_fts)
    for n in range(20):
        write(vault, f"Private/{n}.md", f"rye {MARKER} [[Bakery]]\n")
    write(vault, "01-Projects/Bakery/Menu.md", "rye\n")
    looked_at = []
    for name in ("are_in", "order"):
        real = getattr(reader._Words, name)
        monkeypatch.setattr(reader._Words, name,
                            lambda self, *texts, real=real: looked_at.append(str(texts)) or real(self, *texts))
    assert len(search(vault, "rye", acme)["results"]) == 1
    assert looked_at and not [text for text in looked_at if MARKER in text]


def test_hidden_notes_do_not_reorder_what_an_account_sees(vault, acme):
    """Two words with opposite counts in two notes: a rank that weighs a word
    by how rare it is in the whole vault would flip them."""
    write(vault, "01-Projects/Bakery/A.md", "rye rye rye bun")
    write(vault, "01-Projects/Bakery/B.md", "bun bun bun rye")
    before = search(vault, "rye bun", acme)
    for word in ("rye", "bun"):
        for n in range(30):
            write(vault, f"Private/{n}.md", f"{word} {'filler ' * 500}")
            os.utime(vault / f"Private/{n}.md", (1, ord(word[0])))
        assert search(vault, "rye bun", acme) == before


@pytest.mark.parametrize("query, finds", [
    ('"', False), ("*", False), ("", False), ("   ", False), ("🚀", False), ("AND", True), ("-bread", True),
    ('bread"and', True), ("NEAR(", True), ("NEAR(bread buns)", True), ("🚀 bread", True), ("title:bread", False),
    ("BREAD", True), ("bread OR zebra", False), ("cafe", True), ("CAFÉ", True), ("under_score", True),
    ("bread " * 400, True), ("zebra " * 400, False), ("a" * 10_000, False),
])
def test_the_typed_text_is_words_never_syntax(vault, query, finds):
    write(vault, "Words.md", "bread and buns near the café, under_score\n")
    paths = [hit["path"] for hit in search(vault, query)["results"]]
    assert ("Words.md" in paths) is finds


@pytest.mark.parametrize("indexed", [True, False])
def test_search_results(vault, monkeypatch, indexed):
    """With FTS5 and, in the second run, without it."""
    if not indexed:
        def missing(_vault):
            raise search_index.SearchIndexUnavailable("no such module: fts5")
        monkeypatch.setattr(search_index, "open_index", missing)
    write(vault, "Notes/Dense.md", "oven oven oven\n")
    write(vault, "Notes/Sparse.md", "---\ntype: x\n---\n" + "filler words here\n" * 200 + "the oven door\n")
    write(vault, "Notes/Oven.md", "nothing else\n")
    write(vault, "Memory/heat.md", "# Heat\n- preheat the Oven\n")
    write(vault, "04-Archive/Old.md", "oven\n")
    write(vault, ".trash/Gone.md", "oven\n")
    write(vault, "Notes/Split.md", "oven\nno handle\n")
    noted = daily(vault, 2, "- [[Bakery]] Cleaned the oven (manual)\n")
    daily(vault, 400, "- [[Bakery]] oven, long ago (manual)\n")
    found = search(vault, "oven", extra=[("id1", "Ovens", "bakery repo", "heat"), ("id2", "Z", "r", "no")])
    got = [(hit["kind"], hit["path"]) for hit in found["results"]]
    assert sorted(got[:2]) == [("memory", "id1"), ("note", "Notes/Oven.md")]
    assert got[2] == ("note", "Notes/Dense.md")
    assert ("memory", "Memory/heat.md") in got and got[-1] == ("log", noted)
    assert got.count(("note", noted)) == 0
    assert got[-2][1].startswith("Daily/") or got[-2] == ("note", "Notes/Sparse.md")
    assert "04-Archive/Old.md" not in str(got) and ".trash" not in str(got)
    sparse = next(hit for hit in found["results"] if hit["path"] == "Notes/Sparse.md")
    assert sparse["line"] == [["the ", False], ["oven", True], [" door", False]]
    assert "04-Archive/Old.md" in str(search(vault, "oven", archive=True))
    assert [hit["path"] for hit in search(vault, "oven handle")["results"]] == ["Notes/Split.md"]
    assert [hit["path"] for hit in search(vault, "oven", project="bakery")["results"]] == [noted]
    assert search(vault, "oven", limit=2)["more"] and len(search(vault, "oven", limit=2)["results"]) == 2


@pytest.mark.parametrize("stored, typed", [("NFD", "NFC"), ("NFC", "NFD")])
def test_a_project_is_found_in_either_unicode_form(vault, stored, typed):
    name = unicodedata.normalize(stored, "Caf\u00e9")
    write(vault, f"01-Projects/{name}/Beans.md", "beans")
    noted = daily(vault, 1, f"- [[{name}]] Bought beans (manual)\n")
    found = search(vault, "beans", project=unicodedata.normalize(typed, name))["results"]
    assert [hit["path"] for hit in found] == [f"01-Projects/{name}/Beans.md", noted]


def test_a_long_line_is_cut_around_its_hit(vault):
    write(vault, "Long.md", "x " * 5000 + "needle " + "y " * 5000)
    [hit] = search(vault, "needle")["results"]
    assert ["needle", True] in hit["line"] and sum(len(text) for text, _ in hit["line"]) <= 200


def test_a_cut_line_starts_and_ends_at_whole_words(vault):
    write(vault, "Long.md", "alpha " * 60 + "needle " + "omega " * 60 + "\n")
    [hit] = search(vault, "needle")["results"]
    text = "".join(part for part, _ in hit["line"])
    assert text.startswith("… alpha") and text.endswith("omega …"), text
    assert ["needle", True] in hit["line"] and len(text) <= 200


def test_log_lines_keep_a_place_beside_many_notes(vault):
    for n in range(50):
        write(vault, f"N/{n}.md", "oven\n")
    daily(vault, 1, "- [[Bakery]] the oven (manual)\n")
    found = search(vault, "oven")
    assert (len(found["results"]), found["results"][-1]["kind"], found["more"]) == (40, "log", True)


def test_without_a_note_interface_search_has_no_log_lines(vault, acme):
    daily(vault, 1, "- [[Bakery]] bread (manual)\n")
    for view, paths in ((None, 2), (acme, 1)):
        found = reader.search(vault, view, None, "bread")["results"]
        assert (len(found), {hit["kind"] for hit in found}) == (paths, {"note"})


def test_a_broken_index_is_not_the_readers_problem(vault):
    write(vault, ".erudition/search.db", b"not a database, " * 100)
    assert [hit["path"] for hit in search(vault, "buns")["results"]] == [SHOP]
    write(vault, "L.md", "[[Bakery]]")
    assert reader.note(vault, SHOP)["linked_from"] == [{"path": "L.md", "title": "L"}]


def test_a_search_while_another_writer_holds_the_index(vault):
    search(vault, "bread")
    write(vault, "New.md", "bread")
    with sqlite3.connect(vault / ".erudition" / "search.db") as other:
        other.execute("BEGIN IMMEDIATE")
        assert SHOP in [hit["path"] for hit in search(vault, "bread")["results"]]
        other.rollback()


@pytest.mark.speed
def test_timings_on_two_thousand_notes(vault, acme, capsys, within):
    """Prints them; a shared runner's clock gates nothing finer than a hang."""
    filler = "The organization met about bread and other things. " * 60
    for n in range(2000):
        folder = "01-Projects/Bakery" if n % 2 else f"Notes/{n % 40}"
        write(vault, f"{folder}/Note {n}.md", f"# Note {n}\n{filler}\n[[Note {(n + 1) % 2000}]] [[Bakery]]\n")
    search(vault, "warm")
    timings = {}
    for name, run in {
        "search, rare": lambda v: search(vault, "buns", v), "search, common": lambda v: search(vault, "organiz", v),
        "note": lambda v: reader.note(vault, "01-Projects/Bakery/Note 7.md", v),
        "note, linked from all": lambda v: reader.note(vault, SHOP, v),
    }.items():
        for view in (None, acme):
            start = time.perf_counter()
            run(view)
            timings[f"{name}, {view.account if view else 'personal'}"] = time.perf_counter() - start
    with capsys.disabled():
        print("\n" + "\n".join(f"{name}: {seconds * 1000:.0f} ms" for name, seconds in timings.items()))
    within.each(timings.items(), 10)
