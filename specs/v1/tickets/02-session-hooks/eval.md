# 02 Session hooks: eval

- [ ] SessionStart with `CLAUDE_PROJECT_DIR` set and no env vars → note injected.
- [ ] Version pin differs → warning line present; equal → absent; no pin → absent.
- [ ] Unknown host → warning line present.
- [ ] Stop destination: env override > `transcript_path` sibling > slug fallback (three tests); slug of `D:\GitHub\Eru` is `D--GitHub-Eru`.
- [ ] Vault memory folder missing → nothing written or deleted; stderr says refused.
- [ ] Destination missing → created and filled.
- [ ] Garbage stdin, bad vault path, exception inside sync → stdout `{}`, exit 0, stderr non-empty.
- [ ] Live check (Windows): an Eru session with the new hook command loads `CURRENT.md` and mirrors memory.

**Done when** every box passes.
