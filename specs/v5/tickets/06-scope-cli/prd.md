# 06 scope-cli

**Goal:** three commands make a scope's life cycle quick and visible: start one, see exactly what it can see, and take its record with you when it ends.

## erudition scope add <Name> [--config-dir PATH] [--vault PATH]

- The scope key is `<name>` lowercased. Display and folder name keep the given case.
- Appends `[scopes.<name>]` to the manifest with `notes = ["01-Projects/<Name>", "00-Inbox/<Name>"]` and `config_dir`, which defaults to `~/.claude-<name>/.claude`. Comments and formatting in the rest of the manifest are preserved: text append, not a TOML round-trip.
- Creates `01-Projects/<Name>/<Name>.md` from the interface's project template, with title and frontmatter filled as the template expects, and `00-Inbox/<Name>/.gitkeep`.
- Validates the result with `load_manifest` (01's checks). On failure, the manifest is restored and nothing is created.
- Prints the next step: `erudition bootstrap --scope <name>` on each machine.
- Running it twice prints `Scope '<name>' already exists.` and exits 0 without changes. An existing `01-Projects/<Name>/` folder without a scope block is adopted: the block is written, and existing notes are left alone.

## erudition scope show <name>

- Prints: notes folders with file counts, shared entries with file counts, projects (`Scope.projects`), `config_dir` for this host, and whether that folder exists.
- File counts are of `.md` files only. Nothing else about file contents is printed.
- An unknown name prints the `ScopeError` message and exits 1.

## erudition scope export <name> --out DIR

- `DIR` must not exist, or must be empty, and must not be inside the vault. Otherwise it refuses and exits 1.
- Copies every file under the scope's `notes` folders, keeping relative paths.
- Writes `DIR/Log.md`: every `## Log` line for the scope's projects across all Daily notes, oldest first, grouped under `## YYYY-MM` headings. It uses `read_log_lines` from 03 with no day limit.
- Shared files are not copied, since they are the user's own, not the scope's record.
- Writes `DIR/README.md`: scope name, export date, the source vault folder name only (not the full path), counts.
- Prints the summary.

## Named seam (07 patches it)

`scope_cli.export_log_lines(scope, vault, interface)`, which calls `read_log_lines(…, projects=scope.projects, days=None, order="oldest")`.

## Non-goals

`scope remove`; import; zip output; exporting pending lines.

## Edge cases

- A scope with no Log lines writes `Log.md` with a "no log lines" line.
- Unicode names: `scope add Café` makes key `café`. 01's name rule is `[a-z0-9-]+`, so this is rejected with a message suggesting an ASCII key, and nothing is created.
- `--out` on another drive.
- A notes folder that doesn't exist yet: counted as 0 by `show`, skipped by `export`.

## Files

**May touch:** `erudition/cli.py` (the `scope` subcommand group), new `erudition/scope_cli.py`, `tests/test_scope_cli.py`.
**Must not touch:** `server.py`, `hooks.py`, `bootstrap.py`, `scope.py` (amend via 01), `logline.py`.

**Depends on:** 01, 03 (`read_log_lines`), 04 (shares `cli.py`, so it comes after).
