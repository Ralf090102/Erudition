# 05 Render CURRENT.md: eval

- [ ] Snapshot of the fixture vault's render matches the layout.
- [ ] Ordering: blocked → building → paused; done hidden; parked line; not-migrated line present/omitted.
- [ ] Recent: only the last 7 days, newest first, ≤ 10.
- [ ] Action-tier file → ⚠ line at the top; lint count line from `lint.json`.
- [ ] Render raising → previous file injected + ⚠; no previous file → threads alone.
- [ ] No interface → hook behaves exactly as 0.3.1 (injects `session_start_note`).
- [ ] Render on Eru < 1 s including the Dashboard (ticket 06).

**Done when** every box passes on the CI matrix.
