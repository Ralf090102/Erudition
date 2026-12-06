# 06 comment-pass

**Goal:** comments in `erudition/` can only say why something external forces the code's shape; everything else becomes a name, a type, a test or a docstring, and a test stops new ones.

**Rule R5 (in `tests/test_code_rules.py`):** every comment token (from `tokenize`) in `erudition/*.py` starts with `# platform:`, `# type: ignore` or `# noqa`. The message: "R5 file:line: a surprise in our own code gets a rename, a type or a test; a forced external behavior gets `# platform:`".

**The pass (148 full-line and 42 trailing comment tokens by `tokenize`, before this ticket; categories from the 2026-12-06 code map):**
- section banners (about 45 lines): delete; a module that needs banners to navigate is a candidate split, noted in the backlog, not done here;
- comments restating the code: delete;
- comments explaining a workaround or design reason in our own code: replace with a rename, an extracted function, or a test that pins the behavior; if the reason is external, rewrite as `# platform:`;
- platform comments (git, Windows, Claude Code, Obsidian, `claude -p`): keep as `# platform: …`;
- docs written as comments (the layout sketches in `render.py` and `installed.py`, the field docs in `interface.py`, `server.py:36-50`): move into the module or function docstring.
- Delete `transcript.repo_folder`, the one unreferenced symbol.
- Add one line to `CLAUDE.md` Conventions stating the rule.

**Untouched:** every `@mcp.tool()` docstring and signature in `server.py` (they are the tool descriptions agents read); behavior.

**May touch:** every `erudition/*.py` (comments, docstrings, renames and extractions only), `tests/test_code_rules.py`, `CLAUDE.md`, `specs/backlog.md`. **Must not touch:** test behavior; MCP tool docstrings or signatures.

**Depends on:** 05 (same test file); runs after 02–04 and 08 because it touches every module.
