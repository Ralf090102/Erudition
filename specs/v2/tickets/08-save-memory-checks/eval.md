# 08 save_memory checks: eval

- [x] Requirements on: missing sessions → refused; no tag → refused; both present → written with `sessions` and `updated`.
- [x] Requirements off → written without them.
- [x] 3.5 KB body → written, ⚠ caution; 4.5 KB → ⚠ action.
- [x] `dry_run` previews the same frontmatter, writes nothing.
- [x] No interface → no checks, `updated` added; a broken interface → written, with the manifest/interface warning and "(memory checks off)".

**Done when** every box passes on the CI matrix.
