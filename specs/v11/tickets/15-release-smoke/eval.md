# 15 release-smoke: checks

| # | Check | Who | Pass when |
|---|---|---|---|
| 1 | CI on the PR head | Claude-runs | every job green, Windows included |
| 2 | Release run for the release merge SHA | Claude-runs | "releasing 0.12.0", green |
| 3 | `uv tool run --from erudition-mcp==0.12.0 erudition --version` in a clean temp dir | Claude-runs | `erudition 0.12.0` |
| 4 | The temp-vault smoke (PRD step 4) | Claude-runs | each command's output and exit code as 0.11.0 gives on the same vault, except the named changes |
| 5 | Real vault on the Mac: set the pin to 0.12.0, `erudition upgrade`, `erudition doctor`, one session start and one Stop | User-checks (personal account) | doctor all ✅; the session opens with CURRENT; the Stop commits |
| 6 | The Windows machine: `uv tool install --force erudition-mcp==0.12.0` with every Claude session closed, then doctor | User-checks | doctor all ✅ |

## Done

Checks 1–4 pass; 5 and 6 are handed to the user.
