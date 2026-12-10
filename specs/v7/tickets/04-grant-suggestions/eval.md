# 04 grant-suggestions: eval

All tests use generic fixture names (`shared/alpha`, `Notes/Linked.md`), never names from the real vault.

- **Claude-runs: scan.** One unit test per form in the PRD, each asserting the scan's classification:
  - counted: wiki link, alias, `#h`, `#^b`, `.md` embed, `.png` embed, frontmatter property link
  - not counted: fenced, inline code, markdown link, markdown image embed, URL
  - unresolved, including a `.obsidian/` target
  - ambiguous
  - `Memory/` (never grantable)
  - a `professional/*` target (another org's zone)
  - own zone, reachable
- **Claude-runs: kinds.** With `shared/alpha` granted `read,write` to `acme`:
  - **A personal target, accepted:** the zone's `notes` gains the path, the prompt contains `⚠ widens into personal` and `read,write`, and the scan gate ran on it. A file with a planted personal-term hit prompts a second time.
  - **Two targets in `shared/beta`:** one prompt. Accepting gives `acme` `{zone="shared/beta", allow=["read"]}`, unioned with an existing `log` grant.
  - **A target `acme` can read but `zed` (another reader) can't:** offered for `zed` only.
  - **A deny entry on the target for `acme`:** not reachable. When `acme` already holds `read` on the target's zone, a grant would change nothing, so the target is reported as `denied by an account's deny list: grant by hand` and not offered (changed in the bug sweep, see the plan's Amendments).
  - **The same deny entry, but `acme` lacks `read` on the target's zone:** the zone grant is still offered.
- **Claude-runs: when offered.**
  - Approve with an unchanged table: no prompt.
  - Approve after a new `read` grant: prompts only for that zone. A new `log`-only grant: no prompt.
  - `--yes`: the list is printed, the manifest isn't changed by suggestions, and the lock is written from the diff.
  - A declined final confirm after accepted suggestions prints the "Manifest updated" line and writes no lock.
  - `zone grant`: prompts after writing.
  - `access suggest shared/alpha` with a fake terminal: prompts. Without a terminal it lists and exits 0. `personal`, `professional/x` and an unknown zone exit 2.
- **Claude-runs: decline all.** An interactive approve with every suggestion declined writes a lock whose `canonical()` and `sha256` equal those from `--yes` on the same table. Compare those, not bytes, because `approved_at` differs.
- **Claude-runs: show.** `access show acme` lists `Linked, not granted:` with each kind. After an accept and approve, the accepted target is gone from the list.
- **Claude-runs: crash.** Monkeypatch `write_lock` to raise after the manifest write. The next approve's diff contains the accepted change and completes it, and the approve after that offers nothing.
- **Claude-runs: guard.** As a non-personal account, git-guard blocks `env -u CLAUDE_CONFIG_DIR erudition access suggest shared/alpha` and `… access show acme`, and still allows `erudition access --help`. The new test fails before the regex change.
- **Claude-runs: compat.** `ERUDITION_REQUIRE_COMPAT=1 pytest -m compat` passes and prints the 0.7.3 version it loaded. To show it fails once, add an unknown key to a zone table in the written manifest; 0.7.3 rejects it.
- **Claude-runs:** full suite, ruff, mypy, and the R5 comment rule in `suggest.py`.
- **Claude-runs (08, personal-account session on the Mac):** on the real vault, `erudition access suggest shared/erudition < /dev/null` lists that zone's links outside it, and the personal ones carry the widening flag. `git status` afterwards shows the manifest and lock unchanged.

**Done when:** every Claude-runs check passes, the compat job is green in CI, and the change is merged into `v7/build`.
