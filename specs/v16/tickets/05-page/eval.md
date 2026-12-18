# 05 page: eval

- **Claude-runs:** `env -u CLAUDE_CONFIG_DIR uv run --with playwright --with axe-playwright-python python scripts/ui_check.py --shots <folder>` passes with new checks: three levels open and fold, "N more", the key, the 4 states of item 8, a step's tooltip by keyboard; axe clean in every theme; 400, 560, 1280 px, light and dark.
- **Claude-runs:** the screenshots are looked at; no row wraps into another at 400 px.
- **User-checks:** the user looks at the screenshots and the real page beside a thread (D15).

Done when the checks pass and the user has accepted the look.
