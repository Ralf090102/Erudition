# 08 pins: eval

## Checks

1. **Claude-runs.** A table by hand of file × manifest × installed → pin, doctor's line, the session start's line, Home's: absent, equal, above, below the floor, not a version, broken TOML, an unknown table beside it. Each reader on the same cases, so that none differs.
2. **Claude-runs.** `published` against recorded answers of PyPI: right, yanked, one file without an attestation, another repository, another workflow, another environment, 404, a timeout, HTML in place of JSON. Each but the first refuses. Live once: 0.20.0 passes, and a version that doesn't exist is refused.
3. **Claude-runs.** `erudition pin`: as `acme` with the grant and without; lower than the pin; twice; two at once leave a whole file; the comment and the other table stay; a vault that isn't a git repo.
4. **Claude-runs.** `upgrade` with the file naming a version someone else published: refused before uv runs. A broken variant without the check at install fails this. With `UV_INDEX`, `UV_DEFAULT_INDEX` and a `uv.toml` naming a stand-in index that serves another wheel of the same version: that one is never asked and never installed; a wheel whose hash differs is refused.
5. **Claude-runs.** `acme` can't widen anything through the file: the canary sweep, and a pin of 9.9.9 leads to a refusal and no install.
6. **Claude-runs.** A Stop pushes a changed pins file and still holds the manifest.

## Done when

1 to 6 pass, 1 to 5 shown failing first.
