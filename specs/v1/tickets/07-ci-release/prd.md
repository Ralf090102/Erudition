# 07 CI matrix + 0.3.0 release

## Behaviour
1. **CI:** `.github/workflows` test job runs on `windows-latest`, `macos-latest`, and `ubuntu-latest` × Python 3.11 / 3.13.
2. **Bootstrap smoke job** (ubuntu): install the package, run `erudition bootstrap --yes --home $RUNNER_TEMP/home --vault tests/fixtures/vault` with a fake `claude`, then `erudition doctor --home …`; both must exit 0.
3. **Docs:** README gets "Machine manifest", "Bootstrap and doctor", and "Hooks" sections, plus a "Portable hooks" settings snippet replacing the `python -m` one. The docs stay generic: example vault named `my-vault`, never Eru. `erudition.example.toml` documents the user config location and `manifest_path`.
4. **Release:** `__version__ = "0.3.0"`; build; `twine upload` by hand (the user runs the upload); then confirm `uv tool install erudition-mcp==0.3.0` works in a clean venv.

## Clarifications while building (2026-12-05)
- The docs check surfaced a hardcoded `eru` MCP name in bootstrap: replaced by `[bootstrap] mcp_name` (default `erudition`), logged under Amendments in `plan.md`. This touched `erudition/manifest.py`, `bootstrap.py`, `doctor.py` and their tests, outside this ticket's file list, because the eval's grep can't pass otherwise.
- The fixture vault's import target is `global-instructions.md`, not `CLAUDE.md`: a file of that name in the repo would auto-load into Claude Code sessions as project instructions.
- The smoke job runs doctor without `--vault`, so it also proves the vault is found through the user config bootstrap wrote, and runs bootstrap a second time to check it changes nothing.
- The fixture manifest pins no `erudition_version` (doctor gives ⚠️, exit 0), so a release doesn't break CI.
- `__version__` is bumped in the same commit as the CI change, so the user pushes once; the upload still waits for green CI.

## Non-goals
No publish automation beyond what exists. No 3.12 job (3.11 and 3.13 bracket it).

## Files
May touch: `.github/workflows/*.yml`, `README.md`, `WHY.md` (only if a statement there becomes false), `erudition/__init__.py`, `erudition.example.toml`, new `tests/fixtures/vault/**`.
Must not touch: the Eru vault.
