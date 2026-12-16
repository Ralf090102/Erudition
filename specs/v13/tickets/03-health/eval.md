# 03 health: eval

- **Claude-runs:** on a temp vault with git sync on and this host listed, `erudition doctor --vault <v>` creates the file. Its content holds neither the vault path, the home path nor a detail text of the cached document (the test takes those strings from the cache).
- **Claude-runs:** a second run at once leaves the file's bytes and mtime unchanged; with the clock 25 hours on, it is rewritten; with a check newly failing, it is rewritten at once.
- **Claude-runs:** git sync off, and host not listed: no file.
- **Claude-runs:** a `health` folder that can't be written: one stderr line, stdout still parses as JSON, same exit code.
- **Claude-runs:** `read_all` over six hosts, one per state, gives the six states. Change the 7-day limit to 70: the `silent` case fails.
- **Claude-runs:** two clones of one vault, each publishing as its own `ERUDITION_HOST`, pull and push: no conflict, each reads both.
- **Claude-runs:** `doctor.run` called in-process as a work account (a lock fixture in the test file), past the CLI's own refusal: nothing is written.
- **Claude-runs:** git sync off and three hosts listed: `read_all` returns this machine only.

Done when pasted on the board and the suite, ruff and mypy are clean.
