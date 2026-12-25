"""Try obstacles again by hand: python hand.py <out> <commands file>, in an empty home behind the same walls, no stranger."""
import argparse, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
sys.dont_write_bytecode = True
import stranger
run = stranger.Run(argparse.Namespace(place=sys.argv[3], way="pip", tag="", no_uv=True, model="claude-sonnet-5-6", out=sys.argv[1]))
run.serve()
import subprocess
if run.linux:
    subprocess.run(["docker", "run", "-d", "--rm", "--init", "--memory", "2g", "--name", stranger.CONTAINER, "python:3.11-slim", "sleep", "900"], check=True, capture_output=True)
    subprocess.run(["docker", "exec", stranger.CONTAINER, "sh", "-c", "mkdir -p /home/me && useradd -M -d /home/me -s /bin/bash me && chown me:me /home/me"], check=True)
shim = run.bin / "claude"
shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{run.kit}/claude_shim.py" "$@"\n'); shim.chmod(0o755)
try:
    for block in Path(sys.argv[2]).read_text().split("\n####\n"):
        print("$ " + block.strip().replace("\n", "\n  "))
        code, text = run.shell(block, 100)
        print(text.replace(str(run.home), "~")[:2500], f"\n[exit {code}]\n", flush=True)
finally:
    run.finish()
