# 04 passages

A module that cuts a note into passages, draws its outline, and gives back one section. It reads no file and knows no vault: text in, records out.

## Why

07 searches passages and opens long notes as outlines, and 09 gives the same outline for Claude Code's Read. Both need one answer to "what are the parts of this note".

## Behaviour

1. **`cut(text)`** gives the passages in order. Each has its headings from the top (`("Launch", "Order")`), its first and last line, and its text as it stands in the note, letter for letter. Together they hold every line that isn't empty, once.
2. **Where it cuts:** at headings first; a part over 1,200 characters at empty lines, then between list items or rows of a table, then at line ends, and a single longer line at a space. Neighbours under the same heading are joined while they stay under 1,200. A code block, a list item with what belongs to it and a callout stay whole when they fit, a code block inside a callout too. A line right below such an item or callout, with no empty line between, belongs to it only where it goes on with a paragraph, and what begins inside one ends with it. No paragraph is open behind a heading (also one by its underline), a rule in any form, a table, a code block (also one by its indent), a comment and an item without words.
   **Where this leaves markdown:** a line that begins with a number and a dot begins an item also right below text, where markdown allows that for 1 alone. A table without a bar at the start of its rows is text, so it can be cut between them. HTML other than a comment counts as text.
3. **The head of the note** (the front matter and what stands before the first heading) is a passage of its own.
4. **`outline(text)`** gives, in order, each heading with its level, first and last line and number of characters. A section over 1,500 characters without headings of its own also gets the beginnings of its items or paragraphs, 80 characters each. The note's head stands in it whole up to 600 characters.
5. **The outline as text** is at most a third of the note and at most 4,000 characters. When it would be longer, the beginnings go first, then the deepest headings, and a line says how many aren't shown. In a short note the head gives way before headings do: it gets at most half of that room. The line that says what isn't shown always stands, also where it alone is over the third.
6. **`section(text, name)`** gives the section with that heading and all below it, headings compared without case, emphasis, links and numbers of spaces. `A > B` names B under A, also when a title holds ` > ` itself, `L41-58` names lines, or a heading of that name where the note has no such lines. A name that fits several gives all their places instead of a text; one that fits none gives nothing.
7. **Headings in code blocks, front matter and comments are none.** What `lint.parse_note` takes for a heading is one here.
8. **Time grows with the length:** a note of 1 MB in at most one second of computing on the owner's Mac, whatever is in it.

## Non-goals

Ranking, the index, accounts, any other format than markdown, and the meaning of a text.

## Edge cases

An empty text; only front matter; no heading at all; a heading twice in one note; levels that jump from 1 to 4; 5,000 headings; a code block that is never closed; `\r\n`; no line break at the end; a line of 1 MB; a table of 3,000 rows; headings that are links or only an emoji; underlined headings (`===`), as `lint` takes them; letters that take two code units.

## Files

**May touch:** `erudition/passages.py` (new), `tests/test_passages.py` (new), `specs/v27/`.
**Must not touch:** every other file below `erudition/`, `README.md`, `specs/board.md`.

## Depends on

Nothing.
