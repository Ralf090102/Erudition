# 10 smoke-run: eval

- **Claude-runs (Windows):**
  - `pytest -m smoke` green with 15 tools (paste);
  - `scripts/transcript_grep.py <transcript> --terms <list>` → `0 hits in assistant/tool records` (paste);
  - the Amblee objective present, then removed;
  - the `[[Amblee]]`/`[[Tuncarp]]` Log line present (paste the line);
  - the digest draft present (paste the line);
  - a personal session's start shows the CURRENT.md injection; `erudition doctor` all ✅.
- **Claude-runs (bite):** run `transcript_grep.py` on a transcript where the personal account read `02-Areas/Fitness/Fitness.md` (any personal session from this week). It reports hits (paste), which proves the grep can fail.
- **Claude-runs (no false positives):** run it on a synthetic transcript holding only tool names (`mcp__eru__read_note`), skill invocations (`/eru-catchup`), `erudition hook` lines and a refusal message. 0 hits (paste).
- **Claude-runs (Mac, through the linked environment):** the headless variant of step 2 plus the transcript grep (paste).
- **User-checks:** step 2 once through the T3 Code UI on each machine; the brief at session start reads sensibly.

**Done when:** every check passes on both machines. This is the version's acceptance line.
