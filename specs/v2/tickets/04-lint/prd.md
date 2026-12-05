# 04 Lint

## Behaviour
`erudition lint [paths…] [--vault <dir>]` prints `level path: message` per finding, then `N errors, M warnings`; exit 1 if any error. No paths = the whole vault. Skips the archive and `exempt` paths.

Rules (from Eru's `System/Note-Interface.md`, plus L13):

| # | Rule | Level |
|---|---|---|
| L1 | Frontmatter has its type's required fields; enums valid; `repo:` is not an absolute path; a note in a mapped location with no/wrong `type` (warn during migration) | error / warn |
| L2 | `##` sections match the type's order (extras allowed after the last required) | warn |
| L3 | Size past caution / action | warn / error |
| L4 | Log line doesn't start with `- [[` | warn |
| L5 | Log line without a source tag, or `auto:` without `^id` | warn |
| L6 | Two notes share a basename (`README.md` exempt) | error |
| L7 | Wikilink or embed resolves to nothing | warn |
| L8 | Resource with no inbound links | warn |
| L9 | `Attachments/` non-image, or image nothing embeds | warn |
| L10 | `MEMORY.md` > 8 lines; memory rule without provenance tag; memory type not in the interface's list | warn |
| L11 | threads file > 5 lines | warn |
| L12 | `### Now` > 5 open items | warn |
| L13 | Project folder without `<P>.md` | warn |

Link resolution follows Obsidian: basename or path, `#heading` and `|alias` stripped, `![[…]]` embeds, non-md targets resolve to files; links inside fenced code and inline code ignored.

**At Stop:** run lint, write `.erudition/lint.json` (findings + per-file mtimes). If a file changed since the previous run has findings that weren't there before, the Stop envelope carries a `systemMessage` naming them (≤ 5, then "+N more"). Never blocks. The count line for `CURRENT.md` reads from `lint.json`.

## Non-goals
Auto-fix; per-rule toggles; linting the archive.

## Files
May touch: new `erudition/lint.py`, `erudition/cli.py`, `erudition/hooks.py`, new `tests/test_lint.py`, lint fixtures.
Must not touch: any vault file (lint writes only `.erudition/lint.json`).
