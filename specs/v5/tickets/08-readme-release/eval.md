# 08 readme-release: eval

- **Claude-runs:** every command and manifest snippet in the new README section is executed against a temp vault by a test, `tests/test_readme_examples.py` (extract the fenced blocks tagged `toml` or `console` under "Scopes"), green (paste). Example text can't drift from behaviour this way.
- **Claude-runs:** `uv build` produces `erudition_mcp-0.6.0` wheel and sdist (paste); `python -c "import erudition; print(erudition.__version__)"` → `0.6.0` from the built wheel in a fresh venv.
- **Claude-runs:** CI green on 3 OSes (test, smoke, lint, bootstrap-smoke) for the release PR (paste the run URL).
- **User-checks:** README reads well on GitHub; tag `v0.6.0` and PyPI publish.
- **Claude-runs (after the publish):** `uv tool install --force erudition-mcp==0.6.0` into a temp `UV_TOOL_DIR`/`UV_TOOL_BIN_DIR`, then `erudition --version`-equivalent (`python -c` in the tool env) → 0.6.0 (paste).

**Done when:** all Claude-runs pass and the user has published 0.6.0.
