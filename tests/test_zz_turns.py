"""The guard and the prompt of 0.25.0 and of this branch in turns, beside a bare start (v23/11, checks 6 and 7). Never merged."""

import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_hook_loads import package, world  # noqa: F401

TIMES = 31


@pytest.mark.parametrize("compiled", [True, False])
def test_in_turns(package, world, compiled, tmp_path):  # noqa: F811
    codes = {"old": Path(os.environ["OLD"]), "new": package / "own"}
    if not compiled:
        for name, folder in codes.items():
            shutil.copytree(folder / "erudition", tmp_path / name / "erudition", ignore=shutil.ignore_patterns("__pycache__"))
            codes[name] = tmp_path / name
    sent = {"transcript_path": world.work_transcript, "cwd": str(world.code / "Playground"), "session_id": "s"}
    guard = json.dumps({**sent, "tool_name": "Bash", "tool_input": {"command": "git status"}})
    prompt = json.dumps({**sent, "prompt": "what no hint names"})
    them = {"bare": (package / "own", ["-c", ""], "", "")}
    for name, folder in codes.items():
        them[f"guard {name}"] = (folder, ["-m", "erudition", "hook", "git-guard", "--scope", "tundra"], guard, "")
        them[f"prompt {name}"] = (folder, ["-m", "erudition", "hook", "prompt", "--scope", "tundra"], prompt, "{}")
    took = {name: [] for name in them}
    for turn in range(TIMES if compiled else 9):
        for name, (folder, argv, given, answer) in them.items():
            env = {**os.environ, "PYTHONPATH": str(folder), "CLAUDE_CONFIG_DIR": str(world.work_config)}
            if not compiled:
                env["PYTHONDONTWRITEBYTECODE"] = "1"
            began = time.perf_counter()
            done = subprocess.run([sys.executable, "-S", "-P", *argv], input=given, capture_output=True, text=True, encoding="utf-8", env=env, cwd=world.home, timeout=60)
            ms = (time.perf_counter() - began) * 1000
            assert (done.returncode, done.stdout.strip(), done.stderr) == (0, answer, ""), (name, done)
            if turn:
                took[name].append(ms)
    bare = statistics.median(took["bare"])
    print(f"\nTURNS {sys.platform} {sys.version.split()[0]} {'compiled' if compiled else 'nothing compiled'}")
    for name, each in took.items():
        print(f"TURNS {name:<11} median {statistics.median(each):6.1f} ms, least {min(each):6.1f} ms, {statistics.median(each) / bare:.2f} bare starts")
