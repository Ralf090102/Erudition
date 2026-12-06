# 10 smoke-driver

**Goal:** an end-to-end smoke suite (`tests/test_smoke.py`, marker `smoke`, registered in `pyproject.toml`) that runs Erudition as the user meets it, reused as the last ticket of every later version.

**Steps, on a temp vault built like 04's (interface and git sync enabled in the temp manifest, `Templates/Daily.md`, `ERUDITION_VAULT_PATH` in the subprocess environment) with a git repo and a bare remote, through the venv's `erudition` entry point as real subprocesses:**
1. Start the MCP server (`erudition` with no arguments, stdio) through the `mcp` client (`stdio_client` + `ClientSession`): `list_tools` returns the 13 tools; `write_note`, `append_log_line`, then `search_notes` finds the new text; seed a pending line through `pending`'s own write function (not a hand-typed line, so it has a `^id`), `list_pending` shows it, `resolve_pending` approves it into `## Log`.
2. `erudition lint <path>` exits 0 on the written notes; the `write_note` content in step 1 is a valid note of the temp interface's `resource` type (frontmatter `type: resource` and its required sections), so lint has something real to pass.
3. `erudition hook stop` with a Stop payload on stdin commits and pushes; the bare remote's log has the commit.
4. `erudition doctor --vault <tmp>` runs without a crash.

**CI:** a `smoke` job on all three OSes runs `pytest -m smoke`; the default `pytest` run excludes it through `addopts = "-m 'not smoke'"` (stress keeps running by default, decision Q11).

**Final smoke run on the real setup (wingoat11):** `erudition doctor` from `D:\GitHub\Eru`; `erudition lint` over the vault; the installed MCP server's `list_tools` through the same client; one `append_log_line` into today's Daily as the real write, logged as the version's own event.

**May touch:** `tests/test_smoke.py`, `pyproject.toml` (marker, addopts), `.github/workflows/tests.yml` (smoke job). **Must not touch:** `erudition/`.

**Depends on:** 01–09.
