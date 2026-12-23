# 05 small-fixes: eval

## Checks

1. **Claude-runs.** One failing test first for each of the thirteen, and the whole suite after each commit.
2. **Claude-runs.** 2: the digest's fixtures and 10,000 random lines give the same masked text before and after, but for words where the old rule started inside one, listed and judged one by one.
3. **Claude-runs.** 6: a repo whose config includes another repo's config, and one with `insteadOf`, get their own literal URL; a rewrite in the global config still applies; git's own answer is compared on ten built repos.
4. **Claude-runs.** 11: `acme`'s server started in a folder with a hostile `erudition.toml` (another `vault_path`, another `manifest_path`) serves the machine's vault under the lock.
5. **Claude-runs.** 12: as `acme`, a table of 20 refused forms (unset, changed, exported before it, opened by a reader, by Python, by a glob, through a variable) and 15 that pass, `erudition ui --link` and this repo's own test command among them.
6. **Claude-runs.** 1: a page check with a held approval and a slow answer, and with none.

7. **Claude-runs.** 14: every refused form of the guard's tests, split after each of its words, is still refused, and the passing ones still pass; the same for a Windows line end.
   - 16: every refused commit and push of the guard's tests is still refused with a quoted `-c` value before it (one word, several words, single and double quotes, quotes round the whole pair) and with a quoted `-C` path that holds a blank.
8. **Claude-runs.** 15: 64 folder changes with 3,000 names of the page's files (48 KB), and 60 KB of one long word, each judged within the pace-scaled second.
9. **Claude-runs.** What the first review broke: a secret with a key's shape inside a longer value is masked to its end; a quoted name (`{"password": "…"}`); a link before a glob; an override made by hand, turned off here and undone, isn't listed as changed here.

## Done when

1 to 9 pass.
