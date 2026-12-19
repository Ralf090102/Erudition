# 04 shell: eval

- **Claude-runs:** `env -u CLAUDE_CONFIG_DIR uv run --with playwright --with axe-playwright-python python scripts/ui_check.py --shots <folder>` runs the same 98 checks from their new files (the count before and after the move is printed and equal), plus new shell checks, each shown failing once: an unknown address keeps its URL and says "No such page"; each view's tab title differs; the rail's current item follows the route; at 400 px the rail is behind the menu button and `scrollWidth == clientWidth`; `/` focuses search; the skip link works.
- **Claude-runs:** with the rail data missing from `/api/home` (as before 05 lands) and with the route failing, the rail still draws names and the view still loads.
- **Claude-runs:** axe clean on the shell in both appearances; tab order listed in the evidence.
- **Claude-runs:** screenshots at 400, 560 and 1280 px, night and day, beside the frames' rail and band.
- **User-checks:** the user looks at the screenshots (T12).

Done when the checks pass and the user has accepted the frame.
