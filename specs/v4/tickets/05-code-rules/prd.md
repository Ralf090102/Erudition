# 05 code-rules

**Goal:** AST checks in `tests/test_code_rules.py` that turn Erudition's subprocess and git bug classes into failing tests. Each failure names the rule, `file:line`, and the fix.

**Rules over `erudition/*.py`:**
- **R1 timeout:** every `subprocess.run` / `check_output` call passes `timeout=`. `Popen` is allowed only in `launch.py`, `summarise.py`, `installed.py`, each of which must bound it (`wait`/`communicate` with a timeout, or detached fire-and-forget in `launch.py`).
- **R2 return code:** every `subprocess.run` result is checked: `check=True`, or the result's `.returncode` is read in the same function, or it is returned to a caller.
- **R3 one git module:** an argv starting with `"git"` appears only in `git_utils.py`.
- **R4 encoding:** a subprocess call with `text=True` also passes `encoding=` (the cp1252 class fixed in v3 polish).

**Refactor to pass:** a public `git_utils.run_git(repo, *args, timeout=...)` (UTF-8, `errors="replace"`); `gitsource._git`, `doctor.py:214` (`git ls-files`, no timeout today) and `commit_write` call it. Add the missing timeout and `encoding=` to `bootstrap.py:506` (`mklink`), and `encoding=` to `bootstrap.py:66` (the `claude` CLI run).

**Non-goals:** a lint plugin; rules beyond these four (new ones only after a correction repeats).

**May touch:** `tests/test_code_rules.py`, `erudition/git_utils.py`, `gitsource.py`, `doctor.py`, `bootstrap.py` (the calls at lines 66 and 506 only), and `launch.py` / `summarise.py` / `installed.py` only where a rule flags them. **Must not touch:** `logline.py`, `server.py`, `pending.py`, `state.py` (02 runs in the next wave).

**Depends on:** nothing.
