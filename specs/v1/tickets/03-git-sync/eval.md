# 03 Git sync: eval

Tests use a bare "remote" plus two clones in `tmp_path`.

- [ ] Disabled in the manifest → no git commands run.
- [ ] Behind → SessionStart pulls; ahead or equal → no pull.
- [ ] Conflicting pull → merge aborted, working tree clean, warning injected.
- [ ] Union merge: both clones append a line to the same `Daily/x.md` → the pull keeps both lines.
- [ ] Conflict markers in a tracked file → SessionStart and Stop both skip with a warning.
- [ ] Stop with changes → one commit with the `erudition: stop` prefix, pushed.
- [ ] Stop with no changes → no commit.
- [ ] `index.lock` held and released after 1 s → commit succeeds on retry; held throughout → warning, exit 0.
- [ ] No remote, or push rejected → warning, exit 0.

**Done when** every box passes on the CI matrix.
