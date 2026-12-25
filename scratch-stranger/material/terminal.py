"""Runs the stranger's commands on the Mac, all in the one sandbox it was
started in, so that they can end each other and no process of the machine."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys

for line in sys.stdin:
    asked = json.loads(line)
    with open(asked["out"], "wb") as out:
        process = subprocess.Popen(asked["argv"], stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=asked["env"],
                                   cwd=asked["cwd"], start_new_session=True)
    print(json.dumps({"pid": process.pid}), flush=True)
    try:
        code = process.wait(timeout=asked["limit"])
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        code = None
    print(json.dumps({"code": code}), flush=True)
