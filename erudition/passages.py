"""The parts of a markdown text: its passages, its outline and one section. Text in, records out: no file is read.

Lines are counted from 1 and end at `\\n`. What is a heading is what `lint.parse_note` takes for one, without those
inside a closed `<!-- -->` or `%% %%` comment. It is read here anew, since `lint` takes long to load and a hook loads
this module; `tests/test_passages.py` holds the two together."""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_right
from itertools import accumulate
from typing import NamedTuple

_FENCE_RE = re.compile(r"\s*(```|~~~)")
_HEADING_RE = re.compile(r"(#{1,6})\s")
_INLINE_CODE_RE = re.compile(r"`+[^`\n]*`+")
_COMMENTS = (("<!--", "-->"), ("%%", "%%"))
_LINES_RE = re.compile(r"[Ll](\d{1,9})-[Ll]?(\d{1,9})")
_WIKILINK_RE = re.compile(r"!?\[\[([^\[\]]*)\]\]")
_LINK_RE = re.compile(r"!?\[([^\[\]]*)\]\((?:[^\[\]()]|\([^\[\]()]*\))*\)")
_EMPHASIS_RE = re.compile(r"[*`]|~~|==")
_UNDERSCORES_RE = re.compile(r"_+")
_MARKS_RE = re.compile(r"(?:#{1,6}\s+)+")
_ITEM_RE = re.compile(r"(?:[-*+]|\d{1,9}[.)])(?:\s|$)")
_QUOTE_RE = re.compile(r"(?:\s*>[ \t]?)+")
_RULE_RE = re.compile(r"([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_HEADING_OR_RULE_RE = re.compile(r"#{1,6}(?:\s|$)|" + _RULE_RE.pattern)
_NO_BLANK_RE = re.compile(r"[^ ]")

LIMIT = 1200
OUTLINE_LIMIT = 4000
_SHARE = 3
_HEAD_SHOWN = 600
_LONG_SECTION = 1500
_BEGINNING = 80
_TITLE_SHOWN = 200
_STEP = 200
_WITHIN_A_LINE = 1 << 30


class Passage(NamedTuple):
    """`headings`: those above the passage, from the top. `first` and `last`: its lines. `text`: as it stands."""

    headings: tuple[str, ...]
    first: int
    last: int
    text: str


class Entry(NamedTuple):
    """A heading of the outline, with all below it: `first` and `last` are the section's lines, `chars` its length.
    `beginnings`: of a long section without headings of its own, where each item, row of a table or paragraph begins,
    as its line and its first characters. The head of a note has the level 0 and no title."""

    level: int
    title: str
    first: int
    last: int
    chars: int
    beginnings: tuple[tuple[int, str], ...] = ()


class Outline(NamedTuple):
    """`chars`: the length of the text. `head`: what stands before the first heading, and `head_text` what of it the
    outline shows: all of it, or its first lines. `sections`: every heading, in order."""

    chars: int
    head: Entry | None
    head_text: str
    sections: tuple[Entry, ...]

    def as_text(self) -> str:
        """The outline for a reader: at most a third of the text and `OUTLINE_LIMIT` characters, of which the head gets
        at most half. What doesn't fit are the beginnings first, then the deepest headings. A last line says how many
        aren't shown, also where it is over the third."""
        room = min(OUTLINE_LIMIT, self.chars // _SHARE)
        head = _head_lines(self, room // 2)
        shown, left_out = _shown(self, head, room)
        if left_out:
            begun = sum(len(one.beginnings) for one in (*self.sections, *([self.head] if self.head else [])))
            shown, left_out = _shown(self, head, room - len(f"\n({_counted(len(self.sections), begun)} shown)"))
            shown.append(f"({left_out} shown)")
        return "\n".join(shown)


def _heading_line(one: Entry) -> str:
    title = one.title if len(one.title) <= _TITLE_SHOWN else f"{one.title[:_TITLE_SHOWN - 1]}…"
    return f"L{one.first}-{one.last} {'#' * one.level} {title} ({one.chars:,})"


def _begun_line(line: int, begun: str) -> str:
    return f"  L{line} {begun}"


def _head_lines(outline: Outline, room: int) -> str:
    """The head as it is shown in `room` characters. Where it isn't all there, a line says which lines hold it, also
    when that line alone is longer."""
    head, text = outline.head, outline.head_text
    if not head or head.chars <= _HEAD_SHOWN and len(text) <= room:
        return text
    said = f"… (the head is L{head.first}-{head.last}, {head.chars:,} character{'' if head.chars == 1 else 's'})"
    fits = max(room - len(said) - 1, 0)
    if len(text) > fits:
        at = text.rfind("\n", 0, fits + 1)
        text = text[:at if at >= 0 else fits].rstrip()
    return f"{text}\n{said}" if text else said


def _counted(headings: int, beginnings: int) -> str:
    """How many are left out, as the words before "shown"."""
    counts = [(headings, "heading"), (beginnings, "beginning")]
    words = " and ".join(f"{count:,} {what}{'' if count == 1 else 's'}" for count, what in counts if count)
    return words and f"{words} {'isn' if headings + beginnings == 1 else 'aren'}'t"


def _shown(outline: Outline, head: str, room: int) -> tuple[list[str], str]:
    """The lines of the outline that `room` characters hold, `head` first, and what of it they leave out, as words."""
    used = len(head) + 1 if head else 0
    sections = outline.sections
    lines: dict[int, str] = {}
    for i in sorted(range(len(sections)), key=lambda i: sections[i].level):
        line = _heading_line(sections[i])
        if used + len(line) > room:
            break
        used += len(line) + 1
        lines[i] = line
    everyone = ([(-1, outline.head)] if outline.head else []) + list(enumerate(sections))
    all_begun = sorted((nth, i) for i, one in everyone for nth in range(len(one.beginnings)))
    begun: dict[int, int] = {}
    if len(lines) == len(sections):
        ones = dict(everyone)
        for nth, i in all_begun:
            cost = len(_begun_line(*ones[i].beginnings[nth])) + 1
            if used + cost - 1 > room:
                break
            used += cost
            begun[i] = nth + 1
    shown = [head] if head else []
    for i, one in everyone:
        if i >= 0:
            if i not in lines:
                continue
            shown.append(lines[i])
        shown += [_begun_line(*beginning) for beginning in one.beginnings[:begun.get(i, 0)]]
    return shown, _counted(len(sections) - len(lines), len(all_begun) - sum(begun.values()))


class Place(NamedTuple):
    """Where a section stands: the headings down to its own, and its lines."""

    headings: tuple[str, ...]
    first: int
    last: int


class Found(NamedTuple):
    """What a name stands for. `text` is the section, when the name fits one place only."""

    places: tuple[Place, ...]
    text: str | None


class _Text:
    """A text by its lines, without their line ends, and where each one starts."""

    def __init__(self, text: str) -> None:
        self.text = text
        raw = text.split("\n")
        self.starts = list(accumulate((len(line) + 1 for line in raw), initial=0))
        if raw[-1] == "":
            raw.pop()
        self.lines = [line[:-1] if line.endswith("\r") else line for line in raw]
        self.headings = _headings(self.lines) if "#" in text else []

    def slice(self, first: int, last: int) -> str:
        """The lines `first` to `last`, counted from 0, as they stand."""
        return self.text[self.starts[first]:self.starts[last] + len(self.lines[last])]

    def trimmed(self, start: int, end: int) -> tuple[int, int] | None:
        """The lines from `start` to before `end` without the empty ones at both ends."""
        while start < end and not self.lines[start].strip():
            start += 1
        while end > start and not self.lines[end - 1].strip():
            end -= 1
        return (start, end - 1) if start < end else None


def _body_start(lines: list[str]) -> int:
    """The first line after the front matter, as `lint.parse_frontmatter` finds it."""
    if not lines or lines[0].strip() != "---":
        return 0
    return next((i + 1 for i in range(1, len(lines)) if lines[i].strip() in ("---", "...")), 0)


def _unclosed(title: str) -> str:
    """A title without the `#` that close it, as `lint` reads it."""
    return title.rstrip().rstrip("#").rstrip()


def _headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """Each heading's line, counted from 0, its level and its title as written."""
    body = _body_start(lines)
    found: list[tuple[int, int, str]] = []
    hidden: list[tuple[int, int]] = []
    opened: dict[str, int] = {}
    fence = None
    for i, line in enumerate(lines):
        if "```" in line or "~~~" in line:
            mark = _FENCE_RE.match(line)
            if mark and fence in (None, mark[1]):
                fence = None if fence else mark[1]
                continue
        if fence:
            continue
        if i < body:
            continue
        if line.startswith("#"):
            prose = _INLINE_CODE_RE.sub(lambda m: " " * len(m[0]), line) if "`" in line else line
            if prose.startswith("#") and (match := _HEADING_RE.match(prose)):
                found.append((i, len(match[1]), _unclosed(line[match.end(1):].strip())))
        if "%%" in line or "<!--" in line or "-->" in line:
            _comments(line, i, opened, hidden)
    if not hidden:
        return found
    inside: set[int] = set()
    covered = 0
    for first, last in sorted(hidden):
        inside.update(range(max(first, covered) + 1, last + 1))
        covered = max(covered, last)
    return [one for one in found if one[0] not in inside]


def _comments(line: str, i: int, opened: dict[str, int], hidden: list[tuple[int, int]]) -> None:
    """Notes in `hidden` the comments that close on line `i`, and in `opened` the one it leaves open. A comment opens
    only at the start of a line: further in, a heading ends the paragraph that holds it, so it would hide none."""
    start = len(line) - len(line.lstrip())
    for opening, closing in _COMMENTS:
        if opening in opened:
            if closing in line:
                hidden.append((opened.pop(opening), i))
        elif not opened and line.startswith(opening, start) and closing not in line[start + 2:]:
            opened[opening] = i


def _parts(text: _Text) -> list[tuple[tuple[str, ...], int, int]]:
    """The head and each heading's own text: the headings above it, its first line and the line after its last."""
    parts: list[tuple[tuple[str, ...], int, int]] = []
    path: list[tuple[int, str]] = []
    headings = text.headings
    starts = [line for line, _, _ in headings] + [len(text.lines)]
    if starts[0] > 0:
        parts.append(((), 0, starts[0]))
    for (line, level, title), end in zip(headings, starts[1:], strict=True):
        while path and path[-1][0] >= level:
            path.pop()
        path.append((level, title))
        parts.append((tuple(one for _, one in path), line, end))
    return parts


def _is_below_a_header(line: str) -> bool:
    """Whether this is the second line of a table, which alone makes one of the line above it."""
    return "|" in line and "-" in line and not line.strip("|-: \t")


def _column(before: str) -> int:
    return len(before.expandtabs(4))


def _survey(lines: list[str], start: int, end: int, tables_whole: bool = True) -> tuple[list[int], list[int], list[int]]:
    """The lines from `start` to before `end` that aren't empty, and of each one how a cut before it would rank by what
    it is (0 after an empty line, 1 an item of a list or a row of a table, 2 any other) and in how many things that stay
    whole it stands together with the line before it: code blocks, list items with what belongs to them, quotes and,
    with `tables_whole`, tables. A line right below such a thing that isn't marked as part of it belongs to it only where
    it goes on with a paragraph, and what begins inside one ends with it. No paragraph is open behind a heading, a rule,
    a table, a code block, also one by its indent alone, and a comment."""
    numbers: list[int] = []
    kinds: list[int] = []
    edges = [0] * (end - start + 2)
    items: list[tuple[int, int, int, int]] = []
    fence = quote_start = table_start = None
    fence_start = fence_quotes = table_quotes = quotes_before = 0
    last = comment_end = start
    after_an_empty_line = True
    in_a_paragraph = in_a_table = in_a_comment = False

    def close(first: int) -> None:
        if last > first:
            edges[first + 1 - start] += 1
            edges[last + 1 - start] -= 1

    for i in range(start, end):
        line = lines[i]
        bare = line.lstrip()
        if not bare:
            after_an_empty_line = True
            if fence and fence_quotes:
                close(fence_start)
                fence = None
            if not fence:
                if quote_start is not None:
                    close(quote_start)
                    quote_start = None
                if table_start is not None:
                    close(table_start)
                    table_start = None
                while items and items[-1][1]:
                    close(items.pop()[2])
            continue
        indent = len(line) - len(bare)
        quotes, content, inner, empty, quote_end = 0, bare, indent, False, 0
        if bare[0] == ">" and (prefix := _QUOTE_RE.match(line)):
            quotes, content = prefix[0].count(">"), line[prefix.end():].lstrip()
            quote_end = prefix.end()
            inner = len(line) - quote_end - len(content)
            empty = not content
        if fence and quotes < fence_quotes:
            close(fence_start)
            fence = None
        sign = content[:1]
        row = sign == "|"
        kind = 0 if after_an_empty_line else 2
        goes_on = in_a_paragraph and kind != 0
        is_inside = quotes == quotes_before and (not items or quotes != items[-1][1] or inner > items[-1][0])
        rule = bool(sign) and sign in "-*_" and _RULE_RE.match(content) is not None
        marked = _ITEM_RE.match(content) if sign and sign in "-*+0123456789" and not rule else None
        item = marked is not None
        if kind and (item or row):
            kind = 1
        numbers.append(i)
        kinds.append(kind)
        after_an_empty_line = empty and not fence
        mark = _FENCE_RE.match(content) if sign and sign in "`~" else None
        if fence:
            last = i
            if mark and mark[1] == fence and quotes == fence_quotes:
                close(fence_start)
                fence = None
            continue
        if table_start is not None and (not row or quotes != table_quotes):
            close(table_start)
            table_start = None
        said = content[marked.end():].lstrip() if marked else content
        in_a_comment = in_a_comment and is_inside
        comments = in_a_comment or said.startswith("<!--")
        parts = comments or not said or bool(mark) or said[0] in "#-*_" and _HEADING_OR_RULE_RE.match(said) is not None
        in_a_table = is_inside and not (item or parts) and (in_a_table and kind != 0 or goes_on and _is_below_a_header(content))
        underlines = goes_on and is_inside and sign == "=" and not content.rstrip().strip("=")
        is_of_them = quotes <= quotes_before and (
            not items or items[-1][1] >= quotes and (items[0][1] >= quotes or indent > items[0][0]))
        lazy = goes_on and is_of_them and not (item or parts)
        quotes_before = quotes_before if lazy else quotes
        if quote_start is not None and not (quotes or lazy):
            close(quote_start)
            quote_start = None
        if items and not lazy:
            while items:
                deep, held, first, _ = items[-1]
                if quotes == held and (inner > deep or empty) or quotes > held and (held or indent > deep):
                    break
                items.pop()
                close(first)
                if quote_start is not None and quote_start > first:
                    close(quote_start)
                    quote_start = None
                if table_start is not None and table_start > first:
                    close(table_start)
                    table_start = None
        begins = len(line) - len(content)
        is_code = False
        if not goes_on and (inner > 3 or "\t" in line[quote_end:begins]):
            holder = items[-1][3] if items and items[-1][1] == quotes else _column(line[:quote_end].rstrip()) + 1 if quotes else 0
            is_code = _column(line[:begins]) > holder + 3
        last = i
        if quotes and quote_start is None:
            quote_start = i
        if row and tables_whole and table_start is None:
            table_start, table_quotes = i, quotes
        if marked and not (is_code or in_a_comment):
            behind, text_at = _column(line[:begins + marked.end()].rstrip()) + 1, _column(line[:len(line) - len(said)])
            is_code = text_at > behind + 3
            items.append((inner, quotes, i, text_at if said and not is_code else behind))
        in_a_paragraph = not (parts or in_a_table or underlines or is_code)
        if comments and not in_a_comment:
            while comment_end < end and (comment_end < i or "-->" not in lines[comment_end]):
                comment_end += 1
        in_a_comment = comments and i < comment_end < end
        if mark:
            fence, fence_start, fence_quotes = mark[1], i, quotes
    for opened in (fence_start if fence else None, quote_start, table_start, *(first for _, _, first, _ in items)):
        if opened is not None:
            close(opened)
    depth = list(accumulate(edges))
    return numbers, kinds, [depth[i - start] for i in numbers]


def _chunks(line: str) -> list[tuple[int, int]]:
    """A long line in runs of whole words, of up to `_STEP` characters or one longer word, without the blanks between."""
    spaced = line.replace("\t", " ")
    length = len(spaced.rstrip())
    found: list[tuple[int, int]] = []
    at = length - len(spaced[:length].lstrip(" "))
    while at < length:
        end = length
        if length - at > _STEP:
            end = spaced.rfind(" ", at + 1, at + _STEP + 1)
            if end < 0:
                end = spaced.find(" ", at + _STEP)
                end = length if end < 0 else end
            while spaced[end - 1] == " ":
                end -= 1
        found.append((at, end))
        word = _NO_BLANK_RE.search(spaced, end)
        at = word.start() if word else length
    if found and found[0][1] <= LIMIT:
        found[0] = (0, found[0][1])
    return found


def _atoms(text: _Text, start: int, end: int) -> tuple[list[int], list[int], list[int], list[int]]:
    """The smallest pieces of the lines `start` to `end`: of each one its line, where it starts and ends in the text,
    and the rank of the place before it: the lower, the sooner a cut goes there. Empty lines come first, then items of a
    list and rows of a table, then line ends, then spaces in a long line; and whatever stays whole ranks behind what
    stands outside of it."""
    lines, starts = text.lines, text.starts
    numbers, kinds, depths = _survey(lines, start, end)
    ranks = [depth * 3 + kind for kind, depth in zip(kinds, depths, strict=True)]
    if all(len(lines[i]) <= LIMIT for i in numbers):
        return numbers, [starts[i] for i in numbers], [starts[i] + len(lines[i]) for i in numbers], ranks
    of_line: list[int] = []
    begins: list[int] = []
    ends: list[int] = []
    of_piece: list[int] = []
    for i, rank in zip(numbers, ranks, strict=True):
        for nth, (first, last) in enumerate(_chunks(lines[i]) if len(lines[i]) > LIMIT else [(0, len(lines[i]))]):
            of_line.append(i)
            begins.append(starts[i] + first)
            ends.append(starts[i] + last)
            of_piece.append(_WITHIN_A_LINE if nth else rank)
    return of_line, begins, ends, of_piece


def _may_cut(begins: list[int], ends: list[int], ranks: list[int]) -> bytearray:
    """Whether a cut may go before each piece: only where the unit around that place, which the nearest places of a
    lower rank bound, is too long to stay whole."""
    may = bytearray(len(ranks))
    unended: list[tuple[int, int, list[int]]] = [(-1, 0, [0])]
    for at in range(1, len(ranks) + 1):
        rank = ranks[at] if at < len(ranks) else -1
        while unended[-1][0] > rank:
            _, unit_start, places = unended.pop()
            if ends[at - 1] - begins[unit_start] > LIMIT:
                for place in places:
                    may[place] = 1
        top = unended[-1]
        if top[0] == rank:
            top[2].append(at)
        else:
            unended.append((rank, top[2][-1], [at]))
    return may


def _pieces(text: _Text, start: int, end: int) -> list[tuple[int, int, int, int]]:
    """The passages of one part: first and last line, and where each starts and ends in the text. Neighbours are
    joined while they stay within `LIMIT`."""
    of_line, begins, ends, ranks = _atoms(text, start, end)
    may = _may_cut(begins, ends, ranks)
    found = []
    at, count = 0, len(of_line)
    while at < count:
        fitting = bisect_right(ends, begins[at] + LIMIT, at)
        after = count
        if fitting < count:
            after = may.rfind(1, at + 1, fitting + 1)
            after = at + 1 if after < 0 else after
        found.append((of_line[at], of_line[after - 1], begins[at], ends[after - 1]))
        at = after
    return found


def _ends(headings: list[tuple[int, int, str]], lines: int) -> list[int]:
    """For each heading the line after its section: the next heading of its level or a higher one."""
    ends = [lines] * len(headings)
    open_ones: list[int] = []
    for i, (line, level, _) in enumerate(headings):
        while open_ones and headings[open_ones[-1]][1] >= level:
            ends[open_ones.pop()] = line
        open_ones.append(i)
    return ends


def _beginnings(text: _Text, start: int, end: int) -> tuple[tuple[int, str], ...]:
    """Where each item, row or paragraph of the lines `start` to `end` begins: what stays whole gives one."""
    found = []
    for i, kind, depth in zip(*_survey(text.lines, start, end, tables_whole=False), strict=True):
        begun = text.lines[i].strip()
        if not depth and kind != 2 and begun.strip("|-:> \t"):
            found.append((i + 1, begun if len(begun) <= _BEGINNING else f"{begun[:_BEGINNING - 1]}…"))
    return tuple(found)


def _head(text: _Text, end: int) -> tuple[Entry | None, str]:
    """The head of the note before the line `end`, and what the outline shows of it: all of it, or as many of its first
    lines as `_HEAD_SHOWN` characters hold."""
    if not (lines := text.trimmed(0, end)):
        return None, ""
    first, last = lines
    chars = len(text.slice(first, last))
    after = last + 1
    if chars > _HEAD_SHOWN:
        fits = first
        while len(text.slice(first, fits)) <= _HEAD_SHOWN:
            fits += 1
        after = max(fits, first + 1)
    shown = "\n".join(text.lines[first:after]).rstrip()
    if chars > _HEAD_SHOWN:
        shown = shown[:_HEAD_SHOWN].rstrip()
    beginnings = _beginnings(text, after, last + 1) if chars > _LONG_SECTION else ()
    return Entry(0, "", first + 1, last + 1, chars, beginnings), shown


def outline(text: str) -> Outline:
    """The headings of `text` with their sections, and its head. `Outline.as_text` is what a reader gets."""
    whole = _Text(text)
    headings, lines = whole.headings, whole.lines
    head, head_text = _head(whole, headings[0][0] if headings else len(lines))
    sections = []
    for i, ((line, level, title), end) in enumerate(zip(headings, _ends(headings, len(lines)), strict=True)):
        last = end - 1
        while last > line and not lines[last].strip():
            last -= 1
        chars = whole.starts[last] + len(lines[last]) - whole.starts[line]
        leaf = i + 1 == len(headings) or headings[i + 1][1] <= level
        beginnings = _beginnings(whole, line + 1, end) if leaf and chars > _LONG_SECTION else ()
        sections.append(Entry(level, title, line + 1, last + 1, chars, beginnings))
    return Outline(len(text), head, head_text, tuple(sections))


def cut(text: str) -> list[Passage]:
    """The passages of `text` in order. Together they hold every line that isn't empty, once."""
    whole = _Text(text)
    found = []
    for headings, start, end in _parts(whole):
        if not (lines := whole.trimmed(start, end)):
            continue
        first, last = lines
        if len(part := whole.slice(first, last)) <= LIMIT:
            found.append(Passage(headings, first + 1, last + 1, part))
            continue
        found += [Passage(headings, first + 1, last + 1, text[begins:ends])
                  for first, last, begins, ends in _pieces(whole, first, last + 1)]
    return found


def _plain(title: str) -> str:
    """A heading as names are compared: without case, emphasis, links and numbers of spaces. One of signs alone is
    compared as written."""
    written = title = unicodedata.normalize("NFC", title)
    if "[" in title:
        title = _LINK_RE.sub(r"\1", _WIKILINK_RE.sub(lambda m: m[1].rsplit("|", 1)[-1], title))
    title = _EMPHASIS_RE.sub("", title)
    if "_" in title:
        title = _UNDERSCORES_RE.sub(_inside_a_word, title)
    return " ".join((title.strip() and title or written).split()).casefold()


def _inside_a_word(run: re.Match[str]) -> str:
    text, start, end = run.string, run.start(), run.end()
    return run[0] if start and text[start - 1].isalnum() and end < len(text) and text[end].isalnum() else ""


def _wanted(name: str) -> set[str]:
    """What `name` may stand for: as it is or without closing `#`, read whole or part by part."""
    forms = set()
    for one in (str, _unclosed):
        forms.add(_plain(one(name)))
        forms.add(" > ".join(_plain(one(part)) for part in name.split(" > ")))
    return forms - {""}


def _path_ends(wanted: str, above: set[int], own: str) -> set[int]:
    """Where in `wanted` a path may end with the heading `own`: one that begins with it, or goes on with it behind ` > `
    where one of the headings above it ended, which is `above`. A title may hold that sign itself."""
    begins = [0, *(end + 3 for end in above if wanted.startswith(" > ", end))]
    return {begin + len(own) for begin in begins if own and wanted.startswith(own, begin)}


def section(text: str, name: str) -> Found | None:
    """The section with the heading `name` and all below it. `A > B` names B under A. `L41-58` names lines, as many of
    them as the text has, or a heading where it has none of them. A name that fits several gives their places, one that
    fits none gives nothing. The marks of a heading before a name count only if a heading has them in its title."""
    whole = _Text(text)
    headings, lines = whole.headings, whole.lines
    if named := _LINES_RE.fullmatch(name.strip()):
        first, last = int(named[1]) - 1, min(int(named[2]), len(lines)) - 1
    if named and 0 <= first <= last:
        at = bisect_right(headings, first, key=lambda one: one[0])
        above_it: list[str] = []
        level_above = 7
        for _, level, title in reversed(headings[:at]):
            if level < level_above:
                above_it.append(title)
                level_above = level
        return Found((Place(tuple(reversed(above_it)), first + 1, last + 1),), whole.slice(first, last))
    if not (wanted := [*_wanted(name)]):
        return None
    plains: dict[str, str] = {}
    places = []
    path: list[tuple[int, str, list[set[int]]]] = []
    nothing: list[set[int]] = [set() for _ in wanted]
    for (line, level, title), end in zip(headings, _ends(headings, len(lines)), strict=True):
        while path and path[-1][0] >= level:
            path.pop()
        plain = plains.get(title)
        if plain is None:
            plain = plains[title] = _plain(title)
        above = path[-1][2] if path else nothing
        here = [_path_ends(one, ends, plain) for one, ends in zip(wanted, above, strict=True)]
        if any(len(one) in ends for one, ends in zip(wanted, here, strict=True)):
            end -= 1
            while end > line and not lines[end].strip():
                end -= 1
            places.append(Place((*(up for _, up, _ in path), title), line + 1, end + 1))
        path.append((level, title, [ends | more for ends, more in zip(above, here, strict=True)] if any(here) else above))
    if not places:
        marks = _MARKS_RE.match(name.strip())
        return section(text, name.strip()[marks.end():]) if marks else None
    one = places[0]
    return Found(tuple(places), whole.slice(one.first - 1, one.last - 1) if len(places) == 1 else None)
