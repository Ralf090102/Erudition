# 01 Interface: eval

- [ ] Fixture interface loads; every section is typed and defaults fill omitted keys.
- [ ] No `[notes]` key → `None`; missing file and malformed TOML → `InterfaceError` with the path in the message.
- [ ] `type_for(path)` maps fixture paths to the right type, `None` for unmapped and exempt paths.
- [ ] Daily path pattern formats a date and parses one back.

**Done when** every box passes on the CI matrix.
