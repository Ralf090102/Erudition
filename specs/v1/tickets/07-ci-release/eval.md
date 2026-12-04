# 07 CI matrix + 0.3.0 release: eval

- [ ] All 6 test jobs green on `main`.
- [ ] Bootstrap smoke job green.
- [ ] `grep -ri "eru\b" README.md erudition.example.toml` finds no vault-name use (the word "Erudition" is fine).
- [ ] `erudition-mcp==0.3.0` is on PyPI; `uv tool install erudition-mcp==0.3.0` then `erudition doctor --help` works in a clean environment.

**Done when** every box passes.
