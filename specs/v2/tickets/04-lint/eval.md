# 04 Lint: eval

- [ ] Each rule L1–L13 has a fixture that hits it and one that doesn't.
- [ ] Links: heading, alias, embed, attachment, code-fenced link (ignored), archive target.
- [ ] Archive and exempt paths produce no findings.
- [ ] Exit 0 with warnings only, 1 with an error.
- [ ] Copies of Eru's `Proteus.md` and `Orion.md` produce no errors (Orion: L3 caution warn).
- [ ] Stop: first run silent baseline; a new finding in a changed file → `systemMessage`; an unchanged file's old finding → silent; a lint crash → stderr, empty envelope.
- [ ] Vault byte-identical after a run apart from `.erudition/lint.json`.
- [ ] Whole-vault lint on Eru < 1 s.

**Done when** every box passes on the CI matrix.
