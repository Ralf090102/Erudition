# 22 scoped-lint: eval

## Checks

1. **Claude-runs.** Twin vaults that differ only in what `acme` can't see (a personal note that is there or not, a namesake, a note that uses the image, a link's target): its output is the same byte for byte, times too within noise. This is run for every rule, and a broken variant of each rule that reads the full scan fails it.
2. **Claude-runs.** The findings by hand on a built vault, as a command and at Stop.
3. **Claude-runs.** A path outside its zones, one that doesn't exist, `..`, a link out; an account that was revoked; a hostile `erudition.toml` in the working folder changes nothing.
4. **Claude-runs.** The canary sweep runs the command.
5. **Claude-runs, live.** On the real vault as the work account: it runs, and every line names a note it may read.

## Done when

1 to 5 pass, 1 to 3 shown failing first.
