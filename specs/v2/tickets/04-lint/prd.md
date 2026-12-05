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

As built (clarified 2026-12-05):
- Output is `level path: Lnn message`. Exit 2 (not 1) when the manifest or interface can't be read; "Lint is off" and exit 0 without one. Paths may be absolute, relative to the current folder, or vault-relative.
- L1: an absolute `repo:` is a **warn** (a migration item, like a typeless note). A note with no or the wrong `type` in a mapped location gets that one L1 warn and none of its type's rules (L1 required/enum, L2, L3) until it's migrated.
- L6 counts only linted files: archive, exempt paths and rendered files don't collide (so the root `CLAUDE.md` and an exempt copy are fine).
- L7 resolution covers every file in the vault, archive included; L8/L9 inbound links count links from the archive too. Markdown `![](path)` embeds count for L9.
- L10 provenance follows `memory.require_provenance`; the memory-type check uses `memory.types` (empty = no check). Memory-folder files use the `memory` / `MEMORY.md` tiers.
- Stop skips the lint entirely when no file's mtime changed since `lint.json`. A size finding stays "the same" while it stays at the same level, so a growing file doesn't re-alert every turn.
- Whole-vault lint on Eru: ~185 ms (2026-12-05, 272 notes).

## Non-goals
Auto-fix; per-rule toggles; linting the archive.

## Files
May touch: new `erudition/lint.py`, `erudition/cli.py`, `erudition/hooks.py`, new `tests/test_lint.py`, lint fixtures.
Must not touch: any vault file (lint writes only `.erudition/lint.json`).
