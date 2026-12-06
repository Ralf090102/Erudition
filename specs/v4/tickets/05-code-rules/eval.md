# 05 code-rules: eval

- **Claude-runs:** R1–R4 pass on HEAD after the refactor.
- **Claude-runs (bites):** on a scratch copy, add `subprocess.run(["git", "status"], capture_output=True, text=True)` to `render.py`; R1, R2, R3 and R4 each fail with their message (paste). Revert.
- **Claude-runs:** full `pytest`, `ruff`, `mypy` green; `rg -n '\["git"' erudition` lists only `git_utils.py` (R3 itself is the authority).

**Done when:** every rule has been seen failing once and passes on the tree.
