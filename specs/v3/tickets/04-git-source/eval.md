# 04 eval

- [ ] Temp repo with commits by two emails + a merge: only the configured user's non-merge commits returned.
- [ ] `since` honoured; dates are local.
- [ ] Unlisted folder, missing folder, non-repo, the vault itself: no lines.
- [ ] Subject with a fake secret → redacted; `[[`/`→` neutralised.
- [ ] One draft per project per day, counted over the whole day; ids `git-<yyyymmdd>-<slug>` pass `append_log_line`'s id check; `upsert_log_line` rewrites by id.

**Done when** `tests/test_gitsource.py` passes.
