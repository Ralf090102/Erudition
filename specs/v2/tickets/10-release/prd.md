# 10 CI + 0.4.0 release

## Behaviour
Version 0.4.0 in `pyproject.toml` and `erudition/__init__.py`. README sections, generic (no vault name): "Note interface" (the TOML format, with an example), `erudition lint`, rendered views, `append_log_line`, `save_memory` requirements. CI matrix (windows/macos/ubuntu) green; published to PyPI by the user; a clean `uv tool install erudition-mcp==0.4.0` runs `erudition lint --help`.

## Non-goals
New CI jobs beyond the existing matrix.

## Files
May touch: `pyproject.toml`, `erudition/__init__.py`, README, `erudition.example.toml`, `.github/workflows/`.
