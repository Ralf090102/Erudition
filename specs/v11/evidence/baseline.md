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

Full package, mutmut 3.10.0, in a separate checkout of `5a35ca2` (`~/GitHub/.erudition-v11-work/mut-baseline`), Python 3.11, with the tests `pyproject.toml`'s `[tool.mutmut]` leaves out (stress, smoke, model concurrency, code rules, the stdio canary and concurrency-accounts files, the bare-interpreter child test). Finished 2026-12-13. Per-mutant results: `mutants-baseline.txt`.

| status | mutants |
|---|---|
| killed | 20,372 |
| timeout (counted as killed) | 8 |
| survived | 5,845 |
| no tests | 634 |
| suspicious | 7 |
| **total** | **26,866** |

Score: (killed + timeout) / total = 20,380 / 26,866 = **75.9%**; over mutants some test reaches (total − no tests) = 20,380 / 26,232 = **77.7%**.
