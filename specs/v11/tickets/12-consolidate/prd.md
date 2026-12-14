# 12 consolidate

What a per-module builder cannot see or was not allowed to touch. One builder, alone on the tree, after wave 2 is merged.

Follow `specs/v11/rules.md`. In this ticket no name is frozen: you may rename, move and merge across modules, and retarget tests accordingly.

## Inputs

`specs/v11/evidence/wave2-reports.md`: every wave-2 report's section 8 ("outside my files") and section 7 ("left, and why").

## Behaviour

1. **Duplicate helpers across modules** become one (examples to check, not a complete list: `same_folder`/`inside`/`personal_config_dir`/`env_config_dir` in both `access` and `scope`; `host_key` reached through `manifest` and `access`; `hooks._inside`; repeated "load config, load manifest, load interface" preambles; repeated argparse `--vault` handling; atomic-write and read-with-CRLF-normalised helpers).
2. **Modules that are one thing** merge when the merge removes import plumbing and no test or doc names the module path as an interface (candidates: `scope_cli` into `access_cli`, `workdir` into its users' common base, `terms`, `taxonomy`, `verdicts`, `state`, `refusals`). The `RUNNERS` table in `cli.py` follows.
3. **Lazy imports** that exist only to dodge a cycle the merges removed become plain imports, unless the hook start-up time rule in `rules.md` says otherwise (measure).
4. **`scripts/`**: `release_check.py`, `make_snapshot.py`, `transcript_grep.py` get the same treatment; a script nothing references (CI, README, tests) is reported, not deleted, unless it is clearly dead.
5. Every proposal in the wave-2 reports is either done or rejected with a reason in your report.

## May touch

`erudition/`, `tests/` (retargets), `scripts/`, `.github/workflows/` (only a path a moved script needs), `pyproject.toml`/`uv.lock` (packages list, `uv add`), `README.md`/`WHY.md`/`CLAUDE.md` (only where they name a module path that moved).

## Must not touch

`specs/`, `docs/`, the D8 frozen items, `__version__`.

## Depends on

03–11 merged.
