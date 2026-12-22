# 04 commands: eval

## Checks

1. **Claude-runs.** A pytest table on `said` for acme, failing before the event exists:

   | command | said |
   |---|---|
   | `git push origin client-x` | `git push` |
   | `git frobnicate x` | `git` |
   | `git -C /code/acme-app status` | `git status` |
   | `git -c user.name=acme commit -m x` | `git commit` |
   | `gh -R acme/app pr list` | `gh pr` |
   | `kubectl -n acme-prod get pods` | `kubectl get` |
   | `uv run pytest -q` | `uv run pytest` |
   | `uv run --with acme-pkg pytest` | `uv run pytest` |
   | `uv run acme_job.py` | `uv run a script` |
   | `uv run python -m pytest` | `uv run python -m pytest` |
   | `uv run \` + newline + `pytest` | `uv run pytest` |
   | `uv run -m pytest` | `uv run a script` |
   | `uv run` | `uv run` |
   | `python -m acme.job` | `python -m a script` |
   | `python -u -m pytest` | `python -m pytest` |
   | `npx vitest run` | `npx a script` (vitest isn't listed) |
   | `npx @acme/deploy` | `npx a script` |
   | `npm run acme-build` | `npm run` |
   | `./acme-prod-migrate.sh` | `a script` |
   | `"/Clients/Acme Corp/run"` | `a script` |
   | `TOKEN="a b" curl x` | `curl` |
   | `cd /code && FOO=1 make build` | `make` |
   | `cd /code; ls` | `ls` |
   | `(cd acme && git log)` | `git log` |
   | `for f in acme/*; do grep x $f; done` | `grep` |
   | `time python acme.py` | `python` |
   | `env sudo docker compose up` | `docker compose` |
   | `sudo -u acme git status` | `git status` |
   | `timeout 60 pytest -q` | `pytest` |
   | `nice -n 10 make` | `make` |
   | `cat secrets.txt \| grep key` | `cat` |
   | `cat <<'EOF' > acme.txt` + two more lines | `cat` |
   | `# build acme` + newline + `pytest -q` | `pytest` |
   | `echo "unclosed` | `echo` |
   | `export ACME=1` | `a command` |
   | empty | `a command` |

   For personal: the first line in full; a first blank line skipped; a planted `API_KEY=…` masked by `redact`, also when it crosses the 200th character; a 300-character line cut at 200 with "…".
2. **Claude-runs.** A property test over the table's commands joined and cut at random places: every word of `said` for acme is on the ticket's lists, or part of `a script` or `a command`.
3. **Claude-runs.** A transcript fixture: an error result gives `failed: true`, a missing result and a background command no `failed`; `at` is the call's time; a subagent's command is absent; a snapshot taken before the result doesn't change after it; 250 commands keep the newest 200 and `commands_more: 50`; Story's other events, its "Show more" and "All N" are unchanged; no file under `.erudition/` holds a planted command's text.
4. **Claude-runs.** `test_canary_v6.py`: the marker of an owner acme may not see (`TUNDRA-…`: the sweep lets acme's own pass), planted in acme's thread in a command in each position (argument, script name, package after `npx`, file after `uv run`, flag value, quoted path, assignment value, comment line, heredoc body, folder after `git -C`) never appears in any answer to acme.
5. **Claude-runs.** Page check: no toggle without commands; toggle → command lines interleaved in time order and a run of reads split around a command; with more than 30 events, the same events with the toggle open and closed, and no command older than the oldest one shown until "Show more"; "failed" in `--text-muted`; "N earlier commands" at the end; the toggle survives a reload of the tab; axe passes.
6. **Claude-runs.** The rule over the running account's own transcripts, counts only: at least 95% named, and no word outside the lists.

## Done when

Checks 1 to 6 pass, 1 and 5 shown failing first.
