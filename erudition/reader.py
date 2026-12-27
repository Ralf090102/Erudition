"""A note as data the page can draw, and one search over notes, memories and
Log lines. No HTTP here.

A note becomes a tree: a node is a string or `[tag, attrs, kids]`, with the
tags of `TAGS` and `note`, `image`, `check`, `gap`, and only the attributes
this module writes. The page builds elements from it, so nothing in a note
reaches the page as HTML. A link's address starts with `http://`, `https://`
or `mailto:`; every other scheme leaves the link's text.

`view` is the account that asks, None for the personal one. What it may not
read is answered as if it weren't there: the same error, the same plain text
for a link, and no trace in backlinks, search results or their order.
"""

from __future__ import annotations

import datetime as dt
import posixpath
import re
import sqlite3
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import groupby, islice
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from markdown_it import MarkdownIt, rules_inline
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token

from erudition import access, dailynote, lint, logline, search_index
from erudition.access import AccountView
from erudition.interface import Interface
from erudition.manifest import folded, path_under
from erudition.vaultscan import Scan, isnt_there

Node = str | list[Any]
Extra = tuple[str, str, str, str]

MAX_SOURCE = 400 * 1024
MAX_IMAGE = 20 * 1024 * 1024
MAX_BACKLINKS = 50
MAX_LINE = 200
CUT = "…"
MAX_WORDS = 16
MAX_PARAGRAPH = 50_000
MAX_SCAN = 5_000_000
MAX_QUERY = 500
LOG_DAYS = 365
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp", ".svg": "image/svg+xml", ".avif": "image/avif"}
TAGS = frozenset("h1 h2 h3 h4 h5 h6 p ul ol li blockquote table thead tbody tr th td strong em mark hr".split())
OBSIDIAN_EMBEDS = frozenset("canvas base pdf mp3 wav m4a ogg flac 3gp mp4 webm ogv mov mkv bmp tif tiff".split())
OBSIDIAN_BLOCKS = frozenset(
    "dataview dataviewjs mermaid query tasks base button calendar chart charts chartsview excalidraw kanban leaflet "
    "timeline tracker templater-js meta-bind meta-bind-button meta-bind-js-view js-engine".split())

_MARKDOWN = (".md",)
_WEB_RE = re.compile(r"https?://|mailto:", re.IGNORECASE)
_SCHEME_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:|//")
_BARE_URL_RE = re.compile(
    r"(https?://(?:[^\s<>\"()]|\([^\s<>\"()]*\))*(?:[^\s<>\"'.,;:!?()\]*_]|\([^\s<>\"()]*\)))", re.IGNORECASE)
_WIKI_RE = re.compile(rf"(!?)\[\[([^\[\]\n]{{1,{search_index.MAX_LINK_CHARS}}})\]\]")
_MARK_RE = re.compile(r"==(?=[^\s=])(.{0,500}?[^\s=])==(?!=)", re.DOTALL)
_SIZE_RE = re.compile(r"\d+(?:x\d+)?")
_CALLOUT_RE = re.compile(r"\[!([^\]\n]+)\][+-]?[ \t]*([^\n]*)(?:\n|$)")
_CHECK_RE = re.compile(r"\[([ xX])\](?:\s+|$)")
_COMMENT_RE = re.compile(
    r"^[ \t>]*(?:(?:[-*+]|\d+[.)])[ \t]+)*(?P<fence>`{3,}|~{3,})[^\n]*\n(?:.*?^[ \t>]*(?P=fence)|.*)"
    r"|(?<!`)(?P<ticks>`+)(?!`)(?:(?!\n[ \t]*\n).){1,2000}?(?<!`)(?P=ticks)(?!`)"
    r"|(?P<comment>%%.*?%%)", re.DOTALL | re.MULTILINE)
_WORD_RE = re.compile(r"[^\W_]+")
_LINE_START_RE = re.compile(r"\s*(?:(?:#{1,6}|>|[-*+])\s+)*(?:\[.\]\s+)?")
_PLAIN = {c: unicodedata.normalize("NFD", c)[0] for c in map(chr, [*range(0xC0, 0x250), *range(0x1E00, 0x1F00)])
          if c.islower() and unicodedata.normalize("NFD", c)[0].isascii()}
_ACCENTED = {plain: "".join(c for c, base in _PLAIN.items() if base == plain) for plain in set(_PLAIN.values())}
_BLOCK_SCALARS = frozenset({">", "|", ">-", "|-", ">+", "|+"})


class NoNote(Exception):
    """No such note or image, or the account may not read it: the two are
    never told apart."""

    def __init__(self) -> None:
        super().__init__("There is nothing here to show: no such file, or no access to it.")


def note(vault: Path, rel: str, view: AccountView | None = None, scan: Scan | None = None) -> dict[str, Any]:
    """One note: `path`, `title`, `folder`, `modified`, `properties`,
    `blocks`, `linked_from` and `cut` (only its start was read). `scan`, here
    and below: the vault's files when the caller has them read."""
    files = _Files(Path(vault), view, scan)
    rel, path = files.locate(rel, _MARKDOWN)
    try:
        modified, text = path.stat().st_mtime, _read(path)
    except OSError as exc:
        raise unreadable(exc) from None
    source = text.encode()
    cut = len(source) > MAX_SOURCE
    if cut:
        text = source[:MAX_SOURCE].decode(errors="ignore")
    properties, unread, body = _frontmatter(text)
    return {
        "path": rel,
        "title": search_index.page_title(rel, search_index.parsed(rel, text)),
        "folder": posixpath.dirname(rel),
        "modified": dt.datetime.fromtimestamp(modified, dt.timezone.utc).isoformat(timespec="seconds"),
        "properties": properties,
        "blocks": unread + _Tree(files, rel).blocks(_without_comments(body)),
        "linked_from": _linked_from(files, rel),
        "cut": cut,
    }


def image(vault: Path, rel: str, view: AccountView | None = None, scan: Scan | None = None) -> tuple[str, bytes]:
    """An image's media type and bytes. Being embedded in a readable note
    gives no access to it."""
    _, path = _Files(Path(vault), view, scan).locate(rel, tuple(IMAGE_TYPES))
    try:
        with path.open("rb") as file:
            data = file.read(MAX_IMAGE + 1)
    except OSError as exc:
        raise unreadable(exc) from None
    if len(data) > MAX_IMAGE:
        raise NoNote
    return IMAGE_TYPES[path.suffix.lower()], data


def unreadable(why: OSError) -> Exception:
    """What says that a file which was found couldn't be read: NoNote for one
    that went in between, and `dailynote.Held` for one that is there."""
    return NoNote() if isnt_there(why) else dailynote.Held("another program holds the file")


def _read(path: Path) -> str:
    try:
        text = dailynote.read_text(path)
    except UnicodeDecodeError:
        text = path.read_text(encoding="utf-8", errors="replace")
    return text.removeprefix("\ufeff")


def _scanned(vault: Path, rel: str, scan: Scan | None) -> str:
    """The note's text as `_read` gives it."""
    return scan.note(rel).text.removeprefix("\ufeff") if scan else _read(vault / rel)


class _Files:
    """The vault's files as one viewer knows them: every answer is about a
    file it may read, or None."""

    def __init__(self, vault: Path, view: AccountView | None, scan: Scan | None = None):
        self.vault, self.view, self.scan = vault, view, scan
        self.known = scan.files if scan else lint.file_mtimes(vault)
        self._by_name: dict[str, list[str]] = {}
        for rel in self.known:
            self._by_name.setdefault(rel.rsplit("/", 1)[-1].lower(), []).append(rel)
        self._readable: dict[str, bool] = {}

    def text(self, rel: str) -> str:
        """A known note's text. Raises OSError."""
        return _scanned(self.vault, rel, self.scan)

    def readable(self, rel: str) -> bool:
        if rel not in self._readable:
            self._readable[rel] = self._may_read(rel)
        return self._readable[rel]

    def hidden(self, rel: str) -> bool:
        """Whether an account may not read a file. Asked before any other
        work on it, so that work tells nothing. Nothing is hidden from the
        personal account, which is spared a check a file."""
        return self.view is not None and not self.readable(rel)

    def _may_read(self, rel: str) -> bool:
        if self.view is not None:
            return self.view.may(rel, "read")
        try:
            return (self.vault / rel).resolve().is_relative_to(self.vault.resolve())
        except (OSError, ValueError, RuntimeError):
            return False

    def locate(self, rel: str, suffixes: tuple[str, ...]) -> tuple[str, Path]:
        """The file's own spelling of `rel` and its path; NoNote when there
        is no such file of these types that the viewer may read."""
        clean = access.normalise(rel)
        if clean is None or not clean.lower().endswith(suffixes) or not self.readable(clean):
            raise NoNote
        path = self.vault / clean
        try:
            found = self.scan.has(clean) if self.scan else path.is_file()
        except (OSError, ValueError):
            found = False
        if not found:
            raise NoNote
        if clean not in self.known:
            key = access.same_path_key(clean)
            clean = next((other for other in self.known if access.same_path_key(other) == key), clean)
        return clean, path

    def find(self, target: str, source: str, suffixes: tuple[str, ...], beside: bool = False) -> str | None:
        """The readable file a link in `source` means, by lint's resolver
        over the readable files only. `beside`: a path from the source's own
        folder comes first, as in a markdown link."""
        for form in dict.fromkeys((target, unquote(target))):
            form = form.replace("\\", "/").strip()
            name = form.rsplit("/", 1)[-1].lower()
            found = [rel for key in (name, name + ".md") for rel in self._by_name.get(key, ())
                     if rel.lower().endswith(suffixes) and self.readable(rel)]
            if beside or form.startswith(("./", "../")):
                near = (access.normalise(posixpath.join(posixpath.dirname(source), form)) or "").lower()
                match = next((rel for rel in found if rel.lower() in (near, near + ".md")), None)
                if match:
                    return match
            match = lint.Resolver(found).resolve(quote(form))
            if match:
                return match
        return None

    def note_for(self, target: str, wiki: bool, source: str) -> tuple[str, str] | None:
        """(note, heading) a link in `source` leads to, None for nowhere."""
        if wiki:
            splits: Iterable[tuple[str, str]] = search_index.wiki_splits(target)
        elif _SCHEME_RE.match(target):
            return None
        else:
            path, _, heading = target.partition("#")
            splits = [(unquote(path), unquote(heading))]
        for name, heading in splits:
            if not name and not heading:
                continue
            found = self.find(name, source, _MARKDOWN, beside=not wiki) if name else source
            if found:
                last = heading.rsplit("#", 1)[-1].strip()
                return found, "" if last.startswith("^") else last
        return None


def _linked_from(files: _Files, rel: str) -> list[dict[str, str]]:
    links = [link for link in _links_named(files.vault, search_index.stem(rel).lower())
             if link.source != rel and link.source in files.known and not files.hidden(link.source)]
    links.sort(key=lambda link: (link.title.casefold(), link.source))

    def leads_here(source: str, group: Iterable[search_index.Link]) -> bool:
        return files.readable(source) and any(
            (files.note_for(link.target, link.wiki, source) or ("",))[0] == rel for link in group)

    found = ({"path": source, "title": title}
             for (source, title), group in groupby(links, key=lambda link: (link.source, link.title))
             if leads_here(source, group))
    return list(islice(found, MAX_BACKLINKS))


def _links_named(vault: Path, name: str) -> list[search_index.Link]:
    try:
        with search_index.current_index(vault) as conn:
            return search_index.links_named(conn, name)
    except (search_index.SearchIndexUnavailable, sqlite3.Error):
        return [link for _, links in search_index.read_pages(vault) for link in links
                if name in search_index.link_names(link.target, link.wiki)]


def _frontmatter(text: str) -> tuple[list[list[str]], list[Node], str]:
    """(properties, blocks, body). Frontmatter the small parser would lose
    words of is a block of its source, with no properties."""
    data, start = lint.parse_frontmatter(text)
    lines = text.split("\n")
    body = "\n".join(lines[start:])
    if not start:
        return [], [], text
    source = lines[1:start - 1]
    if all(_is_read(line) for line in source):
        return [[key, _property(value)] for key, value in data.items()], [], body
    return [], [["pre", {"lang": "yaml"}, ["\n".join(source)]]], body


def _is_read(line: str) -> bool:
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return True
    if line[0] in " \t" and (stripped.startswith("- ") or stripped == "-"):
        return True
    key, colon, value = stripped.partition(":")
    return bool(key and colon) and value.strip() not in _BLOCK_SCALARS


def _property(value: Any) -> str:
    if isinstance(value, dict):
        return ", ".join(f"{key}: {inner}" for key, inner in value.items())
    return ", ".join(value) if isinstance(value, list) else str(value)


def _without_comments(text: str) -> str:
    """The text without `%%…%%`, which code keeps."""
    return _COMMENT_RE.sub(lambda m: "" if m["comment"] else m[0], text) if "%%" in text else text


def _wiki_rule(state: StateInline, silent: bool) -> bool:
    match = _WIKI_RE.match(state.src, state.pos, state.posMax)
    if not match:
        return False
    if not silent:
        token = state.push("wiki", "", 0)
        token.content, token.meta = match[2], {"embed": bool(match[1])}
    state.pos = match.end()
    return True


def _mark_rule(state: StateInline, silent: bool) -> bool:
    match = _MARK_RE.match(state.src, state.pos, state.posMax)
    if not match:
        return False
    if not silent:
        end = state.posMax
        state.push("mark_open", "mark", 1)
        state.pos, state.posMax = match.span(1)
        state.md.inline.tokenize(state)
        state.push("mark_close", "mark", -1)
        state.posMax = end
    state.pos = match.end()
    return True


def _long_rule(state: StateInline, silent: bool) -> bool:
    """A paragraph over `MAX_PARAGRAPH` is text as it stands: the parser's
    time grows with the square of its length."""
    if len(state.src) <= MAX_PARAGRAPH:
        return False
    if not silent:
        state.pending += state.src[state.pos:state.posMax]
    state.pos = state.posMax
    return True


def _bounded(rule: Callable[[StateInline, bool], bool]) -> Callable[[StateInline, bool], bool]:
    """`rule`, given up once its failures have read `MAX_SCAN` characters in
    one note: each unclosed bracket makes it read to the paragraph's end."""

    def run(state: StateInline, silent: bool) -> bool:
        if state.env.get("scanned", 0) > MAX_SCAN:
            return False
        done = rule(state, silent)
        if not done:
            state.env["scanned"] = state.env.get("scanned", 0) + state.posMax - state.pos
        return done

    return run


def _parser() -> MarkdownIt:
    parser = MarkdownIt("commonmark", {"html": False, "maxNesting": 100}).enable(["table", "strikethrough"])
    parser.inline.ruler.before("text", "long", _long_rule)
    parser.inline.ruler.before("link", "wiki", _wiki_rule)
    parser.inline.ruler.before("link", "mark", _mark_rule)
    parser.inline.ruler.at("link", _bounded(rules_inline.link))
    parser.inline.ruler.at("image", _bounded(rules_inline.image))
    parser.validateLink = lambda url: True  # type: ignore[method-assign]
    return parser


_PARSER = _parser()


class _Tree:
    """Builds one note's nodes. Every tag, attribute and address in the tree
    is written here; a token of any other kind leaves only its text."""

    def __init__(self, files: _Files, source: str):
        self.files, self.source = files, source
        self.env: dict[str, Any] = {}

    def blocks(self, text: str) -> list[Node]:
        return self._nodes(self._with_callouts(_PARSER.parse(text, self.env)))

    def _inline(self, text: str) -> Token:
        return _PARSER.parseInline(text, self.env)[0]

    def _with_callouts(self, tokens: list[Token]) -> list[Token]:
        """A quote that starts with `[!kind] Title` gets that title, or the
        kind, as a bold line before its paragraph."""
        out: list[Token] = []
        for token in tokens:
            out.append(token)
            if [t.type for t in out[-3:]] != ["blockquote_open", "paragraph_open", "inline"]:
                continue
            match = _CALLOUT_RE.match(token.content)
            if match:
                title = self._inline(match[2].strip() or match[1].strip().capitalize())
                rest = self._inline(token.content[match.end():])
                out[-2:] = [Token("strong_open", "strong", 1), title, Token("strong_close", "strong", -1), out[-2], rest]
        return out

    def _nodes(self, tokens: list[Token], in_link: bool = False) -> list[Node]:
        """`stack` holds, for every open token, where its kids go and whether
        that is inside a link. A token that makes no node of its own puts
        its kids into its parent's."""
        root: list[Node] = []
        stack = [(root, in_link)]
        for index, token in enumerate(tokens):
            kids, linked = stack[-1]
            if token.nesting == -1:
                stack.pop()
                _join(kids)
            elif token.nesting == 0:
                kids += self._content(token, tokens[max(index - 2, 0):index], linked)
            else:
                node = self._opened(token, linked)
                if node is not None:
                    kids.append(node)
                    kids, linked = node[2], linked or node[0] in ("a", "note")
                stack.append((kids, linked))
        _join(root)
        return root

    def _opened(self, token: Token, in_link: bool) -> list[Any] | None:
        if token.hidden:
            return None
        if token.type == "link_open":
            return None if in_link else self._link(str(token.attrGet("href") or ""))
        if token.type == "s_open":
            return ["del", {}, []]
        if token.tag not in TAGS:
            return None
        start = token.attrGet("start")
        if token.tag == "ol" and isinstance(start, int):
            return ["ol", {"start": start}, []]
        align = re.fullmatch(r"text-align:(left|center|right)", str(token.attrGet("style") or ""))
        return [token.tag, {"align": align[1]} if align else {}, []]

    def _link(self, href: str) -> list[Any] | None:
        if _WEB_RE.match(href):
            return ["a", {"href": href}, []]
        return self._note_link(self.files.note_for(href, False, self.source), [])

    def _note_link(self, found: tuple[str, str] | None, kids: list[Node]) -> list[Any] | None:
        if found is None:
            return None
        path, heading = found
        return ["note", {"path": path, **({"at": heading} if heading else {})}, kids]

    def _content(self, token: Token, before: list[Token], in_link: bool) -> list[Node]:
        """A leaf, or a paragraph's inside, which in a list item may start
        with a checkbox."""
        if token.type != "inline":
            return self._leaf(token, in_link)
        starts_item = [t.type for t in before] == ["list_item_open", "paragraph_open"]
        check = _CHECK_RE.match(token.content) if starts_item else None
        if check:
            rest = self._inline(token.content[check.end():])
            return [["check", {"done": check[1] != " "}, []], *self._nodes(rest.children or [])]
        return self._nodes(token.children or [], in_link)

    def _leaf(self, token: Token, in_link: bool) -> list[Node]:
        if token.type == "wiki":
            return self._wiki(token.content, bool(token.meta["embed"]), in_link)
        if token.type == "image":
            return self._image(str(token.attrGet("src") or ""), token.content, in_link)
        if token.type == "fence":
            return [self._fence(token)]
        if token.type == "code_block":
            return [["pre", {"lang": ""}, [token.content.removesuffix("\n")]]]
        if token.type == "code_inline":
            return [["code", {}, [token.content]]]
        if token.type in ("softbreak", "hardbreak"):
            return [["br", {}, []]]
        if token.type == "hr":
            return [["hr", {}, []]]
        return [token.content] if in_link else _with_urls(token.content)

    def _fence(self, token: Token) -> Node:
        lang = (token.info.split() or [""])[0]
        text = token.content.removesuffix("\n")
        if lang.lower() in OBSIDIAN_BLOCKS or lang.lower().startswith("ad-"):
            return ["gap", {"what": lang.lower()}, [text]]
        return ["pre", {"lang": lang}, [text]]

    def _wiki(self, raw: str, embed: bool, in_link: bool) -> list[Node]:
        parts = [part.rstrip("\\").strip() for part in raw.split("|")]
        target, alias = parts[0], "|".join(parts[1:])
        kind = posixpath.splitext(target.split("#", 1)[0])[1].lower()
        if embed and kind[1:] in OBSIDIAN_EMBEDS:
            return [["gap", {"what": kind[1:]}, [f"![[{raw}]]"]]]
        if embed and kind in IMAGE_TYPES:
            return self._picture(target, _alt(parts[1:]) or target, False)
        found = self.files.note_for(raw, True, self.source)
        shown = alias or _wiki_text(target, found)
        link = None if in_link else self._note_link(found, [shown])
        return [link or shown]

    def _image(self, src: str, alt: str, in_link: bool) -> list[Node]:
        alt = _alt(alt.split("|"))
        if _SCHEME_RE.match(src):
            shown = alt or src
            return [["a", {"href": src}, [shown]]] if _WEB_RE.match(src) and not in_link else [shown]
        path = unquote(src.partition("#")[0])
        kind = posixpath.splitext(path)[1].lower()
        if kind[1:] in OBSIDIAN_EMBEDS:
            return [["gap", {"what": kind[1:]}, [f"![{alt}]({src})"]]]
        if kind in IMAGE_TYPES:
            return self._picture(path, alt or path, True)
        link = None if in_link else self._note_link(self.files.note_for(src, False, self.source), [alt or path])
        return [link or alt or path]

    def _picture(self, target: str, alt: str, beside: bool) -> list[Node]:
        path = self.files.find(target, self.source, tuple(IMAGE_TYPES), beside)
        return [["image", {"path": path, "alt": alt}, []]] if path else [alt]


def _alt(parts: list[str]) -> str:
    """An image's text without the width Obsidian lets it end in."""
    return "|".join(part for part in parts if not _SIZE_RE.fullmatch(part)).strip()


def _wiki_text(target: str, found: tuple[str, str] | None) -> str:
    """How Obsidian shows a link without a text of its own: `Note > Part`."""
    if found and search_index.stem(found[0]).lower() == target.rsplit("/", 1)[-1].lower():
        return target
    return " > ".join(part.strip() for part in target.split("#") if part.strip()) or target


def _with_urls(text: str) -> list[Node]:
    if "://" not in text:
        return [text] if text else []
    parts = _BARE_URL_RE.split(text)
    return [["a", {"href": part}, [part]] if index % 2 else part for index, part in enumerate(parts) if part]


def _join(nodes: list[Node]) -> None:
    """The nodes with neighbouring strings made one and empty paragraphs
    left out."""
    out: list[Node] = []
    for node in nodes:
        if isinstance(node, str):
            if not node:
                continue
            if out and isinstance(out[-1], str):
                out[-1] += node
                continue
        elif node[0] == "p" and not node[2]:
            continue
        out.append(node)
    nodes[:] = out


def search(
    vault: Path, view: AccountView | None, interface: Interface | None, query: str, *,
    project: str | None = None, archive: bool = False, extra: Iterable[Extra] = (), limit: int = 40,
    scan: Scan | None = None,
) -> dict[str, Any]:
    """`results` (at most `limit`), whether there are `more`, and the names
    of the `projects` the viewer may see, which `project` can be.

    Every word of `query` is looked for from its start, all of them in one
    note, memory or Log line. `extra` holds memories from outside the vault
    as (id, title, where, text). `project` leaves only that project's folder
    and Log lines, `archive` adds the archive folder.

    Notes whose title or file name holds all the words come first, then the
    ones that say them most often for their length. That order never weighs
    a note against the rest of the vault, so hidden notes can't change it.
    Log lines follow, newest first; up to a quarter of `limit` is theirs.
    """
    words, projects = _Words(query), _projects(Path(vault), view, interface, scan)
    if not words.typed:
        return {"results": [], "more": False, "projects": projects}
    files, scope = _Files(Path(vault), view, scan), _Scope(interface, project, archive)
    logs = _log_lines(files, interface, words, project) if interface else []
    told = {entry.path for entry, _ in logs}
    texts = [_Text(scope.kind(page.path), page.path, page.title, posixpath.dirname(page.path), page.content)
             for page in _pages(files.vault, words, lambda path: (
                 path in files.known and path not in told and scope.covers(path) and not files.hidden(path)))]
    if not project:
        texts += [_Text("memory", *memory, in_vault=False) for memory in extra if words.are_in(memory[1], memory[3])]
    texts.sort(key=words.order)
    seen = (text for text in texts if not text.in_vault or files.readable(text.path))
    found = list(islice(seen, limit + 1))
    shown = found[:limit - min(len(logs), limit // 4)]
    lines = logs[:limit - len(shown)]
    return {
        "results": [_text_hit(text, words) for text in shown]
        + [_log_hit(entry, body, files, words) for entry, body in lines],
        "more": len(shown) < len(found) or len(lines) < len(logs),
        "projects": projects,
    }


def _projects(vault: Path, view: AccountView | None, interface: Interface | None, scan: Scan | None = None) -> list[str]:
    root = interface.folders.projects if interface else access.DEFAULT_PROJECTS_NOTES
    notes = access._project_notes(vault, root, scan)
    return sorted({search_index.stem(rel) for rel in notes if view is None or view.may(rel, "read")}, key=str.casefold)


@dataclass(frozen=True)
class _Text:
    """A note or memory that holds the words."""

    kind: str
    path: str
    title: str
    where: str
    content: str
    in_vault: bool = True

    @property
    def names(self) -> str:
        return f"{self.title}\n{search_index.stem(self.path)}" if self.in_vault else self.title


@dataclass(frozen=True)
class _Scope:
    """Which notes a search covers."""

    interface: Interface | None
    project: str | None
    archive: bool

    def covers(self, rel: str) -> bool:
        if self.interface and not self.archive and path_under(rel, self.interface.folders.archive.strip("/")):
            return False
        return not self.project or self._in_project(rel, folded(self.project.strip()))

    def _in_project(self, rel: str, name: str) -> bool:
        """A project's folder lies one or two folders below the projects'."""
        root = (self.interface.folders.projects if self.interface else access.DEFAULT_PROJECTS_NOTES).strip("/")
        folders = rel.split("/")[root.count("/") + 1:-1]
        return path_under(rel, root) and name in [folded(folder) for folder in folders[:2]]

    def kind(self, rel: str) -> str:
        return "memory" if self.interface and path_under(rel, self.interface.folders.memory.strip("/")) else "note"


class _Words:
    """The words of a typed query. Letters and digits make a word, as in the
    index; everything else only parts them."""

    def __init__(self, query: str):
        self.typed = list(dict.fromkeys(_WORD_RE.findall(query[:MAX_QUERY].lower())))[:MAX_WORDS]
        self._each = [_starting(word) for word in self.typed]
        longest_first = sorted(self.typed, key=len, reverse=True)
        self._any = re.compile("|".join(_starting(word).pattern for word in longest_first), re.IGNORECASE)

    def are_in(self, *texts: str) -> bool:
        return all(any(word.search(text) for text in texts) for word in self._each)

    def order(self, text: _Text) -> tuple[bool, float, str, str]:
        content = text.content.lower()
        said = sum(content.count(word) for word in self.typed)
        return not self.are_in(text.names), -said / (len(content) + 2000), text.title.casefold(), text.path

    def best_line(self, content: str) -> list[list[Any]]:
        """The first of the lines that hold the most words; the first line
        of the body when only the title holds any."""
        lines = content.splitlines()
        best, most = "", 0
        for line in lines:
            held = sum(1 for word in self._each if word.search(line))
            if held > most:
                best, most = line, held
                if held == len(self._each):
                    break
        if not most:
            _, start = lint.parse_frontmatter("\n".join(lines))
            best = next((line for line in lines[start:] if line.strip()), "")
        return self.marked(_LINE_START_RE.sub("", best, count=1).rstrip())

    def marked(self, line: str) -> list[list[Any]]:
        """Up to `MAX_LINE` characters around the first hit, as [text, is a hit]."""
        first = self._any.search(line)
        start = max(0, min((first.start() if first else 0) - MAX_LINE // 3, len(line) - MAX_LINE))
        end = start + MAX_LINE
        if start > 0:
            start = _word_start(line, start + len(CUT) + 1, first.start() if first else end)
        if end < len(line):
            end = _word_end(line, end - len(CUT) - 1, first.end() if first else start)
        line = f"{CUT + ' ' if start > 0 else ''}{line[start:end]}{' ' + CUT if end < len(line) else ''}"
        out, at = [], 0
        for hit in self._any.finditer(line):
            out += [[line[at:hit.start()], False], [hit[0], True]]
            at = hit.end()
        return [part for part in [*out, [line[at:], False]] if part[0]]


def _word_start(line: str, at: int, hit: int) -> int:
    """The first whole word at or after `at`, never past the hit."""
    space = line.find(" ", at - 1, hit)
    return at if space < 0 else space + 1


def _word_end(line: str, at: int, hit: int) -> int:
    """The end of the last whole word before `at`, never before the hit."""
    space = line.rfind(" ", hit, at + 1)
    return at if space < 0 else space


def _starting(word: str) -> re.Pattern[str]:
    """`word` at the start of a word, accents aside, as the index has it."""
    letters = "".join(f"[{_PLAIN.get(c, c)}{_ACCENTED.get(_PLAIN.get(c, c), '')}]" for c in word)
    return re.compile(rf"(?<![^\W_]){letters}", re.IGNORECASE)


def _pages(vault: Path, words: _Words, wanted: Callable[[str], bool]) -> list[search_index.Page]:
    """The `wanted` notes that hold the words."""
    try:
        with search_index.current_index(vault) as conn:
            return list(search_index.matching_pages(conn, words.typed, wanted))
    except (search_index.SearchIndexUnavailable, sqlite3.Error):
        return [page for page, _ in search_index.read_pages(vault)
                if wanted(page.path) and words.are_in(page.title, search_index.stem(page.path), page.content)]


def _log_lines(
    files: _Files, interface: Interface, words: _Words, project: str | None,
) -> list[tuple[logline.LogEntry, str]]:
    """The Log lines that hold the words, newest first, with the text each
    shows: for an account only those of its projects, as `recent_log` has it."""
    projects = {unicodedata.normalize(form, project.strip()) for form in ("NFC", "NFD")} if project else None
    if files.view is not None:
        own = files.view.projects(interface.folders.projects)
        projects = {name for name in own if not project or folded(name) == folded(project.strip())}
    found = []
    for entry in logline.read_log_lines(files.vault, interface, projects, LOG_DAYS, scan=files.scan):
        parsed = logline.parse_line(entry.line)
        body = parsed.body if parsed else entry.line.removeprefix("- ")
        if words.are_in(entry.project or "", body):
            found.append((entry, body))
    return found


def _text_hit(text: _Text, words: _Words) -> dict[str, Any]:
    return {"kind": text.kind, "path": text.path, "title": text.title, "where": text.where,
            "line": words.best_line(text.content)}


def _log_hit(entry: logline.LogEntry, body: str, files: _Files, words: _Words) -> dict[str, Any]:
    day = entry.date.isoformat()
    return {"kind": "log", "path": entry.path if files.readable(entry.path) else None, "title": day,
            "where": (entry.project or "").rsplit("/", 1)[-1], "line": words.marked(body), "date": day}
