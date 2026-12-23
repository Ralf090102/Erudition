# 07 install-facts (spike)

How two versions of Erudition can be installed at once, and how a machine switches between them. No product code; 09 is amended from the answers before it is built.

## Questions

1. **The launcher.** `erudition` on the PATH must be one file that never changes with a version, since Windows locks a running one. Which form works when Claude Code starts it as a hook, as an MCP server and from Git Bash, cmd and PowerShell: a small tool of its own installed by uv (its `.exe` is uv's), a copied Python launcher, a `.cmd`? On macOS and Linux: a shell script, or the same tool?
2. **Its cost.** Hooks run before every shell command. The time from start to exit of `erudition --version` and of `erudition hook git-guard` on a harmless command, direct and through each launcher, median of 30, on both machines. The limit 09 will be held to: 40 ms more on the Mac, 80 ms on Windows.
3. **A version's folder.** `uv tool install` with its own `UV_TOOL_DIR` and `UV_TOOL_BIN_DIR`, or `uv venv` and `uv pip install`. Size on disk, time, what happens offline, whether a killed install leaves something that looks finished.
4. **Running sessions.** With an MCP server and the page's server of version A running: B is installed beside it, the pointer is switched, A goes on answering, a new session gets B. Then A's folder is deleted: what happens on each system?
5. **The switch itself.** A pointer file replaced by rename while 50 hooks a second start: does one ever fail or read half a file?
6. **The first move.** From today's uv tool install, with Claude sessions open on Windows: can the running `erudition.exe` be renamed away and the launcher put in its place (Windows allows renaming a running program)? If not, what is the least that has to be closed?
7. **Going back** to an 0.20.0 install by hand if the launcher breaks: the exact commands.

## Behaviour

- On the Mac in a scratch home (`HOME`, `UV_TOOL_DIR`, `UV_TOOL_BIN_DIR` set). On Windows the same in a scratch folder, by an agent there; the machine's real install isn't touched.
- Published versions 0.19.0 and 0.20.0 are the two versions.
- `specs/v21/evidence/install.md`: one answer a question with its numbers and commands, then what 09's rules 2 to 5 and 8 should say, with the option each beat.

## Files

**May touch:** `specs/v21/evidence/install.md`, `specs/v21/tickets/09-versions/`.

## Depends on

Nothing.
