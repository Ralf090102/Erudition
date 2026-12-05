# 01 Interface: eval

- [x] Fixture interface loads; every section is typed and defaults fill omitted keys.
- [x] No `[notes]` key → `None`; missing file and malformed TOML → `InterfaceError` with the path in the message.
- [x] `type_for(path)` maps fixture paths to the right type, `None` for unmapped and exempt paths.
- [x] Daily path pattern formats a date and parses one back.

**Done when** every box passes on the CI matrix.
