# Baseline at `5a35ca2` (2026-12-12)

## Tests

`env -u CLAUDE_CONFIG_DIR uv run pytest -q`

```
1878 passed, 8 skipped, 2 deselected in 197.80s (0:03:17)
```

## Size

`uv run python specs/v11/measure.py`

```
                                   files     raw    code   tokens  docstr
erudition                             41   15805   11917    99062    2133
tests                                 73   21670   17116   140531     487
scripts                                3    1110     952     7061      98
```

## Surface

`specs/v11/oracle/` (15 MCP tools; `--help` of 9 commands and their subcommands) and `specs/v11/strings.txt` (2,340 distinct string constants). `oracle.py check` right after `write`: `oracle: identical`.

## Mutation score

Full package, mutmut 3.10.0, in a separate checkout of `5a35ca2` (`~/GitHub/.erudition-v11-work/mut-baseline`, log `mutmut.log`). Running; the table is appended here when it finishes.
