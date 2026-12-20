# 02 design-system: eval

- **Claude-runs:** `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n auto tests/test_themes*.py`: for `ridge`, for each of the six swatches and for 200 random accents and canvases, in both appearances, every pair in `TEXT_ON` passes 4.5:1 and every pair in `SHAPES_ON` 3:1, the new roles included. Shown failing once with a role's derivation broken.
- **Claude-runs:** `python scripts/palette_check.py`: the five bar colours, on canvas and on panel, in both appearances, stay apart (ΔE ≥ 12 between neighbours in the bar's order) under simulated protanopia, deuteranopia and tritanopia; it prints the table and exits non-zero on a miss.
- **Claude-runs:** a kept setting naming `paper`, `slate`, `moss`, `dusk` or `erudition` loads as `ridge`; a vault theme file written for 0.17 (with `contextSetup` set) loads, draws, and carries one note.
- **Claude-runs:** the built wheel contains the three WOFF2 files and their licences; a page load in Playwright with the network blocked shows the three faces applied (`document.fonts.check`).
- **Claude-runs:** static serving: a file in a subfolder is served with its type; `../ui.py`, an absolute path, an unlisted extension and a symlink pointing out of the folder are each refused (tests written first).
- **Claude-runs:** the full suite and `ui_check` pass on the 0.17 views with `ridge` as the look (the aliases hold).
- **Claude-runs:** the `design-system` lint on `DESIGN.md` passes; every token in `tokens.css` appears in `DESIGN.md`.
- **User-checks:** the user reads `DIRECTION.md`'s thesis and ask-first list.

Done when the checks pass and the user has accepted `DIRECTION.md`.
