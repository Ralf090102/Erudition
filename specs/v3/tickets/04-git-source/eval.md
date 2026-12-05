# 04 eval

- [ ] Temp repo with commits by two emails + a merge: only the configured user's non-merge commits returned.
- [ ] `since` honoured; dates are local.
- [ ] Unlisted folder, missing folder, non-repo, the vault itself: no lines.
- [ ] Subject with a fake secret → redacted; `[[`/`→` neutralised.
- [ ] ids are 12 hex chars and pass `append_log_line`'s id check.

**Done when** `tests/test_gitsource.py` passes.
