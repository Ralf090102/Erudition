# Backlog

- `erudition doctor --json`: machine-readable output. Deferred from v1: nothing consumes it yet.
- Automatic install of third-party skills from the manifest. Deferred from v1: `doctor` lists missing ones with their install command; installing other people's code unattended needs its own review.
- Obsidian install/verification in `bootstrap`. Deferred from v1: done twice per machine lifetime, by hand.
- Redaction module (credentials, client names, personal info; Eru P28). Deferred from v2 to v2.1: in v2 every Log line is written live as `(manual)`; its only caller is the v2.1 transcript digest, and its fixtures need real transcripts.
- Redaction module: planned into v3 (ticket 02).

## From v3 (deferred 2026-12-05)

- Nightly lint + size-budget report (Council 5 rank 4): Stop-time lint already surfaces new findings; revisit after 4 weeks of v3.
- Weekly stale-project report (rank 5): needs the digest's git data to settle first.
- Weekly/monthly synthesis from Logs: Council 5 "later".
- Codex sessions as a source: only once Codex is in use and its storage is verified.
- Baseline counter (`erudition digest --stats`: log-type requests and empty-Log days from transcripts): the success test can be counted by hand once; build it if it's needed twice.
