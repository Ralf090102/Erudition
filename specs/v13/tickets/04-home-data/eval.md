# 04 home-data: eval

- **Claude-runs:** `build` on `ui_world` matches an expected document written by hand in the test, and `json.dumps` accepts it.
- **Claude-runs:** for each panel, make its source raise: that panel is `error`, the other four equal the normal run.
- **Claude-runs (D8):** with a set clock: the first build marks nothing new. Add line A, build at +5 min: A is new. Build at +10 min: A is still new (same visit). Build at +45 min: A isn't new. Add line B, build at +50 min: only B is new.
- **Claude-runs (D9, D10):** three lines about one event (manual, session, git) give two lines and a commit count. Doctor warnings and lint findings never appear in needs_you.
- **Claude-runs:** every Log line of `ui_world` goes through `parse_line` and back through `format_line` unchanged; a Hypothesis test does the same for generated lines.
- **Claude-runs (writes nothing):** a hash of every file in the vault except `.erudition/ui-seen.json` is equal before and after a build.
- **Claude-runs (size):** on a generated vault of 1,500 notes and 60 Daily notes, `build` takes under 2 s on the Mac; paste the time.
- **Claude-runs:** `python -c "import erudition.home, sys; assert 'erudition.server' not in sys.modules"`.

Done when pasted on the board and the suite, ruff and mypy are clean.
