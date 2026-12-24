# v21/12: 0.22.0, released and installed

2026-12-24, on the Mac this is built on (macOS, Python 3.15), with two builders and another project's tests working beside it: a load of 32 to 55.

| Check | Result |
|---|---|
| 1 the release | run "Release e588484" on the merge's commit: decide, build, publish and tag green; on PyPI; the wheel's 128 files are the source's, byte for byte; tag `v0.22.0` made by the run |
| 2 the first move, sessions open | `uvx --from erudition-mcp==0.22.0 erudition upgrade` from uv's 0.21.0: 46 s, exit 0, `erudition --version` 0.22.0. Six programs of open sessions went on in 0.21.0. The page's server was started anew in 0.22.0 by the upgrade |
| 2 `--back` | exit 1, "there is no version before 0.22.0 to go back to": uv's old install doesn't count. **Can first be tried after 0.23.0** |
| 2 doctor | the personal account: nothing fails. The work account: `notes` failed, since the pins file it was granted wasn't there. Without the file the floor is the pin, so that is no fault: cured in 0.23.0 |
| 2 git-guard | the work account's session was refused, by the installed 0.22.0, a shell text that named the access commands |
| 3 the pin | the work account: 0.99.0 is refused ("is not on PyPI (yet?)"), 0.22.0 "is already pinned". A newer one than the floor comes with 0.23.0 |
| 4 Windows | open: `upgrade` and `doctor` need a personal session there |

## 06's checks 4 and 5 again, on 0.22.0

| Check | Result |
|---|---|
| nothing changes for 20 s | no vault file read, no document sent, in the fourth try: agents wrote during the first three |
| the largest of 7 project pages | 40.8 KB (limit 45) |
| Inputs of the project with most sessions (200), asked again | 141 ms (limit 200) |

## What a person would find unclear

`--back` after the first move doesn't say why uv's version isn't one to go back to; `zone add` takes a path that isn't there without a word; and nothing says which sessions still use uv's old folder, which the upgrade asks to delete once they have ended. All three are in the backlog.
