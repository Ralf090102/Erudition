# 13 docs-release

## Behaviour

1. **README:** the page's sections rewritten for the new views with fresh screenshots of a made-up vault (`my-notes`; never the user's vault or its name): Home, the thread page, the project view and graph (or the links list, if 12 was cut), Settings; what "working", "waiting" and "idle" mean; themes (one built in, the vault's own JSON files, the roles a file may set, what a theme cannot change); what changed for someone on 0.17 (recent sessions gone from Home, four built-in themes gone, settings moved).
2. **WHY:** why threads not bound to a T3 thread are not listed, why the graph hides what an account may not read without counting it, why themes hold colours only.
3. **Clean-up:** the two alias bar roles and the 0.17 `/api/threads` route are removed once nothing reads them, each with its test.
4. **CLAUDE.md conventions:** who owns which `ui_static` file is not kept; instead: the per-view CSS and `scripts/ui_checks/` layout, fonts are bundled and nothing is fetched, a new divider or face is ask-first.
5. **Bug sweep** (`bug-sweep`) over the version's diff; confirmed findings fixed test-first.
6. **Release:** a PR from `release/0.18.0` setting `__version__`, per the repo's Releasing rules; confirm the Release run for the merge SHA.

## Files

**May touch:** `README.md`, `WHY.md`, `CLAUDE.md`, `erudition/themes.py` and `erudition/ui.py` and `erudition/threadpage.py` (item 3 only), `erudition/__init__.py` (the version, in the release PR only), docs images, files the sweep's fixes need (each named in the board's evidence).
**Must not touch:** `specs/` of earlier versions.
