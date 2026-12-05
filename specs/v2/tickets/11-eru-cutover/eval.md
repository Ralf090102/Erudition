# 11 Eru cutover: eval

- [x] A new session on wingoat11 receives the rendered `CURRENT.md`; `Dashboard.md` and `System/Installed.md` exist and are untracked. (Installed hook run by hand against Eru: renders, no warnings, untracked; ~2–3 s total, ~1.6 s of it the v1 git pull, renders ~0.5 s. Confirmed in a real Eru session 2026-12-05.)
- [x] Same on the Phase 2 second clone: the work Mac (tuncarp001s-macbook-air), fresh clone, 0.4.2, doctor all ✅ after the 3 public skill installs (2026-12-05).
- [x] `erudition lint 01-Projects/Proteus 01-Projects/Orion` → 0 errors (1 warn: Orion.md 8.8 KB past caution).
- [x] `erudition doctor` all ✅ (incl. no derived file tracked). 0.4.1, 2026-12-05.
- [x] `append_log_line` writes today's line in Eru.

**Done when** every box passes; Eru v2 Phase 5's done-whens are met.
