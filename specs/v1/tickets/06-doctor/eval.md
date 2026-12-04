# 06 Doctor: eval

- [ ] After a test bootstrap into `tmp_path`: every check ✅, exit 0.
- [ ] Each check, broken one at a time on that fixture, gives the expected ⚠️/❌ line with a fix command, and exit 1 for ❌.
- [ ] Home and vault are byte-identical before and after a run.
- [ ] `claude` missing from PATH → check 5 ❌ (not a crash).

**Done when** every box passes on the CI matrix.
