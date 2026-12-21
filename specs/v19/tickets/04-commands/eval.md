# 04 commands: eval

## Checks

1. **Claude-runs.** A pytest table on `said` for acme, failing before the event exists:
   `git push origin client-x` → `git push`; `git frobnicate x` → `git`; `uv run pytest -q` → `uv run pytest`; `uv run --with acme-pkg pytest` → `uv run pytest`; `uv run acme_job.py` → `uv run a script`; `npx vitest run` → `npx a script` (vitest isn't listed); `npx @acme/deploy` → `npx a script`; `npm run acme-build` → `npm run`; `./acme-prod-migrate.sh` → `a script`; `"/Clients/Acme Corp/run"` → `a script`; `TOKEN="a b" curl x` → `curl`; `cd /code && FOO=1 make build` → `make`; `env sudo docker compose up` → `docker compose`; `cat secrets.txt | grep key` → `cat`; `echo "unclosed` → `a command`.
   For personal: the first line in full, a planted `API_KEY=…` masked by `redact`, a 300-character line cut at 200 with "…".
2. **Claude-runs.** A transcript fixture: an error result gives `failed: true`, a missing result no `failed`; 250 commands keep the newest 200 and `commands_more: 50`; Story's other events and its "Show more" are unchanged.
3. **Claude-runs.** `test_canary_v6.py`: a client marker planted in a work thread's command in each position (argument, script name, package after `npx`, file after `uv run`, flag value, quoted path, assignment value) never appears in any answer to acme.
4. **Claude-runs.** Page check: no toggle without commands; toggle → command lines interleaved in time order and a run of reads split around a command; "failed" in `--text-muted`; "N earlier commands" at the end; the toggle survives a reload of the tab; axe passes.

## Done when

Checks 1 to 4 pass, 1 and 4 shown failing first.
