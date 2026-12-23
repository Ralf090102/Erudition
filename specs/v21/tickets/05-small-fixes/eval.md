# 05 small-fixes: eval

## Checks

1. **Claude-runs.** One failing test first for each of the thirteen, and the whole suite after each commit.
2. **Claude-runs.** 2: the digest's fixtures and 10,000 random lines give the same masked text before and after, but for words where the old rule started inside one, listed and judged one by one.
3. **Claude-runs.** 6: a repo whose config includes another repo's config, and one with `insteadOf`, get their own literal URL; a rewrite in the global config still applies; git's own answer is compared on ten built repos.
4. **Claude-runs.** 11: `acme`'s server started in a folder with a hostile `erudition.toml` (another `vault_path`, another `manifest_path`) serves the machine's vault under the lock.
5. *(12: moved to 28.)*
6. **Claude-runs.** 1: a page check with a held approval and a slow answer, and with none. One refused beside a silent one → both are said. A sign-out that the server doesn't take → the page stays and says that the login hasn't ended; asked again it leaves and says that the login ends by itself.

7 and 8. *(Moved to 28.)*
9. **Claude-runs.** What the first review broke: a secret with a key's shape inside a longer value is masked to its end; a quoted name (`{"password": "…"}`); an override made by hand, turned off here and undone, isn't listed as changed here.

## Done when

1 to 9 pass.
