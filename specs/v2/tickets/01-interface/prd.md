# 01 Interface

## Behaviour
The manifest gains `[notes] interface = "<vault-relative path>"`. A new `erudition/interface.py` loads that TOML into a typed `Interface`:

- `folders`: projects, areas, daily (path pattern, e.g. `Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md`), daily template, memory, archive, threads file.
- `locations`: glob → expected `type` (e.g. `01-Projects/*/{folder}.md` → `project`).
- `types.<name>`: required frontmatter fields, enum values, sections in order, optional sections, size tier.
- `tiers.<kind>`: ideal / caution / action in KB, for kinds that aren't note types (memory file, `MEMORY.md`, `CURRENT.md`, `CLAUDE.md`).
- `exempt`: paths lint and tiers skip.
- `log.sources`: allowed Log-line sources (`manual`, `auto:*` patterns).
- `memory`: `require_sessions`, `require_provenance` (bools).
- `render`: output paths for current, dashboard, installed.

`load_interface(vault, manifest)` returns `None` when the key is absent, raises `InterfaceError` with a one-line message when the file is missing or malformed. Callers turn that into a ⚠ line and carry on (fail open).

Format as built (clarified 2026-12-05): `[locations]` keys are globs, first match in file order wins; a segment's `{folder}` is the name of the folder holding it and `**` spans folders. `[exempt] paths = [...]`; a trailing `/` covers the folder and everything in it. `log.sources` are fnmatch patterns (`auto:session@*`). A type's `tier` names a `[tiers.*]` entry; `tier_for(kind)` falls back to a tier named like the kind. Wrong-shaped values also raise `InterfaceError`. Helpers for later tickets: `is_exempt`, `tier_for`, `daily_path(date)`, `daily_date(path)`, `log.allows(source)`.

## Non-goals
Configurable rule severities or per-rule toggles; a GUI; validating the human `.md` spec.

## Files
May touch: new `erudition/interface.py`, `erudition/manifest.py` (the `[notes]` key), new `tests/test_interface.py`, a fixture `tests/fixtures/vault/System/note-interface.toml`.
Must not touch: `bootstrap.py`, `doctor.py`.
