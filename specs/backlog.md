# Backlog

- `erudition doctor --json`: machine-readable output. Deferred from v1: nothing consumes it yet.
- Automatic install of third-party skills from the manifest. Deferred from v1: `doctor` lists missing ones with their install command; installing other people's code unattended needs its own review.
- Obsidian install/verification in `bootstrap`. Deferred from v1: done twice per machine lifetime, by hand.
- Redaction module: planned into v3 (ticket 02).

## From v3 (deferred 2026-12-05)

- Nightly lint + size-budget report (Council 5 rank 4): Stop-time lint already surfaces new findings; revisit after 4 weeks of v3.
- Weekly stale-project report (rank 5): needs the digest's git data to settle first.
- Weekly/monthly synthesis from Logs: Council 5 "later".
- Codex sessions as a source: only once Codex is in use and its storage is verified.
- Baseline counter (`erudition digest --stats`: log-type requests and empty-Log days from transcripts): the success test can be counted by hand once; build it if it's needed twice.

## From the 2026-12-05 architecture review (needs the user)

Report: vault note `01-Projects/Erudition/Erudition-Architecture-Review.md`. Bugs it found are fixed (v3 Amendments); these are the decisions left.

- **Deepening candidates, pick one to grill for v4:** a `DailyNote` module (top recommendation: one section rule, lock, newline handling and atomic write for every Daily reader and writer), a `VaultContext` (config → manifest → interface loaded once; one rule for which vault a command binds to), a `SessionLedger` for digest state, per-step isolation across all hooks, and promoting the private helpers five modules share.
- **Atomic writes for authored Daily notes:** renders and state use temp + replace; `append_log_line` / pending truncate and rewrite in place. Replace is safer against a crash mid-write but changes the file identity Obsidian has open; needs a decision (and a Windows check with the note open).
- **`session_start_note` default** is `Memory/CURRENT.md` while the render target defaults to `CURRENT.md`; aligning it is a breaking change for vaults relying on the old default.
- **Pending lines without `^id`** (hand-added to `## Log (pending)`) are invisible to `list_pending` and keep the section alive; decide whether to support them or lint them.
- **Lock tests are single-process only:** add a multi-process test of the log lock and the digest run lock.

## Project brief at session start in code repos (raised 2026-12-05)

Today a session in a code repo (terminal or T3 Code) gets nothing from SessionStart (`hook session-start` prints `{}` outside the vault); the project's Eru note reaches it only through `/eru-catchup` or an `eru` tool call the model decides to make. Candidate: for a repo in `[automation.projects]`, inject a ~1 KB brief from `<P>.md` (Objectives Now, last 3 Decisions, the repo's next ready ticket from `specs/board.md`) plus that project's last 5 Log lines. Measure before and after: does the session pick up open work without being told? Eru v2.2 candidate; needs the user's go.

## From the 2026-12-05 council on archive and one-shot work (user approved)

Not before the Eru v2.1 4-week test reads out.
- **Correction mining:** have the digest flag correction rounds in a session ("user corrected X") and propose the matching `CLAUDE.md` rule or skill edit. Only if tagging correction rounds by cause shows a repeating pattern.
- **`search_notes` with the archive:** an optional switch to include `04-Archive/` (ranked below live notes). Only after a real search misses something that sat in the archive.

## Open from the v3 pre-close sweep (2026-12-05)

- **Current-folder detection:** `bootstrap` / `doctor` pick the current folder only when it holds the manifest; an Obsidian vault without one needs `--vault` (`bootstrap.py:546`). Using `not_a_vault` for detection changes which folder they pick, so it needs the user's call.
- **Summariser timeout leaves a process:** a timed-out `claude` started through an npm `.cmd` shim kills `cmd.exe` but leaves `node.exe` running hidden (`summarise.py:136`). Kill the process tree on timeout.
