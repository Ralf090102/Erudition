# 06 release-21

## Behaviour

1. `README.md`: the page's address and how a tab comes back, the 7 days and the hash, what updates live, Story's reads and routine commands, `shared_identity`, the resolution order for an account. `DESIGN.md` and `CLAUDE.md`: the new modules, the bar, the new rows.
2. `bug-sweep` over the version's diff so far; confirmed findings fixed, each with a test.
3. The page checks whole, with shots, on the merged tree; `scripts/page_speed.py` on the real vault.
4. `release/0.21.0` sets `__version__` and nothing else; merged on green; the Release run for that merge SHA says "releasing 0.21.0" and is green.
5. The Mac takes it with `erudition upgrade --to 0.21.0`. The pin stays: until 0.22.0 only the personal account can change it, so doctor's version line fails there and nothing else may. Windows waits for 0.22.0.
6. **A first look at D19:** the next three threads that start on the Mac are looked for in a tab that was open before, and the result is written into the evidence.

## Files

**May touch:** `README.md`, `DESIGN.md`, `DIRECTION.md`, `CLAUDE.md`, `erudition/__init__.py` (release branch only), `specs/v21/evidence/`, `specs/board.md`, any file a confirmed finding needs.

## Depends on

03, 04, 05.
