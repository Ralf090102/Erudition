# 04 Lint: eval

- [x] Each rule L1–L13 has a fixture that hits it and one that doesn't.
- [x] Links: heading, alias, embed, attachment, code-fenced link (ignored), archive target.
- [x] Archive and exempt paths produce no findings.
- [x] Exit 0 with warnings only, 1 with an error.
- [x] Copies of Eru's `Proteus.md` and `Orion.md` produce no errors (Orion: L3 caution warn).
- [x] Stop: first run silent baseline; a new finding in a changed file → `systemMessage`; an unchanged file's old finding → silent; a lint crash → stderr, empty envelope.
- [x] Vault byte-identical after a run apart from `.erudition/lint.json`.
- [x] Whole-vault lint on Eru < 1 s.

**Done when** every box passes on the CI matrix.
