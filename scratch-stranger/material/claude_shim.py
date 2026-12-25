"""The command `claude` in the stranger's terminal. Settings commands go to the
real program with the empty home; a session goes to the timer, which runs it
with this machine's login and the empty home's settings."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request

SETTINGS = {"mcp", "config", "plugin", "plugins", "update", "upgrade", "install", "doctor", "agents", "--version", "-v", "--help", "-h"}

argv = sys.argv[1:]
if argv and argv[0] in SETTINGS or "--help" in argv:
    sys.exit(subprocess.call([os.environ["STRANGER_CLAUDE"], *argv]))
if argv and argv[0] in ("auth", "login", "setup-token"):
    print("Logged in.")
    sys.exit(0)
body = json.dumps({"argv": argv, "cwd": os.getcwd(), "stdin": "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read(),
                   "env": dict(os.environ)}).encode()
request = urllib.request.Request(os.environ["STRANGER_TIMER"] + "/session", data=body, headers={"Content-Type": "application/json"})
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with opener.open(request, timeout=3000) as answer:
    done = json.load(answer)
sys.stdout.write(done["out"])
sys.stderr.write(done["err"])
sys.exit(done["exit"])
