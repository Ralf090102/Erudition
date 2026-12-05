# 01 automation-config

## Behaviour
The manifest gains an optional `[automation]` table, parsed into `Manifest.automation` (an `AutomationSpec`):

```toml
[automation]
enabled = true                       # default false: nothing in v3 runs without it
summarizer = "claude -p --model haiku --no-session-persistence"   # default shown
transcripts_dir = "~/.claude/projects"                            # default shown
deny_terms = ["AcmeCorp", "Project Falcon"]   # words a written line must never hold (client names); case-insensitive, whole word
backfill_days = 2                    # first-run window; default 2
quiet_minutes = 15                   # backfill skips transcripts modified more recently; default 15

[automation.projects]                # allowlist: folder under projects_root -> project note name
"Erudition" = "Erudition"
"Job-Application-Tracker" = "JAT"
```

A host section may override `transcripts_dir` (`[hosts.<key>] transcripts_dir = ...`). `AutomationSpec.project_for(folder)` returns the note name or None. Folder match is case-insensitive on Windows and macOS (both filesystems are), exact on Linux.

## Non-goals
Per-host allowlists (a folder absent on one host just never matches); validating that the project note exists (append_log_line already warns).

## Data / state
Read-only parse; no files written.

## UI states
- Table absent → `AutomationSpec(enabled=False)`.
- Wrong types (`enabled = "yes"`, `projects` not a table, `deny_terms` not a list of strings) → `ManifestError` naming the key.

## Edge cases
Empty `projects` with `enabled = true` → valid; digest logs nothing and says "no allowlisted projects" once. `~` expanded in `transcripts_dir`.

## Files
May touch: `erudition/manifest.py`, `tests/test_manifest.py`.
Must not touch: config resolution order in `erudition/config.py`.

## Depends on
–
