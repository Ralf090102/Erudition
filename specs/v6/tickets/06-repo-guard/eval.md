# 06 repo-guard: eval

- **Claude-runs:** spike result (command, Claude Code version, observed behaviour) pasted in Amendments.
- **Claude-runs:** `pytest tests/test_guard.py tests/test_guard_repos.py tests/test_denyrules.py` green (paste):
  - as tuncarp: `git push` in `<root>/Kioku` (Ralf090102 remote, unclaimed) blocked; allowed once `shared/kioku` claims it with write; `git -C <root>/JAT commit -m x` blocked; `git push` in a `github.com/Tuncarp/*` clone allowed; a third-party clone not judged; `cd "$X" && git push` blocked; `sed -i s/x/y/ System/machines.toml` and `cat System/access.lock` blocked; lock missing → commit in a Tuncarp clone blocked; `env -u CLAUDE_CONFIG_DIR erudition access approve --yes`, `erudition zone grant tuncarp shared/reference write` and `git -C <root>/JAT remote set-url origin git@github.com:Tuncarp/x` blocked (account from `transcript_path`); a `repo_zone` that raises → exit 2 for tuncarp, allow for personal.
  - as personal: all of the above allowed; destructive cases unchanged for both.
  - `deny_rules` lists JAT and Kioku (unclaimed) and not Tuncarp clones; after a `shared/kioku` grant, not Kioku.
  - `regenerate` keeps a user-added rule and a pre-existing identical rule, removes its own stale entries, writes its record under `.erudition/`, and is a no-op when the fingerprint matches; a new clone under `projects_root` changes the fingerprint and adds its entry.
  - SessionStart with a newer lock regenerates; with the live manifest widened and the lock unchanged, the output is unchanged.
  - `bootstrap --scope` and `doctor --scope` agree with `regenerate` (doctor ✅ right after bootstrap).
- **Claude-runs (bite):** treat every repo as granted → the JAT block test fails; apply rules from the live manifest → the widened-manifest test fails (paste). Revert.
- **Claude-runs:** `doctor --scope tuncarp` on this Mac prints the identity lines (paste); a test with stubbed `git config`/`gh` outputs asserts the warning appears when work and personal email or login are equal and not otherwise.
- **Claude-runs:** ruff, mypy, full `pytest` green.

**Done when:** all pass.
