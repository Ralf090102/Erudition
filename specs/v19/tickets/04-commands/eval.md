# 04 commands: eval

## Checks

1. **Claude-runs.** A pytest table on `said` for acme: `git push origin client-x` → `git push`; `git frobnicate x` → `git`; `uv run pytest -q` → `uv run pytest`; `npx vitest run` → `npx vitest`; `./deploy acme-prod` → `deploy`; `cd /code && FOO=1 make build` → `make`; `env sudo docker compose up` → `docker compose`; `cat secrets.txt | grep key` → `cat`. And for personal the first line in full. Fails before the event exists.
2. **Claude-runs.** A transcript fixture: an error result gives `failed: true`, a missing result no `failed`; 250 commands keep the newest 200 and `commands_more: 50`; Story's other events are unchanged in count.
3. **Claude-runs.** `test_canary_v6.py`: a planted client name and a secret-looking string in a work account's command arguments never appear in any answer to acme.
4. **Claude-runs.** Page check: no toggle without commands; toggle → command lines interleaved in time order, "failed" muted (its colour is `--text-muted`); toggle state survives a reload of the tab; axe passes.

## Done when

Checks 1 to 4 pass, 1 and 4 shown failing first.
