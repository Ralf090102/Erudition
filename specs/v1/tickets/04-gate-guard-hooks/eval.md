# 04 Gate + guard hooks: eval

**git-guard**
- [ ] Each of the 9 patterns blocks with exit 2 and the message; `git status` and `git log` pass.
- [ ] Missing `tool_input` or bad JSON → exit 0.

**ticket-gate** (cases ported from the current script)
- [ ] Path outside `projects_root` → allow. Root unset → allow.
- [ ] Exempt project without `specs/` → allow; with `specs/` → gated.
- [ ] `specs/`, `.claude/`, `docs/`, `CLAUDE.md`, `AGENTS.md`, `CONTEXT.md` → always allowed.
- [ ] Some plan `building` or `maintenance` → allow; only `planning` plans → block with the "still planning" message.
- [ ] Latest plan `done`: existing file → allow; new file → block with the polish message.
- [ ] `v10` sorts after `v2`.
- [ ] Case: `d:\github\erudition\x.py` matches root `D:\GitHub` on Windows.

**Done when** every box passes on the CI matrix and the messages match the current scripts' wording (apart from the exempt-list location).
