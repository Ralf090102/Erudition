# 13 docs-release: eval

- **Claude-runs:** a case-insensitive whole-word search of `README.md` and `WHY.md` for the private vault's short name finds no use of it as an example; every screenshot was taken from a fixture world.
- **Claude-runs:** every setting, tab and state named in the README exists in the page (a script walks the README's list against the page's text).
- **Claude-runs:** the sweep's findings listed with each fix's failing test; the full suite and `ui_check` pass on the release branch; CI green on the three systems.
- **Claude-runs:** the Release run for the merge SHA says "releasing 0.18.0" and is green; `uvx erudition-mcp==0.18.0 --version` prints it.

Done when 0.18.0 is on PyPI and the docs match the page.
