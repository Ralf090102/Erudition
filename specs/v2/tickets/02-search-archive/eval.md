# 02 Search skips the archive: eval

- [x] A term found only in an archived note: no hit by default; a hit with `include_archive=True`; a hit with `folder` inside the archive.
- [x] Same three cases with the index unavailable (linear scan).
- [x] No interface → archived hits returned as before (existing tests unchanged).

**Done when** every box passes on the CI matrix.
