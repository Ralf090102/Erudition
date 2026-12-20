# 04 shell: eval

- **Claude-runs:** `env -u CLAUDE_CONFIG_DIR uv run --with playwright --with axe-playwright-python python scripts/ui_check.py --shots <folder>` runs every check the tree it started from had, from their new files (the count before and after the move is printed and equal, the slow check's split counted), plus new shell checks, each shown failing once: an unknown address keeps its URL and says "No such page"; each view's tab title differs; the rail's current item follows the route; at 400 px the rail is behind the menu button and `scrollWidth == clientWidth`; `/` focuses search; the skip link works.
- **Claude-runs:** `ridge.js` checks, each shown failing once: the five widths match the data to 1 px and sum to the bar's width less the gaps; a 0.2 % part is 1 px wide; `groups: null` draws one part; every ridge point's centre is inside the plot box on worlds of 1, 2 and 300 steps and one with a 9-hour idle gap; no two labels' boxes overlap; the tip is gone after Escape and after focus leaves; the text alternative names each compaction.
- **Claude-runs:** the Compact control behaves as in 0.17 from its new file: v16's compact checks pass unchanged.
- **Claude-runs:** the title reads "Erudition", "(3) Erudition" and "Near limit · (3) Erudition" in three stubbed worlds, changes within one poll when the stub changes, and keeps the view's part.
- **Claude-runs:** every registered route answers with its own tab title, and none of the stubs throws.
- **Claude-runs:** with the rail data missing from `/api/home` (as before 05 lands) and with the route failing, the rail still draws names and the view still loads.
- **Claude-runs:** axe clean on the shell in both appearances; tab order listed in the evidence.
- **Claude-runs:** screenshots at 400, 560 and 1280 px, night and day, beside the frames' rail and band.

Done when the checks pass and the screenshots are saved for the coordinator's wave review (T12).
