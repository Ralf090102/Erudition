# 05 Bootstrap: eval

All tests run with `--home tmp_path` and a fixture vault; `claude` is replaced by a fake executable on PATH that records its arguments.

- [ ] Fresh home: every step ✅, user config written, `claude mcp add -s user eru -- erudition` called, `CLAUDE.md` = import (+ `@RTK.md` when `RTK.md` exists), skills linked, settings merged.
- [ ] Second run: only `↷` lines; no file timestamps change; no new backups.
- [ ] Existing `CLAUDE.md` and `settings.json` → timestamped backups, content preserved in them.
- [ ] Merge semantics: nested object merge; fragment scalar wins; `permissions.allow` union with no duplicates; a hook with the same `command` isn't added twice.
- [ ] Placeholders replaced; a placeholder the host doesn't define → ❌ naming it.
- [ ] Existing real skill folder → moved to `.bak/`, then linked; the link resolves to the vault folder (junction on Windows, symlink on macOS/Linux).
- [ ] Unknown host: interactive → section appended to the manifest; `--yes` → ❌, nothing appended.
- [ ] Missing prerequisite → ❌ with its install hint; the run continues; exit code non-zero.
- [ ] `--dry-run` → plan printed, home and vault byte-identical afterwards.

**Done when** every box passes on the CI matrix.
