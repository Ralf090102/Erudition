---
version: v10
status: done
signed_off: 2026-12-11
build: sequential
---

# v10: the summariser's measured prompt and environment (Erudition 0.11.0)

**Goal:** every digest draft is written by the prompt and the `claude -p` environment the digest eval measured as better than today's: `PROMPT` becomes the eval's v13 text, and the default summarizer runs with `--safe-mode --tools=`.

Scope source: the private digest eval's prompt hillclimb (its `plan.md`, "Step 9 hillclimb plan" and "Climb over" through "Owner side-by-side result", 2026-12-11), backlog "Digest summariser eval" (T4's flag half). Drafted by the design sub-agent on 2026-12-11; the owner signed it off on 2026-12-11, taking every recommended answer (D1–D8 below) and the known limits. No eval case, label or session text enters this repo.

## In scope

| # | Ticket | Decision |
|---|---|---|
| 01 | prompt-flags: `PROMPT` = the measured v13 text, byte for byte; `DEFAULT_SUMMARIZER` gains `--safe-mode --tools=`; `doctor` fails when the installed `claude` lacks a long option the summarizer passes | D2–D5 |
| 02 | docs-release: README digest section (default summarizer, safe mode, opt-out, the doctor check), Status line; then the 0.11.0 release PR | D6 |
| 03 | smoke-run: the real CLI drafts through the new default on a temp vault before the release; the real vault (Mac, then wingoat11) after it | D7 |

## Non-goals

- T1 (no draft for trivial or already-covered sessions), the eval's `build_cases.py` trivial-rule bug, main_work as a record (T3) question, and the "outcome = meaning first, at most one reference" preference: all to `backlog.md` (D1).
- Moving the eval harness into this repo (T4's second half): it stays private.
- Changing `WHAT_LIMIT` (90) or `OUTCOME_LIMIT` (60): v13 was measured at 90/60, and `summarise.py` already uses those values; the 140/80 variants (v6, v8, v12) all failed.
- Changing the model: `--model haiku` stays (D3).
- `record_for_llm` or anything else that shapes the record the summariser sees (T3).
- Changing how a reply is parsed, cut, scanned or refused.

## Evidence (the eval, 2026-12-11)

Measured by the private eval: the real `summarise()` per case, Haiku 5.5 served, Sonnet 5.5 judging, Claude Code CLI 2.1.339, flags `--safe-mode --tools=` in both arms. v1 is today's `PROMPT` (the eval's `v1.txt` has the same sha256 as `PROMPT` on `main`, `6ad2b811…`); v13 is the champion after 6 rounds.

- **Test split, v1 → v13**, non-trivial cases (n=74, 2 reps, 2 judgings per line, one judging session; ± is 1.96·sd/√n): quality **+0.114 ± 0.081** (0.759 → 0.872), rules pass **+0.169 ± 0.076** (0.736 → 0.905), main_work **+0.068 ± 0.063**, outcome_right **+0.078 ± 0.073**, concrete **+0.182 ± 0.087**; accurate +0.027 ± 0.068 and readable +0.020 ± 0.029 inside noise. Nothing falls. Drafted stratum (n=28): quality +0.168 ± 0.100. Fallbacks: 0 in both arms. The test split was untouched during the climb, so this is the train-overfit check; it passes the owner's ship rule.
- **Latency:** p95 5.98 s → 6.84 s (**+14%**, under the 20% limit the climb used); p50 4.07 → 5.33 s. v1's test rows ran earlier the same day, so latency is compared across sessions.
- **Cost:** per test run $0.130 → $0.225 (**+73%**); output tokens 363 → 628. Per summariser call the mean is $0.00059 → $0.00098, so about $0.001 per drafted session (the $0.002 figure is per case over the eval's 2 reps). Both arms ran under `--safe-mode`; production today runs without it, so today's per-call input cost is not what the eval measured.
- **Owner blind side-by-side** (20 test cases, rep 0, arm hidden, sides random): v13 preferred **10**, v1 **7**, same **3** (one-sided sign test p = 0.31, not significant at n=20). Under the climb's amended plan the winner ships if the owner prefers it, so v13 ships. The 7 v1 wins share a pattern: v13's outcome lists references where v1 says what the result means; that preference goes to the backlog.
- **Flags:** the climb's environment was settled at step 3 with `--safe-mode --tools=` fixed for every arm (eval decision 6: safe mode ships as the default if quality holds and fallbacks don't rise, with a CLI check in `doctor`). Probed on CLI 2.1.339 by the eval: `--safe-mode` skips CLAUDE.md, skills, MCP servers, hooks and plugins and still applies `settings.json` permissions; the CLI's help adds that admin-managed policy settings and the hooks of managed plugins still apply.

## Byte-for-byte: what the eval sent and what production will send

- The eval's `run_case.py` reads `prompts/v13.txt` with `read_text()` and assigns it to `summarise.PROMPT` unchanged (it only checks the four placeholders `{what}`, `{outcome}`, `{project}`, `{record}` are present), then calls the real `summarise()`, which runs `PROMPT.format(what=WHAT_LIMIT, outcome=OUTCOME_LIMIT, project=…, record=…)`. So the file's `{{ }}` are `str.format` escapes, exactly as in today's `PROMPT`, and the file's text (which ends `{record}\n`, as `PROMPT` does) is the literal value `PROMPT` takes. sha256 of `v13.txt`: `1f1a093eb1f2ffc7dbd9ab139fb40c74ea985ebd5d3ae2d408da144533d69b5f`.
- Limits: `v13.json` sets `what_limit` 90 and `outcome_limit` 60, equal to `WHAT_LIMIT` and `OUTCOME_LIMIT` in `summarise.py`.
- The eval ran `summarise.py` from commit `cf435b7`; `erudition/summarise.py` is unchanged on `main` since then (diff empty, 2026-12-11).
- argv: the eval's summarizer string was `<shim named claude> -p --model claude-haiku-5-5 --no-session-persistence --safe-mode --tools=`; `_command` appended `--output-format text --disallowedTools <11 tools>` because the shim's basename is `claude` (the shim swapped `text` for `json` only to record usage, and printed `result` as `text` would). Production after 01: `claude -p --model haiku --no-session-persistence --safe-mode --tools= --output-format text --disallowedTools <11 tools>`. The one difference is the model alias (D3).

## Decisions (signed off 2026-12-11)

Numbered as in the hand-off. Each line: the decision, why, and what it beat. The owner's answers, 2026-12-11:

- D1 scope: the three tickets 01–03; the rest to the backlog.
- D2 flags: in `DEFAULT_SUMMARIZER`.
- D3 model: keep `haiku`.
- D4 doctor: fails on a missing default option, warns on others.
- D5 prompt lock: a sha256 test.
- D6 version: 0.11.0.
- D7 Windows: CI tests, plus a wingoat11 step after the release.
- D8 build: sequential.


- **D1 Scope:** three tickets (01–03); T1, the `build_cases.py` bug, main_work/T3 and "meaning first" go to the backlog. Beat: folding T1 in (it needs its own count first, v9 Q2).
- **D2 Where the flags live:** in `DEFAULT_SUMMARIZER` (`manifest.py`). The opt-out is the existing `[automation] summarizer` key: a vault that sets it gets exactly its string. Beat: appending them in `_command` for every `claude` summarizer (no opt-out without a new key, and a custom summarizer would get flags it didn't ask for).
- **D3 Model:** keep `--model haiku`. The eval passed the full id `claude-haiku-5-5` in every row, so the alias itself is unmeasured; but on 2026-12-11 (CLI 2.1.339) `claude -p --model haiku --no-session-persistence --safe-mode --tools= --output-format json` served `modelUsage` key `claude-haiku-5-5` only, so the alias sends the same prompt to the same model today, and it follows future Haiku releases. 03 step 1 checks the key again and stops if it differs. Beat: pinning `claude-haiku-5-5` (identical to the eval, but stays on an old model once Haiku moves on, without a word).
- **D4 Doctor check:** in 01. When `[automation]` is enabled and the summarizer's command is `claude`, `doctor` runs `claude --help` and fails (`❌ summarizer`) if a long option the default passes (`--model`, `--no-session-persistence`, `--safe-mode`, `--tools`) is in the summarizer but not in the help; other unlisted options only warn, because some real options are hidden from `--help`. An older CLI exits 1 on `--safe-mode` (`error: unknown option`, checked on 2.1.339 with a made-up flag), and every draft would then fall back to its title without a word outside `digest.log`. Eval decision 6 made safe mode conditional on this check. Beat: no check (silent fallbacks); a version floor (the version that added `--safe-mode` is unknown; the help lists what the CLI accepts, hidden options aside); retrying without the flags (sends an unmeasured configuration).
- **D5 Lock the prompt by hash:** a test asserts sha256 of `PROMPT` is the measured v13 hash, next to behaviour tests (the four values reach the summarizer's stdin; the v13 rule headings are in it). A later prompt change must come from an eval and change the hash on purpose. Beat: substring checks only (a one-word drift passes).
- **D6 Version:** 0.11.0, because every new draft reads differently and the default command changes. Beat: 0.10.2 (a patch for a behaviour change).
- **D7 Windows:** wingoat11 is a post-release smoke step (both doctors, and the first hook run's `digest.log` line with 0 fallbacks), as v9 did. The eval ran every case on the Mac. 01's tests cover `--tools=` through non-POSIX `shlex` and a `claude.cmd` hop on the Windows CI leg; only the real node CLI behind the npm shim is unmeasured. A failure there degrades drafts to title fallbacks, which `digest.log` counts, and loses nothing. Beat: the eval plan's older line "after one baseline-vs-winner run on wingoat11" (superseded by step 9's "After", which names no such run; Windows-machine cases are in the test split already).
- **D8 Build mode:** sequential. Three tickets in a chain, one code ticket.

## Known limits (accepted at sign-off)

- The side-by-side preference (10–7–3) is not significant at n=20; the ship rule on the test split is the statistical evidence.
- A vault whose manifest already sets `[automation] summarizer` keeps its own string and gets neither flag; 03 checks the real vault for this.
- Cost per draft rises about 73% in the eval (≈ $0.0004 per draft).

## Spec critic (2026-12-11)

One fresh-context critic (read-only, strongest model), 17 items; each claim checked against the code, the CLI and the eval files before fixing. All fixed in the tickets:
- 01's doctor check: the help-matching rule is pinned as a regex anchored at two leading spaces with aliases (real help mentions options on 40-space description lines and has `--a, --b` alias entries); only options the default passes can fail, others warn (`--max-turns` and `--append-system-prompt-file` work but aren't in `--help`); `--help` runs through `summarise._run` (a plain timeout leaves an npm `.cmd` child holding the pipe on Windows) with a named `HELP_TIMEOUT_SECONDS`, and no `Options:` line warns; `parse_summarizer` and `is_claude` named as the shared interface; `--scope` runs record nothing; the doctor golden files stay unchanged; `FROZEN_CHECK_IDS` always changes; a Windows `claude.cmd` argv test; more mutations.
- 01's and 03's real-CLI doctor runs pass `--vault <temp vault>` from `env -u CLAUDE_CONFIG_DIR` (doctor is personal-only and ignores `ERUDITION_VAULT_PATH`, so it would have checked the real vault and overwritten its doctor cache).
- 03's checks name the real `Report` fields (`llm`, `fallback`, `refused`, `errors`, `would_write`) and drop the length check that `cut()` makes unfailable; steps 3–4 check the hook run's `digest.log` count line instead of a dry run that would skip the session as unchanged, and only counts go on the board; wingoat11's doctors and log line become Claude-runs after the owner's install.
- Temp manifests are written with the file tools: the work account's git-guard refuses a shell command naming the manifest file.
- D3 corrected: the eval used `claude-haiku-5-5`, not the alias; the alias was probed and served the same id; 03 step 1 checks the exact key.
- Safe-mode wording follows the CLI's help (managed policy and managed plugins' hooks still apply); 02 qualifies the README's "guards stay on" clause.
- 02's name grep made runnable (`grep -nowiE`, baseline 0); the README doctor list needs no change.
- Board: 03's steps 3–4 sit in wave 4, after 02's release.

## Amendments

- 2026-12-11 (build, code review of PR #92): does `--safe-mode` drop auth or routing set in user `settings.json`? Spiked on CLI 2.1.339 with throwaway `CLAUDE_CONFIG_DIR`s holding no login: no settings → `Not logged in` in both modes; an `env` block with an unreachable `ANTHROPIC_BASE_URL` and a fake key → both modes hang on the dead URL (the `env` applies); an `apiKeyHelper` that touches a marker file → the marker appears in both modes. So the default keeps `env` and `apiKeyHelper` auth, as the help's "Auth … work normally" says; no README caveat or doctor warning added. Also from that review: a summariser work folder that can't be created raises again instead of drafting a fallback (as on `main`), and `parse_summarizer('""')` raises.

## Post-release
- 2026-12-12 (close): the user closed v10. Done on the personal account: 0.11.0 pinned in the vault manifest and installed on the Mac (`erudition upgrade`; the vault sets no `summarizer`, so it takes the new default; `doctor --json` `summarizer` ok) and installed on wingoat11 (user). Left in `specs/backlog.md` "Left from v10 at close".
