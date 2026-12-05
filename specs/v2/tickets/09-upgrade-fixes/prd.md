# 09 Upgrade fixes

## Behaviour
- **Pin warning (SessionStart):** on Windows it reads "close all Claude sessions, then run `uv tool install --force erudition-mcp==X`"; other OSes unchanged. README's upgrade section adds the fallback `uv pip install --python <tool dir>/Scripts/python.exe erudition-mcp==X` for an install broken mid-upgrade.
- **`doctor --home <dir>` without `--vault`:** vault resolves from that home's user config before a manifest in the current folder.

## Non-goals
Doctor detecting a broken install (it can't import).

## Files
May touch: `erudition/hooks.py`, `erudition/doctor.py`, README, their tests.

## Decisions made while building
- README had no upgrade section; the Windows note and fallback went under Quickstart → Install.
- With `--home` but no user config there, doctor still falls back to a manifest in the current folder.
