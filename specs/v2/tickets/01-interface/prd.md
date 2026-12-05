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

## Non-goals
Configurable rule severities or per-rule toggles; a GUI; validating the human `.md` spec.

## Files
May touch: new `erudition/interface.py`, `erudition/manifest.py` (the `[notes]` key), new `tests/test_interface.py`, a fixture `tests/fixtures/vault/System/note-interface.toml`.
Must not touch: `bootstrap.py`, `doctor.py`.
