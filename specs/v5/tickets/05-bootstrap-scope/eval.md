# 05 bootstrap-scope: eval

- **Claude-runs:** bootstrap tests with a fake `claude` CLI that records argv and env into a file, a temp home and a fixture vault with a `tuncarp` scope, green (paste). They check:
  - the CLAUDE.md render contains the notes folders and not `{scope}`;
  - skills are linked; the hooks carry `--scope tuncarp`;
  - the deny rules use the right absolute form for the OS;
  - old hand rules and vault `additionalDirectories` are removed, while `theme` is kept;
  - the fake CLI saw `mcp add` with both `-e` values and `CLAUDE_CONFIG_DIR=<config_dir>`;
  - a second run writes nothing (compare file hashes);
  - personal bootstrap with `CLAUDE_CONFIG_DIR` set to the scope's `config_dir` refuses with exit 1 and writes nothing;
  - personal bootstrap with it set to an unrelated folder still writes `<home>/.claude`, and the fake CLI saw no `CLAUDE_CONFIG_DIR`;
  - personal bootstrap with it unset behaves as on `main` (byte-compare the written files).
- **Claude-runs (spike):** the skill-loading spike result, pasted into `plan.md` Amendments, with the link-or-copy behaviour it chose covered by a test.
- **Claude-runs:** `doctor --scope tuncarp` on that bootstrapped folder is all ✅ (paste). Delete one skill link: that line is ❌ and the exit code is non-zero (paste).
- **Claude-runs (bite):** drop the vault deny rule from the generated settings. The deny test fails (paste). Revert.
- **Claude-runs:** the CI `bootstrap-smoke` job passes on Ubuntu with `--scope ci-scope`, and its second run changes nothing.
- **Claude-runs:** full `pytest`, `ruff` and `mypy` green.

**Done when:** all of the above pass.
