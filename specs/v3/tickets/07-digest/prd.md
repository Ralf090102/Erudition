# 07 digest

## Behaviour
`erudition digest` (new module `erudition/digest.py`, CLI in `cli.py`):

- `erudition digest --session <id> [--transcript <path>]`: digest one session (path found under `transcripts_dir` when not given).
- `erudition digest --backfill`: every transcript modified since `last_run` (first run: `backfill_days` back), skipping ones modified within `quiet_minutes`; plus git lines for every day since `last_run`. Updates `last_run` to the run's start time.
- `--dry-run` prints what would be written, writes nothing (state included). `--json` prints the report as JSON.

Per session: parse (03) → `project_for` → None means skip (reason counted) → `record_for_llm` → `redact` → `summarise` (06) → `add_pending` (05) with source `auto:session@<os>`, id `session_id` hex without hyphens `[:12]`, date = local date of `ended`. Skipped when the state says the session is `discarded` or `approved`, or the id is already in `## Log`, or `last_seen` ≥ the transcript's last record (nothing new).

Guards (all in `digest.run`, before any work): `ERU_AUTOMATION=1` → exit 0 silently; automation not enabled → one line, exit 0; a second digest already running (lock `.erudition/digest.lock`, stale after 10 min) → exit 0 with "already running".

State `.erudition/digest-state.json` (via `state.py` from 05): `{"last_run": iso, "sessions": {id: {"last_seen": iso, "status": "pending|approved|discarded|refused|skipped"}}}`; entries older than 60 days pruned. Approved status is inferred (id found in `## Log`), not tracked by `resolve_pending`.

Report (stdout, one line each): `sessions: N pending, N updated, N skipped (reasons), N refused; git: N written, N duplicate; summariser: N llm, N fallback`.

Config resolution: user-level config, never `$CLAUDE_PROJECT_DIR` (the hook fires in other repos). `projects_root` from this host's manifest section; missing → one line "no projects_root for host X", exit 0.

## Non-goals
Parallel summariser calls; digesting other machines' transcripts; editing approved lines.

## UI states
- Empty: "Nothing to digest since <last_run>."
- Error per session (parse failure, write refused): counted and named in the report, the run continues; exit 0 unless the vault or manifest can't be read (exit 1).

## Edge cases
A session spanning midnight → dated by its end. Clock skew between machines irrelevant (per-machine state). A Daily open in Obsidian: writes are targeted inserts under the lock, same as `append_log_line`.

## Files
May touch: `erudition/digest.py` (new), `erudition/cli.py`, `tests/test_digest.py` (new, end-to-end over a temp vault + fixture transcripts + temp git repo + fake summarizer).
Must not touch: `hooks.py` (08).

## Depends on
02, 03, 04, 05, 06
