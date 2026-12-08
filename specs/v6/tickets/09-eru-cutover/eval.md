# 09 eru-cutover: eval

- **Claude-runs:** `erudition access show tuncarp` before (0.6.5 `scope show tuncarp`) and after: same notes, projects and shared files (paste both); the after-output's repo list includes `Tuncarp-Playground`, `Amblee-Rewrite` and every other Tuncarp clone under `projects_root`, and no personal repo.
- **Claude-runs:** `doctor` and `doctor --scope tuncarp` all ✅ on the Mac, snapshot matches (paste); vault lint 0 errors.
- **Claude-runs:** the work config's `settings.json` deny entries list JAT, Kioku and the other personal repos and no Tuncarp clone (paste).
- **Claude-runs (Windows, through a T3 delegate on wingoat11, output checked here as v5/10 did):** after the pull and `bootstrap --scope tuncarp`, the same doctor runs and the deny-entry check; output pasted into the board.

**Done when:** both machines pass.
