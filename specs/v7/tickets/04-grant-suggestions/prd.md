# 04 grant-suggestions

**Goal:** when an account's grant widens, the personal account is offered the notes that newly reachable shared notes link to. Each offer is accepted or declined on its own. An accepted offer becomes an ordinary zone change that shows in the approve diff. The lock format does not change.

Grill: Q3–Q8 in `specs/v7/plan.md`; amended by the spec critic (shared-only zone offers, the scan gate, the prompt helper).

## Terms

- **Source zone:** a non-personal zone where, in the diff being approved, some non-personal account's grant is new or now includes `read`, or the zone's `notes` gained an entry.
- **Readers:** the non-personal accounts that hold `read` on the source zone in the table being approved. Accounts with only `log` or only `write` are not readers.
- **Source note:** a `.md` file under the source zone's `notes`.
- **Target:** a vault file a source note links to.
- **Reachable:** a target that `access.decide(table, reader, target, "read")` allows for every reader. Read the real signature in `access.py`. Per-account `deny` applies through `decide`.

## Link scan (new module `erudition/suggest.py`)

- Parse each source note with `lint.parse_note`.
- Resolve each link target with `lint.Resolver`, built once per run over the vault's file set. That set comes from `file_mtimes`, which skips dot folders, so a dot-folder target comes out unresolved.
- Before resolving, `suggest.py` strips a `#…` suffix (`lint.link_target` already does this). `[[t#^b]]` therefore resolves to `t`. `[[t^b]]` is not Obsidian syntax and gets no special handling.
- **Counted:**
  - wiki links `[[t]]` and `[[t|alias]]`
  - heading and block links `[[t#h]]` and `[[t#^b]]`
  - embeds `![[t]]`, including non-`.md` targets
  - wiki links inside frontmatter properties, because `parse_note` reads those lines and Obsidian treats property links as links
- **Not counted:**
  - anything inside code fences or inline code
  - markdown links `[x](p)` and markdown image embeds `![](x.png)` (`note.md_embeds`)
  - frontmatter `aliases`
  - URLs
- **Unresolved:** listed once as `unresolved`, not offered. This includes dot-folder and `.erudition/` targets.
- **Ambiguous:** a basename that matches more than one file. `Resolver` today picks the first sorted match, so add a `Resolver` method that returns every match. Reported as `ambiguous: grant by hand` and never offered.
- **Never grantable:** a target under `HARD_DENY` (it resolves, since `Memory/` and `System/` aren't dot folders). Reported as `never grantable`.
- **Silently skipped:** targets in the source zone itself, and reachable targets.
- **Another org's zone:** a target in a `professional/*` zone. Reported as `another org's zone: grant by hand` and never offered, so one keypress can't hand one client another client's zone.
- **Denied:** a target in a `shared/*` zone that every blocked reader already holds `read` on, so only their own `deny` blocks it. A zone grant would change nothing and the offer would come back on every run, so it's reported as `denied by an account's deny list: grant by hand` and never offered. Readers that lack `read` on the zone are still offered the grant. (Added in the bug sweep.)
- **One hop:** a target accepted in this run is not scanned for links of its own.

## Suggestion kinds (Q4)

| Target is | One prompt per | Accepting writes | Prompt shows |
|---|---|---|---|
| personal (no zone claims it) | target file | the path appended to the source zone's `notes`, after the scan gate (below) | `⚠ widens into personal:` with each account granted on the source zone and its actions there; `access export <zone> will carry this file`; the source notes that link it |
| in a `shared/*` zone Z | zone Z | `{zone = Z, allow = ["read"]}` merged into each reader that can't read Z (union with an existing Z grant) | Z's ID and file count, the linked targets in Z, the readers that gain it |

- Prompts come in order: zone grants (by zone ID), then personal targets (by path).
- After each accept, recompute reachability, so a later prompt made moot by an earlier accept is skipped.
- **Scan gate.** Before an accepted personal target is written, run the same personal-content scan that `zone add` and `zone grant` run for a shared zone (`_scan_gate` → `prescan`, about `access_cli.py:579`) on that file. Hits are shown and need their own `[y/N]`.
- **The prompt helper.** It is new and separate from `_confirm`. It returns False under `--yes` and without a terminal (`_confirm` returns True under `--yes`). EOF also counts as no.

## Where suggestions are offered (Q7, Q8)

**`erudition access approve`:**
1. Print the diff of the live table against the lock, as today.
2. Find the source zones from that diff and print the scan's report lines: unresolved, ambiguous, never grantable, another org's zone.
3. Prompt for each suggestion.
4. If any were accepted:
   1. Apply them to the manifest through the existing `set_table` / `_write_manifest` path (atomic, restored on a load failure, as `zone grant` does).
   2. Reload the table.
   3. Print `Diff with the accepted suggestions:` and the new full diff.
5. Confirm with `_confirm` as today, then write the lock.
6. If the user declines the confirm after suggestions were written, print `Manifest updated with N suggestion(s); the lock was not written. Run erudition access approve again to apply it.` and exit as today's decline does.
7. Under `--yes` or without a terminal, print the suggestions under `Suggestions (not applied, needs an interactive run):`, accept none, and approve the diff as today.

A first approval (no valid lock) treats every grant as new.

**`erudition zone grant <account> <zone> <actions>`:**
- After it writes the grant, it runs the same scan with the granted zone as the source zone (only if the grant includes `read`), then the prompts and the apply path.
- It ends with today's `Run erudition access approve to apply it.`
- Under `--yes` or without a terminal it lists the suggestions and applies none.

**`erudition access suggest <zone>` (new):**
- Personal account only, like the other access commands.
- Scans every note of `<zone>` against the live table, regardless of the diff. It prompts and applies the same way, then ends with `Run erudition access approve to apply it.`
- Without a terminal it lists the suggestions and exits 0.
- An unknown zone, `personal` or a `professional/*` zone is an error (exit 2).

**`erudition access show <account>`:**
- Gains a section `Linked, not granted:` with one line per target that the account's readable shared zones link to and that it can't read, each with its kind: `personal`, `zone <Z>`, `ambiguous`, `another org's zone`.
- `none` when empty.

**git-guard** (the one change to `erudition/guard.py` in v7): add `suggest` and `show` to the `access` verbs in `_ADMIN`, so a work shell can't reach them through `env -u CLAUDE_CONFIG_DIR`. `suggest` writes the manifest, and `show` now lists personal note names. Build this ticket on a `v7/build` that already contains 0.7.4's guard fix, to avoid a conflict.

**Manifest rewrites:** `set_table` drops comments inside the one table it rewrites, as `zone grant` does today. The README line says so.

## Crash safety

The manifest is written before the lock. A crash between the two leaves the accepted change in the manifest, and the next `approve` shows it in its diff and completes it. Running approve again right after a full approve offers nothing new.

## Cross-version compatibility (Q3)

`tests/test_compat_lock.py`, marked `compat`:
1. Builds a fixture vault and accepts one suggestion of each kind through the real code path (with a fake prompt answering yes).
2. Approves.
3. In a fresh temp directory (never the repo root, or the local package would be imported), runs `uv run --no-project --isolated --with erudition-mcp==0.7.3 python -I -c …` to:
   - assert `erudition.__version__ == "0.7.3"`
   - load the manifest with `load_manifest`
   - load the lock with `access.load_lock` and assert it parses
   - assert `access.approval_line(vault, manifest) is None`, meaning the lock matches the live table

**Wiring:**
- `pyproject.toml`: the `compat` marker, and `addopts` becomes `-m 'not smoke and not compat'`.
- `.github/workflows/tests.yml`: a `compat` job on ubuntu with Python 3.13. It installs `uv` (`astral-sh/setup-uv`), sets `ERUDITION_REQUIRE_COMPAT=1` and runs `pytest -m compat`.
- Locally the test skips when `uv` or the network is missing. With `ERUDITION_REQUIRE_COMPAT=1` set, a skip becomes a fail.

## Files

**May touch:**
- `erudition/suggest.py` (new)
- `erudition/access_cli.py` (approve, `zone_grant`, `show`, the new `suggest` subcommand and its parser)
- `erudition/lint.py` (only the new `Resolver` method that returns every match; no change to lint rules or output)
- `erudition/guard.py` (the `_ADMIN` regex only)
- `tests/test_suggest.py` (new), `tests/test_access_cli.py`, `tests/test_compat_lock.py` (new), `tests/test_guard.py` (or the guard test file that covers `_ADMIN`)
- `pyproject.toml` (marker and `addopts`)
- `.github/workflows/tests.yml` (the compat job)
- `README.md` (the access section's lines)

**Must not touch:** `erudition/access.py`'s lock writer, parser and schema (`lock_text`, `parse_lock`, `canonical`); the export function (01); `erudition/denyrules.py`; `erudition/bootstrap.py` and approve's post-lock steps (06).

**Depends on:** 01 (same file, `access_cli.py`), and 0.7.4 merged into `main` and then into `v7/build` (`guard.py`).
