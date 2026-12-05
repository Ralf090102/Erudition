# Backlog

- `erudition doctor --json`: machine-readable output. Deferred from v1: nothing consumes it yet.
- Automatic install of third-party skills from the manifest. Deferred from v1: `doctor` lists missing ones with their install command; installing other people's code unattended needs its own review.
- Obsidian install/verification in `bootstrap`. Deferred from v1: done twice per machine lifetime, by hand.
- Redaction module (credentials, client names, personal info; Eru P28). Deferred from v2 to v2.1: in v2 every Log line is written live as `(manual)`; its only caller is the v2.1 transcript digest, and its fixtures need real transcripts.
- `CURRENT.md` Recent section: cap it (line count or per-line length). Eru's rendered `CURRENT.md` is 4.6 KB against its 3 KB target, and Recent (7 days, 10 long Log lines) is 2.5 KB of it (Eru v2 Phase 9, 2026-12-05).

## v3 candidate: Eru v2.1 automation (transcript digest)

From Eru v2 (design: Eru `04-Archive/Eru-v2/Council-Verdict-Structure.md`, "Council 5: Automations"). Plan with `/ticket` before Eru's Phase 10 (Mac onboarding).

- **Triggers:** SessionEnd hook (primary) + catch-up backfill at SessionStart keyed on `last_run`. No OS scheduler.
- **Sources:** each machine's Claude Code JSONL (includes T3 Code's Claude sessions, verified 2026-12-04) + `git log` across allowlisted repos (incl. the work org repo); Codex later if used.
- **Processing:** deterministic `erudition digest` (parse, redact, group); the LLM only compresses the redacted digest.
- **Output:** git lines written directly (`auto:git ^sha`); session lines go to `## Log (pending)`, approved/edited/discarded at the next SessionStart or `/eru-session-end`.
- **Safety:** work-line rule (no client names, credentials, personal info) enforced by a scan before commit; redaction module + fixtures from real transcripts (above); `ERU_AUTOMATION=1` re-entrancy guard; Eru's own sessions excluded; `^id` dedup across machines.
- **Also:** SessionStart nudge for pending/empty Logs, pre-filled `/eru-session-end`, nightly lint report, weekly stale-project report. Later: weekly/monthly synthesis. Never: auto-Journal, auto-Goals, scheduled morning Daily.
- **Success test (4 weeks):** manual log requests −80%, ≥ 90% of active days logged, < 20% of drafts discarded, zero redaction failures; rework or kill if > 40% discarded. Needs a Mac baseline (work happens there).
