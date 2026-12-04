# 01 Config: eval

- [ ] Precedence: with all sources set, each one wins over the next in the documented order (one test per adjacent pair).
- [ ] User config found under a redirected home (`HOME`/`USERPROFILE` monkeypatched).
- [ ] No source set → error text mentions `erudition bootstrap`.
- [ ] Host key: `WinGOAT11` → `wingoat11`; `Tuncarp001s-MacBook-Air.local` → `tuncarp001s-macbook-air`; `ERUDITION_HOST` overrides both.
- [ ] Manifest absent → defaults, `git_sync.enabled` false, no error.
- [ ] Malformed manifest → error naming the file.
- [ ] Unknown host → `current_host()` returns the key and `None`.
- [ ] Existing test suite still passes.

**Done when** every box passes on the CI matrix.
