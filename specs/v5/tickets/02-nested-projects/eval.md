# 02 nested-projects: eval

- **Claude-runs:** new render and lint tests on a fixture with Tuncarp (depth 1), Amblee and Amblee-Rewrite (depth 2, under Tuncarp) and one plain project, all green (paste). They check:
  - Dashboard lists Amblee and Amblee-Rewrite under Tuncarp, with their own counts. Tuncarp's count excludes its children's objectives.
  - CURRENT.md's Projects list contains all four, each once.
  - L13 is quiet for nested projects under an existing parent, and still fires for a group folder without its note.
  - A depth-3 note is ignored.
  - A same-name collision at two depths is a lint error.
- **Claude-runs (bite):** revert `_child_folders` to depth 1. The Dashboard test fails (paste). Revert.
- **Claude-runs (real vault, read-only):** render the real Eru vault into a temp output folder (not the vault's own `Dashboard.md`). Amblee and Amblee-Rewrite appear under Tuncarp (paste the lines). `erudition lint` over the real vault reports no new L13 finding.
- **Claude-runs:** full `pytest`, `ruff` and `mypy` green.

**Done when:** all of the above pass.
