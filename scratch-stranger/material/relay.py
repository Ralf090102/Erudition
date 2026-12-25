"""The stranger's tool `run`: an MCP server on stdio that hands each command to the timer."""
from __future__ import annotations

import json
import sys
import urllib.request

TOOL = {"name": "run", "description": "Type a command into a new terminal window on the user's computer and get what it prints. "
        "The window opens in the folder where the last command ended. A program that keeps running goes in the background (&) with its output in a file.",
        "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}, "timeout_seconds": {"type": "integer", "description": "Default 120, at most 600"}},
                        "required": ["command"]}}


def answer(message: dict) -> dict | None:
    method = message.get("method")
    if method == "initialize":
        return {"protocolVersion": message["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "terminal", "version": "1"}}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method == "tools/call":
        request = urllib.request.Request(sys.argv[1] + "/run", data=json.dumps(message["params"]["arguments"]).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=3000) as said:
            return {"content": [{"type": "text", "text": json.load(said)["text"]}]}
    return {}


for line in sys.stdin:
    got = json.loads(line)
    if "id" in got:
        print(json.dumps({"jsonrpc": "2.0", "id": got["id"], "result": answer(got)}), flush=True)
