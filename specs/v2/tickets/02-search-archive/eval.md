# 02 Search skips the archive: eval

- [ ] A term found only in an archived note: no hit by default; a hit with `include_archive=True`; a hit with `folder` inside the archive.
- [ ] Same three cases with the index unavailable (linear scan).
- [ ] No interface → archived hits returned as before (existing tests unchanged).

**Done when** every box passes on the CI matrix.
