# 15: 0.26.0 in real use

## The week before

Taken on 2026-12-30 between 11:25 and 11:29 (UTC+8) with `scripts/hook_speed.py --program <the installed one>`, with 0.25.0 installed and the machines in ordinary use. Without `--program` a checkout's `.venv` comes first on PATH: a first pass on the PC measured 0.24.1 that way and was thrown away.

**The two frequent hooks** (`--run`, medians of 25, in turns with a bare start of the same Python):

| | Mac, work account | Mac, the owner's | PC, work account | PC, the owner's |
|---|---|---|---|---|
| a bare start of Python | 12 ms | 12 ms | 51 ms | 50 ms |
| `git-guard` | 55 ms, 4.7 starts | 58 ms, 5.0 | 247 ms, 4.9 | 245 ms, 4.9 |
| `prompt` | 127 ms, 11.0 starts | 133 ms, 11.3 | 466 ms, 9.2 | 446 ms, 8.9 |

**What Claude Code wrote down** (`--real --days 7`, 2026-12-24 to 30): how often, the median and the 95th percentile.

| | Mac, work account | Mac, the owner's | PC, work account | PC, the owner's |
|---|---|---|---|---|
| `session-start` | 559: 2,143 and 4,075 ms | 1: 2,731 ms | 154: 6,018 and 22,456 ms | 3: 16,748 and 28,764 ms |
| `stop` | 897: 659 and 3,077 ms | 2: 1,646 and 2,894 ms | 179: 1,968 and 8,830 ms | 3: 4,421 and 4,471 ms |
| `repo-start` | – | 62: 1,870 and 4,557 ms | – | 47: 4,888 and 18,566 ms |
| `repo-stop` | – | 39: 182 and 5,268 ms | – | 93: 1,669 and 10,060 ms |
| `thread-filter` | 387: 146 and 370 ms | – | 9: 360 and 1,904 ms | – |

The owner's sessions in the vault itself are too few to compare (rule 4 of the ticket wants 100 starts); in code repos they were 62 and 47.

**The page's server** (`--server`): on the Mac 42.4% of a core over 30 seconds, with 17.4 questions and 12.1 documents built a second; since its start 33.9 hours before, 49.3%, with 16.6 questions and 10.1 documents. On the PC no server ran.
