# 09 eru-cutover: eval

- **Claude-runs:** `erudition access show tundra` before (0.6.5 `scope show tundra`) and after: same notes, projects and shared files (paste both); the after-output's repo list includes `Tundra-Playground`, `Amber-Rewrite` and every other Tundra clone under `projects_root`, and no personal repo.
- **Claude-runs:** `doctor` and `doctor --scope tundra` all ✅ on the Mac, snapshot matches (paste); vault lint 0 errors.
- **Claude-runs:** the work config's `settings.json` deny entries list JAT, Kestrel and the other personal repos and no Tundra clone (paste).
- **Claude-runs (Windows, through a T3 delegate on winbox11, output checked here as v5/10 did):** after the pull and `bootstrap --scope tundra`, the same doctor runs and the deny-entry check; output pasted into the board.

**Done when:** both machines pass.
