# 06 scope-cli: eval

- **Claude-runs:** CLI tests as subprocesses on a temp vault, green (paste). They check:
  - `scope add Acme` appends the block, keeps a manifest comment byte-for-byte, and creates the index note and inbox folder; `load_manifest` passes;
  - a second `add` is a no-op;
  - `add` with a name whose folder overlaps an existing scope fails, and the manifest is unchanged (hash);
  - `show tuncarp` lists 3 projects and the counts, and the output holds no note body text;
  - `export tuncarp --out <tmp>` produces the notes tree, a `Log.md` with the fixture's Tuncarp/Amblee lines and no `[[Fitness]]` line, and a `README.md` without the vault's full path;
  - `export` into a folder inside the vault refuses;
  - `export` into a non-empty folder refuses.
- **Claude-runs (real vault, read-only):** after 09's manifest block exists, `erudition scope show tuncarp` from the Eru folder lists Tuncarp, Amblee and Amblee-Rewrite (paste). Until then, run against a temp copy of the vault with the block added.
- **Claude-runs (bite):** make `export` collect all Log lines. The Fitness test fails (paste). Revert.
- **Claude-runs:** full `pytest`, `ruff` and `mypy` green.

**Done when:** all of the above pass.
