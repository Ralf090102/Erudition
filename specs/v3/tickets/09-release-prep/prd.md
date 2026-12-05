# 09 release-prep

## Behaviour
Version 0.5.0 in `pyproject.toml`/`erudition/__init__.py` (wherever the version lives). README, generic (no vault name): a "Transcript digest" section (what it does, `[automation]` keys with the example from 01, the SessionEnd hook snippet, `erudition digest` and `erudition pending`, the two MCP tools, the safety model: allowlist, redaction twice, drafts first, `ERU_AUTOMATION`), Tools table rows for `list_pending`/`resolve_pending`, Hooks section row for `session-end`. Full test suite green locally on Windows.

The user tags and publishes (as in v1/v2): pushing the tag and the PyPI release are not done by Claude.

## Non-goals
New CI jobs.

## Files
May touch: `pyproject.toml`, `erudition/__init__.py`, `README.md`, `erudition.example.toml`.

## Depends on
01–08
