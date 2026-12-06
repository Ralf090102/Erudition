# 10 smoke-driver: eval

- **Claude-runs:** `pytest -m smoke` green locally on Windows (paste); CI `smoke` job green on three OSes.
- **Claude-runs (bites):** on a scratch copy, unregister `append_log_line` from the server; the smoke suite fails at step 1 (paste). Revert.
- **Claude-runs:** the real-setup run: doctor all ✅, lint 0 errors, `list_tools` = 13, the Log line present in today's Daily.
- **User-checks (Mac):** `pytest -m smoke` once on the Mac, in its next session.

**Done when:** all of the above pass.
