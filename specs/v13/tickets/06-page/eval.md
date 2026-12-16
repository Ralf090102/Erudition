# 06 page: eval

`scripts/ui_check.py` starts `erudition ui --no-open` on `ui_world` and drives it with a headless browser (`uv run --with playwright`). The script sets T5's environment itself and stops with an error if the server refuses to start.

- **Claude-runs:** every number and title on the page equals the `/api/home` document of the same moment, per panel.
- **Claude-runs:** screenshots of normal, nothing needs you, one panel failed, off (no interface) and much data, in light and dark; Claude looks at each one and lists what it checked. No console error, no request to another host.
- **Claude-runs:** a Log line holding `<img src=x onerror=alert(1)>` shows as that text and runs nothing.
- **Claude-runs:** stop the server: the bar appears within 35 s and the content stays.
- **Claude-runs:** append a Log line, make the tab visible again: the line appears marked new; scroll position and opened panels are unchanged.
- **Claude-runs:** close the tab: the process exits within 15 s. Reload it: it doesn't.
- **Claude-runs:** axe-core reports no serious or critical violation; no horizontal scrolling at 900 px.
- **Claude-runs:** each `obsidian://` link decodes to an existing file, including a path with a space, `#` and `&`.
- **User-checks:** a click opens the right note in Obsidian (in 09).

Done when pasted on the board and the suite is clean.
