# Coverage at the start of ticket 13 (check 4)

Full suite at 123d5d8, in-process only (`pytest --cov=erudition --cov-branch`, Python 3.11, macOS). The reduced suite must not miss more statements or branches than this, per file.

```
Name                        Stmts   Miss Branch BrPart  Cover
-------------------------------------------------------------
erudition/__init__.py           1      0      0      0   100%
erudition/__main__.py           2      2      0      0     0%
erudition/access.py           690     10    294      5    98%
erudition/access_cli.py       706    125    252     34    81%
erudition/bootstrap.py        703      3    264      6    99%
erudition/cli.py               50     10     22      5    79%
erudition/config.py            57      0     18      0   100%
erudition/dailynote.py        112      2     28      0    99%
erudition/denyrules.py        139      0     34      0   100%
erudition/digest.py           339      7    114      6    97%
erudition/doctor.py           546      1    182      3    99%
erudition/gate.py              81      0     24      0   100%
erudition/git_utils.py        181      2     68      0    99%
erudition/gitsource.py        150      0     44      0   100%
erudition/guard.py            193      0    110      2    99%
erudition/hooks.py            702      5    222      5    99%
erudition/installed.py        150      2     58      1    99%
erudition/interface.py        162      0     32      0   100%
erudition/launch.py            32      0      4      1    97%
erudition/lint.py             456      0    194      1    99%
erudition/logline.py          297     21     82      3    93%
erudition/manifest.py         120      0     24      0   100%
erudition/memory_sync.py       28      0     14      0   100%
erudition/pending.py          224      0     60      0   100%
erudition/redact.py            53      0     16      0   100%
erudition/refusals.py          63      0     16      2    97%
erudition/render.py           346      4     88      3    98%
erudition/search_index.py      69      0      8      0   100%
erudition/server.py           470     10    138      4    97%
erudition/state.py             43      0      8      1    98%
erudition/suggest.py          145      2     48      0    99%
erudition/summarise.py        129      9     30      4    92%
erudition/transcript.py       234      0    114      5    99%
erudition/upgrade.py          490     58    140      8    87%
erudition/verdicts.py          67      0     18      1    99%
-------------------------------------------------------------
TOTAL                        8230    273   2768    100    96%
```
