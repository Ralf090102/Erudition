# 01 prompt-flags: eval

Built test-first (`tdd`). Each test encodes a fact checked outside the code: the eval's measured prompt and flags, and the CLI's own help layout and exit behaviour.

**Shell note for this machine's work account:** the git-guard refuses any Bash command that names `machines.toml`. Temp manifests are created and edited with the Write/Edit tools (or by a fixture helper), never named on a command line.

- **Claude-runs (test):** `hashlib.sha256(PROMPT.encode()).hexdigest() == "1f1a093eb1f2ffc7dbd9ab139fb40c74ea985ebd5d3ae2d408da144533d69b5f"`. Fails on `main` (today's hash is `6ad2b811…`). Run once from the work account: `shasum -a 256 ~/Evals/digest/prompts/v13.txt` prints the same hash; paste both.
- **Claude-runs (test):** with the fake summarizer from `test_summarise.py`, the stdin it receives equals `PROMPT.format(what=90, outcome=60, project=<p>, record=<r>)`, contains `at most 90 characters` and `at most 60 characters`, the project and the record, and the v13 section headings `Main work:`, `Only what was done:`, `Leave out housekeeping:`, `The outcome:`.
- **Claude-runs (test):** `DEFAULT_SUMMARIZER` through `_command` with a fake executable named `claude` on `PATH` gives exactly `[<claude>, "-p", "--model", "haiku", "--no-session-persistence", "--safe-mode", "--tools=", "--output-format", "text", "--disallowedTools", <the 11 tools in today's order>]`. Fails on `main` (no `--safe-mode`). Runs on the Windows CI leg too, which covers `--tools=` through non-POSIX `shlex`.
- **Claude-runs (test, Windows only, skipped elsewhere):** a fake `claude.cmd` on `PATH` (the `test_bootstrap.py` pattern) that writes the argv it receives; `summarise()` with the default summarizer → the recorded argv holds `--safe-mode` and `--tools=` intact through `cmd.exe`.
- **Claude-runs (test):** an `[automation] summarizer = "claude -p --model haiku"` manifest yields that string and an argv without `--safe-mode` or `--tools=` (the opt-out). `test_manifest.py`'s default assertion moves to the new string.
- **Claude-runs (tests):** `parse_summarizer` raises on `""` and on `'claude "-p'`; `is_claude` is true for `claude`, `claude.cmd`, `CLAUDE.EXE`, false for `claude-dev`.
- **Claude-runs (tests):** doctor's `summarizer` check, with a fake `claude` whose `--help` prints a fixture copied from the real 2.1.339 help with its layout (the `Options:` line, the four default options' entries, a `--allowedTools, --allowed-tools <tools...>` alias entry, and description lines indented 40 spaces):
  - all options present → `ok`;
  - the fixture without the `--safe-mode` entry → `fail` naming `--safe-mode`, with the fix text;
  - a fixture where `--tools` appears only on a 40-space description line → `fail` naming `--tools`;
  - a summarizer with `--allowed-tools Read` (an alias) → `ok`;
  - a summarizer with `--max-turns 1` (absent from help) → `warn`, not `fail`;
  - `--help` exits 1 → `warn`; prints nothing → `warn`; sleeps past `HELP_TIMEOUT_SECONDS` (patched to 1) → `warn`;
  - automation disabled → no `summarizer` record; a non-claude summarizer → `ok` "custom command, not checked"; a summarizer word not on `PATH` → `fail`; `summarizer = ""` → `fail`;
  - `doctor --scope <account>` with automation enabled → no `summarizer` record;
  - `doctor --json` carries the record; `FROZEN_CHECK_IDS` includes `summarizer`.
- **Claude-runs:** `git diff --exit-code tests/fixtures/doctor_golden/` after the full suite: the golden files are unchanged.
- **Claude-runs (real CLI):** a temp vault with `[automation] enabled = true` and no `summarizer` key, then `env -u CLAUDE_CONFIG_DIR uv run erudition doctor --vault <temp vault>` (doctor is personal-only and ignores `ERUDITION_VAULT_PATH`; `--vault` keeps the real vault's doctor cache untouched). Only the `summarizer` line is the check, not the exit code: `✅ summarizer: claude -p --model haiku --no-session-persistence --safe-mode --tools=`. Then with `summarizer = "claude -p --safe-mode-bogus"` (not a default option): `⚠️ summarizer: claude --help doesn't list --safe-mode-bogus …`. Then, back on the default, a fake `claude` put first on `PATH` whose help is the real help minus the `--safe-mode` entry: `❌ summarizer: claude has no --safe-mode …`. Paste all three.
- **Claude-runs (mutations, each shown failing a test once):** restore the v1 `PROMPT` (hash test); drop `--safe-mode` from the default (argv test); drop the regex anchor (40-space description test); relax the anchor to any leading whitespace (same test); make every missing option a `fail` (`--max-turns` test).
- **Claude-runs:** `env -u CLAUDE_CONFIG_DIR uv run pytest -q` all pass; `uv run ruff check` and `uv run mypy erudition` clean; R5 comment rule passes.

Done when every check above passes and its output is on the board.
