# 08 readme-release: eval

- **Claude-runs:** `pytest tests/test_readme_examples.py` green; bite: change one shown output line → fails (paste).
- **Claude-runs:** `uv build`, fresh venv imports 0.7.0 (paste).
- **User-checks:** publish 0.7.0 to PyPI and tag `v0.7.0` on the release merge.

**Done when:** published and tagged.
