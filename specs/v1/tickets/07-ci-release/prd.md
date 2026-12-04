# 07 CI matrix + 0.3.0 release

## Behaviour
1. **CI:** `.github/workflows` test job runs on `windows-latest`, `macos-latest`, and `ubuntu-latest` × Python 3.11 / 3.13.
2. **Bootstrap smoke job** (ubuntu): install the package, run `erudition bootstrap --yes --home $RUNNER_TEMP/home --vault tests/fixtures/vault` with a fake `claude`, then `erudition doctor --home …`; both must exit 0.
3. **Docs:** README gets "Machine manifest", "Bootstrap and doctor", and "Hooks" sections, plus a "Portable hooks" settings snippet replacing the `python -m` one. The docs stay generic: example vault named `my-vault`, never Eru. `erudition.example.toml` documents the user config location and `manifest_path`.
4. **Release:** `__version__ = "0.3.0"`; build; `twine upload` by hand (the user runs the upload); then confirm `uv tool install erudition-mcp==0.3.0` works in a clean venv.

## Non-goals
No publish automation beyond what exists. No 3.12 job (3.11 and 3.13 bracket it).

## Files
May touch: `.github/workflows/*.yml`, `README.md`, `WHY.md` (only if a statement there becomes false), `erudition/__init__.py`, `erudition.example.toml`, new `tests/fixtures/vault/**`.
Must not touch: the Eru vault.
