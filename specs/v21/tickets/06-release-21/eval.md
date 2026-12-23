# 06 release-21: eval

## Checks

1. **Claude-runs.** The whole suite, `ruff check erudition tests`, `mypy erudition` for the host and with `--platform linux`, on the merged tree.
2. **Claude-runs.** Every page check; the shots of Home, a thread and a project looked at.
3. **Claude-runs.** The Release run's title and result; `pip index versions erudition-mcp` shows 0.21.0; the published wheel holds the source's files byte for byte.
4. **Claude-runs.** After the upgrade on the Mac, in the personal-account thread: `erudition doctor` and `doctor --scope` for the work account fail nothing. `page_speed.py` meets its targets on the installed copy. Home after one note's change: the median of 10 under 50 ms on the user's vault, as the work account.
5. **Claude-runs.** Three of three new threads appear in the open tab within 2 s, by the page's own requests.

## Done when

1 to 5 pass.
