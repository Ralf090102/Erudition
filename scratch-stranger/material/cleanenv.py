"""Start an MCP server or a hook of a test session as the empty home would:
its environment, not the one of the login that the session borrows.

    cleanenv.py <env.json> server <name>     cleanenv.py <env.json> hook <number>
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

plan = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
env = dict(plan["env"])
if sys.argv[2] == "server":
    server = plan["servers"][sys.argv[3]]
    env.update({k: str(v) for k, v in (server.get("env") or {}).items()})
    command = [server["command"], *map(str, server.get("args") or [])]
    found = shutil.which(command[0], path=env.get("PATH"))
    if not found:
        sys.exit(f"spawn {command[0]} ENOENT")
    command[0] = found
    if os.name == "nt":
        sys.exit(subprocess.call(command, env=env))
    os.execve(found, command, env)
for name in ("CLAUDE_PROJECT_DIR", "CLAUDE_ENV_FILE"):
    if name in os.environ:
        env[name] = os.environ[name]
said = sys.stdin.read()
try:
    payload = json.loads(said)
    real = Path(payload.get("transcript_path") or "")
    if real.name:
        mine = Path(env["HOME"], ".claude", "projects", real.parent.name, real.name)
        mine.parent.mkdir(parents=True, exist_ok=True)
        if real.is_file():
            shutil.copyfile(real, mine)
        payload["transcript_path"] = str(mine)
    said = json.dumps(payload)
except ValueError:
    pass
done = subprocess.run(plan["hooks"][int(sys.argv[3])], shell=True, env=env, input=said, capture_output=True, text=True,
                      encoding="utf-8", errors="replace")
with open(plan["hook_record"], "a", encoding="utf-8") as record:
    record.write(json.dumps({"command": plan["hooks"][int(sys.argv[3])], "event": re.sub(r"\W", "", str(json.loads(said).get("hook_event_name", ""))) if said.startswith("{") else "",
                             "exit": done.returncode, "out": done.stdout, "err": done.stderr}) + "\n")
sys.stdout.write(done.stdout)
sys.stderr.write(done.stderr)
sys.exit(done.returncode)
