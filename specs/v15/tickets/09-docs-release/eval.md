# 09 docs-release: eval

- **Claude-runs:** every command in the README's new parts typed as written, in a temp home with the built wheel.
- **Claude-runs:** suite, ruff, mypy, browser checks; CI green on Windows, macOS, Linux; no private name in the docs.
- **Claude-runs:** Release run green for the merge SHA; clean install from PyPI shows 0.15.0.
- **Claude-runs:** both machines: version, doctor, `reach`; a new work thread on each opens its page. A new personal thread on the Mac starts one too, checked by the server's count of open pages, never by looking at it.
