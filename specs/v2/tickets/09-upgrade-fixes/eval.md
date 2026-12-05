# 09 Upgrade fixes: eval

- [x] Pin mismatch on a patched `sys.platform == "win32"` → Windows wording; otherwise the old wording.
- [x] `doctor --home tmp` from inside another vault → checks the vault in tmp's user config.

**Done when** every box passes on the CI matrix.
