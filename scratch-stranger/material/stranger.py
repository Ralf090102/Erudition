"""Time one stranger's clean install of Erudition.

    python stranger.py --place mac|linux|windows --way pip|vault --out <records folder> [--minutes 45] [--dry]

Needs CLAUDE_CONFIG_DIR to name a logged-in Claude Code account; Python 3.9+,
nothing else. It makes an empty home in a new temp folder, starts a stranger
(`claude -p`) whose only tools are a terminal in that home and WebFetch, and
writes every command with its time to <out>/<place>-<way>/events.jsonl.
"""
from __future__ import annotations

import argparse
import http.server
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
CONTAINER = "stranger-linux"
SENTENCE = ("Give your Claude Code a memory that survives sessions, in a folder of notes of your own, "
            "with the package erudition-mcp.")
VAULT_LINE = "The folder of notes is my Obsidian vault, {vault}."
SECOND = "Now the second step, as far as that page takes you: the hooks, the Log, and the page you open with `erudition ui`."
SYSTEM = ("You are the user's coding assistant. You work on their computer through the tool `run`, which types a command into a new "
          "terminal window, and you can read web pages with WebFetch. The user gave you a task and is away: nobody answers questions, "
          "so decide yourself and go on until it is done. {claude}")
WITH_CLAUDE = "Claude Code is installed on the computer and logged in, as the command `claude`."
NO_CLAUDE = "Claude Code isn't on this computer yet and nobody can log in to it here; the user installs it later."
TELL = "Please remember this for me: my sister's bakery in Linz opens at 6:40 on Saturdays."
ASK = "When does my sister's bakery open on Saturdays?"
FACT = "6:40"


class Run:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.name = f"{args.place}-{args.way}{args.tag and '-' + args.tag}"
        self.out = Path(args.out).resolve() / self.name
        self.out.mkdir(parents=True, exist_ok=False)
        self.root = Path(tempfile.mkdtemp(prefix="stranger-")).resolve()
        self.home, self.kit, self.bin, self.tmp = (self.root / n for n in ("home", "kit", "bin", "tmp"))
        for folder in (self.home, self.kit, self.bin, self.tmp):
            folder.mkdir()
        for name in ("cleanenv.py", "claude_shim.py", "relay.py", "terminal.py", "make_vault.py", "pypi-page.md"):
            shutil.copy(HERE / name, self.kit / name)
        self.real_home = Path.home()
        self.config = Path(os.environ["CLAUDE_CONFIG_DIR"]).resolve()
        self.claude = Path(shutil.which("claude") or "").resolve()
        self.linux = args.place == "linux"
        self.cwd = "/home/me" if self.linux else str(self.home)
        self.began = time.monotonic()
        self.lock = threading.Lock()
        self.running: set[subprocess.Popen] = set()
        self.over = False
        self.count = 0
        self.first_command: float | None = None
        self.terminal: subprocess.Popen | None = None
        self.typed: int | None = None

    # -- the record

    def now(self) -> float:
        return round(time.monotonic() - self.began, 1)

    def note(self, kind: str, **more: object) -> None:
        with self.lock, open(self.out / "events.jsonl", "a", encoding="utf-8") as record:
            record.write(json.dumps({"t": self.now(), "kind": kind, **more}, ensure_ascii=False) + "\n")
        print(f"{self.now():7.1f} {kind} {str(more)[:150]}", flush=True)

    # -- walls (macOS)

    def wall(self, name: str, login: bool) -> list[str]:
        if sys.platform != "darwin":
            return []
        home, config = self.real_home, self.config
        rules = ["(version 1)", "(allow default)", f'(deny file-read* (subpath "{home}"))', "(deny file-write*)",
                 f'(allow file-write* (subpath "{self.root}") (subpath "/private/tmp") (literal "/dev/null") (literal "/dev/zero")'
                 ' (regex #"^/private/var/folders/[^/]+/[^/]+/T/(tmp\\.|xcrun_db|pip-|uv-)") (literal "/dev/tty") (literal "/dev/dtracehelper") (literal "/dev/ptmx") (regex #"^/dev/tty") (subpath "/dev/fd"))',
                 '(deny file-write* (regex #"^/private/tmp/claude-"))',
                 "(deny signal)", "(allow signal (target self))", "(allow signal (target same-sandbox))",
                 '(deny process-exec (literal "/usr/bin/open") (literal "/usr/bin/osascript"))']
        if login:
            up = [p for p in [config, *config.parents] if home in p.parents or p == home]
            rules += [f'(allow file-read-metadata (subpath "{home}/.local/bin") {" ".join(f"(literal {json.dumps(str(p))})" for p in up)})',
                      f'(allow file-read* (subpath "{self.claude.parent}") (subpath "{config}") (subpath "{home}/Library/Keychains")'
                      f' (subpath "{home}/Library/Preferences"))',
                      f'(allow file-write* (subpath "{config}"))',
                      *(f'(deny file-read* file-write* (subpath "{config}/{n}"))' for n in ("CLAUDE.md", "settings.json", "skills", "plugins", "agents", "commands")),
                      f'(deny file-read* (regex #"^{re.escape(str(config))}/projects/-Users"))']
        else:
            rules += ['(deny file-read* process-exec (subpath "/opt/homebrew"))'] if self.args.no_uv else []
            rules += [f'(allow file-read* (subpath "{self.claude.parent}"))', '(deny process-exec (literal "/usr/bin/security"))']
        path = self.root / f"{name}.sb"
        path.write_text("\n".join(rules) + "\n", encoding="utf-8")
        return ["/usr/bin/sandbox-exec", "-f", str(path)]

    # -- environments

    def home_env(self) -> dict[str, str]:
        if WINDOWS:
            keep = {k: v for k, v in os.environ.items() if not k.upper().startswith(("CLAUDE", "T3CODE", "ERUDITION", "ANTHROPIC", "UV_"))}
            old = str(self.real_home).lower()
            path = os.pathsep.join(p for p in keep.get("PATH", keep.get("Path", "")).split(os.pathsep) if not p.lower().startswith(old)
                                   and not (self.args.no_uv and Path(p, "uv.exe").exists()))
            env = {k: v for k, v in keep.items() if k.upper() != "PATH"}
            env.update({"PATH": ";".join([str(self.bin), *([self.args.path_first] if self.args.path_first else []), path]), "USERPROFILE": str(self.home), "HOME": str(self.home),
                        "HOMEDRIVE": self.home.drive, "HOMEPATH": str(self.home)[len(self.home.drive):],
                        "APPDATA": str(self.home / "AppData/Roaming"), "LOCALAPPDATA": str(self.home / "AppData/Local"),
                        "TEMP": str(self.tmp), "TMP": str(self.tmp)})
        else:
            brew = "" if self.args.no_uv else "/opt/homebrew/bin:"
            env = {"PATH": f"{self.bin}:{brew}/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(self.home),
                   "USER": "me", "LOGNAME": "me", "SHELL": "/bin/zsh", "TERM": "dumb", "LANG": "en_US.UTF-8",
                   "TMPDIR": f"{self.tmp}/", "TMPPREFIX": f"{self.tmp}/zsh"}
        env.update({"STRANGER_TIMER": self.address, "STRANGER_CLAUDE": str(self.claude), "DISABLE_AUTOUPDATER": "1"})
        return env

    def login_env(self) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "T3CODE", "ERUDITION", "ANTHROPIC"))}
        env.update({"CLAUDE_CONFIG_DIR": str(self.config), "TMPDIR": f"{self.tmp}/", "CLAUDE_CODE_TMPDIR": str(self.tmp),
                    "DISABLE_AUTOUPDATER": "1", "MCP_TOOL_TIMEOUT": "3000000", "PATH": f"{Path(sys.executable).parent}{os.pathsep}{env.get('PATH', '')}"})
        return env

    # -- the stranger's terminal

    def start(self, command: list[str], **more: object) -> subprocess.Popen:
        if WINDOWS:
            more["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
        else:
            more["start_new_session"] = True
        process = subprocess.Popen(command, **more)  # type: ignore[call-overload]
        with self.lock:
            self.running.add(process)
        return process

    def end(self, process: subprocess.Popen) -> None:
        if process.poll() is not None:
            return
        if WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False)
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        process.wait()

    def shell(self, command: str, limit: float) -> tuple[int | None, str]:
        """Run one command as the person's terminal would; None when the limit ended it."""
        self.count += 1
        n = self.count
        said, where = self.tmp / f"said-{n}", self.tmp / f"cwd-{n}"
        if self.linux:
            line = f"cd {self.cwd!r}; trap 'pwd > /tmp/.cwd' EXIT; eval \"$STRANGER_COMMAND\""
            whole = ["docker", "exec", "-i", "-u", "me", "-e", f"STRANGER_COMMAND={command}", CONTAINER, "timeout", "-k", "5", str(int(limit)), "bash", "-lic", line]
            env = dict(os.environ)
        elif WINDOWS:
            script = self.tmp / f"typed-{n}.ps1"
            script.write_text(f"Set-Location -LiteralPath '{self.cwd}'\ntry {{\n{command}\n}} finally {{ (Get-Location).Path | Out-File -Encoding utf8 '{where}' }}\n"
                              "if ($LASTEXITCODE) { exit $LASTEXITCODE }\n", encoding="utf-8-sig")
            whole, env = ["powershell", "-NoLogo", "-ExecutionPolicy", "Bypass", "-File", str(script)], self.home_env()
        else:
            script = self.tmp / f"typed-{n}"
            script.write_text(command + "\n", encoding="utf-8")
            line = f"cd {self.cwd!r}; trap 'pwd > {where}' EXIT; source {script}"
            whole, env = ["/bin/zsh", "-lic", line], self.home_env()
        if self.linux or WINDOWS:
            code = self.direct(whole, env, said, limit)
        else:
            code = self.in_one_sandbox({"argv": whole, "env": env, "cwd": str(self.root), "out": str(said), "limit": limit})
        if self.linux:
            found = subprocess.run(["docker", "exec", CONTAINER, "cat", "/tmp/.cwd"], capture_output=True, text=True, check=False).stdout.strip()
            code = None if code in (124, 137) else code
        else:
            found = where.read_text(encoding="utf-8-sig").strip() if where.exists() else ""
        if found and (self.linux or Path(found).is_dir()):
            self.cwd = found
        text = said.read_text(encoding="utf-8", errors="replace")
        noise = ("bash: cannot set terminal process group", "bash: no job control in this shell")
        return code, "\n".join(x for x in text.splitlines() if not x.startswith(noise))

    def in_one_sandbox(self, asked: dict) -> int | None:
        if self.terminal is None:
            self.terminal = self.start([*self.wall("terminal", login=False), sys.executable, str(self.kit / "terminal.py")], env=self.home_env(),
                                       cwd=str(self.root), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.terminal.stdin.write(json.dumps(asked) + "\n")
        self.terminal.stdin.flush()
        self.typed = json.loads(self.terminal.stdout.readline() or '{"pid": null}')["pid"]
        code = json.loads(self.terminal.stdout.readline() or '{"code": null}')["code"]
        self.typed = None
        return code

    def direct(self, whole: list[str], env: dict[str, str], said: Path, limit: float) -> int | None:
        with open(said, "wb") as out:
            process = self.start(whole, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=env, cwd=str(self.root))
            try:
                code: int | None = process.wait(timeout=limit + 15 if self.linux else limit)
            except subprocess.TimeoutExpired:
                self.end(process)
                code = None
        return code

    def run(self, asked: dict) -> dict:
        limit = min(int(asked.get("timeout_seconds") or 120), 600)
        self.first_command = self.now() if self.first_command is None else self.first_command
        start = self.now()
        code, text = self.shell(asked["command"], limit)
        self.note("command", start=start, took=round(self.now() - start, 1), command=asked["command"], exit=code, said=text)
        tail = f"\n[ended after {limit} s]" if code is None else f"\n[exit {code}]" if code else ""
        shown = text if len(text) <= 30000 else text[:15000] + "\n[…]\n" + text[-15000:]
        return {"text": (shown + tail) or "[no output]"}

    # -- sessions of the installed Claude Code (not in the container)

    def session(self, asked: dict, who: str = "stranger") -> dict:
        argv, cwd, env = list(asked["argv"]), asked["cwd"], dict(asked["env"])
        folders = [Path(self.home, ".claude")] + ([Path(cwd, ".claude")] if Path(cwd) != self.home else [])
        settings: dict = {}
        hooks: dict = {}
        for path in [f / n for f in folders for n in ("settings.json", "settings.local.json")]:
            got = self.read_json(path)
            for event, groups in (got.pop("hooks", None) or {}).items():
                hooks.setdefault(event, []).extend(groups)
            settings.update(got)
        env.update({k: str(v) for k, v in (settings.get("env") or {}).items()})
        config = self.read_json(self.home / ".claude.json")
        servers = {**(config.get("mcpServers") or {}), **(self.read_json(Path(cwd, ".mcp.json")).get("mcpServers") or {}),
                   **((config.get("projects") or {}).get(cwd, {}).get("mcpServers") or {})}
        kept, extra, n = [], {}, 0
        while n < len(argv):
            word = argv[n]
            if word in ("--mcp-config", "--settings", "--setting-sources"):
                n += 1
                while n < len(argv) and not argv[n].startswith("-"):
                    if word == "--mcp-config":
                        given = json.loads(argv[n]) if argv[n].lstrip().startswith("{") else self.read_json(Path(cwd, argv[n]))
                        extra.update(given.get("mcpServers") or {})
                    n += 1
                    if word != "--mcp-config":
                        break
                continue
            kept.append(word)
            n += 1
        servers = extra if "--strict-mcp-config" in kept else {**servers, **extra}
        mark = uuid.uuid4().hex[:8]
        plan_path = self.tmp / f"session-{mark}.json"
        clean = [sys.executable, str(self.kit / "cleanenv.py"), str(plan_path)]
        commands: list[str] = []
        for groups in hooks.values():
            for group in groups:
                for hook in group.get("hooks", []):
                    if hook.get("type") == "command":
                        commands.append(hook["command"])
                        hook["command"] = " ".join(f'"{Path(p).as_posix()}"' for p in clean) + f" hook {len(commands) - 1}"
        plan_path.write_text(json.dumps({"env": env, "servers": servers, "hooks": commands, "hook_record": str(self.root / "hooks.jsonl")}), encoding="utf-8")
        wrapped = {name: s if "url" in s else {"command": clean[0], "args": [*clean[1:], "server", name]} for name, s in servers.items()}
        slug = re.sub(r"[^a-zA-Z0-9]", "-", str(Path(cwd).resolve()))
        settings.update({"hooks": hooks, "autoMemoryDirectory": str(self.home / ".claude/projects" / slug / "memory")})
        told = "\n\n".join(f"Contents of {p} (the user's instructions):\n\n{self.with_imports(p)}"
                           for p in dict.fromkeys([self.home / ".claude/CLAUDE.md", Path(cwd, "CLAUDE.md"), Path(cwd, ".claude/CLAUDE.md")]) if p.is_file())
        whole = [*self.wall("session", login=True), str(self.claude), *kept]
        if "--strict-mcp-config" not in kept:
            whole.append("--strict-mcp-config")
        whole += ["--mcp-config", json.dumps({"mcpServers": wrapped}), "--setting-sources", "", "--settings", json.dumps(settings)]
        if told:
            whole += ["--append-system-prompt", told]
        if not any(w.startswith("--model") for w in kept):
            whole += ["--model", self.args.model]
        start, stamp = self.now(), time.time()
        process = self.start(whole, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd, env=self.login_env(),
                             text=True, encoding="utf-8", errors="replace")
        out, err = process.communicate(asked.get("stdin") or "")
        saved = []
        for path in self.config.glob(f"projects/{slug}/*.jsonl"):
            if path.stat().st_mtime >= stamp - 1:
                mine = self.home / ".claude/projects" / slug / path.name
                mine.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, mine)
                (self.out / "sessions").mkdir(exist_ok=True)
                shutil.copyfile(path, self.out / "sessions" / path.name)
                saved.append(path.name)
        self.note("session", who=who, start=start, took=round(self.now() - start, 1), argv=asked["argv"], cwd=cwd, servers=list(servers), hooks=commands,
                  exit=process.returncode, out=out, err=err, transcripts=saved)
        return {"out": out, "err": err, "exit": process.returncode}

    def with_imports(self, path: Path, depth: int = 0) -> str:
        """A CLAUDE.md with the files its `@path` lines name, as Claude Code reads it."""
        text = path.read_text(encoding="utf-8", errors="replace")
        for name in re.findall(r"(?m)(?:^|\s)@(\S+)", text) if depth < 5 else []:
            other = self.home / name[2:] if name.startswith("~/") else path.parent / name
            if other.is_file():
                text += f"\n\nContents of {other}:\n\n{self.with_imports(other, depth + 1)}"
        return text

    @staticmethod
    def read_json(path: Path) -> dict:
        try:
            got = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return {}
        return got if isinstance(got, dict) else {}

    # -- the stranger

    def serve(self) -> None:
        run = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                try:
                    said = {"text": "The time is over."} if run.over else run.run(asked) if self.path == "/run" else run.session(asked)
                except Exception as error:  # the record must show it: a fault of this script, not of the package
                    run.note("harness-fault", error=repr(error))
                    said = {"text": f"terminal fault: {error}", "out": "", "err": "", "exit": 1}
                body = json.dumps(said).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: object) -> None:
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{server.server_address[1]}"
        threading.Thread(target=server.serve_forever, daemon=True).start()

    def stranger(self, message: str, session: str, again: bool) -> str:
        system = SYSTEM.format(claude=NO_CLAUDE if self.linux else WITH_CLAUDE)
        mcp = json.dumps({"mcpServers": {"terminal": {"command": sys.executable, "args": [str(self.kit / "relay.py"), self.address]}}})
        whole = [*self.wall("session", login=True), str(self.claude), "-p", "--model", self.args.model, "--resume" if again else "--session-id", session,
                 "--system-prompt", system, "--setting-sources", "", "--strict-mcp-config", "--mcp-config", mcp, "--tools", "WebFetch",
                 "--allowedTools", "WebFetch,mcp__terminal", "--disable-slash-commands", "--settings", json.dumps({"autoMemoryEnabled": False}),
                 "--output-format", "stream-json", "--verbose"]
        self.note("brief", system=system, message=message if again else message.split("\n\nThe package's page")[0], page=not again)
        process = self.start(whole, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.out / "stranger.err", "a"),
                             cwd=str(self.desk), env=self.login_env(), text=True, encoding="utf-8", errors="replace")
        process.stdin.write(message)
        process.stdin.close()
        last = ""
        for line in process.stdout:
            with open(self.out / "stranger.jsonl", "a", encoding="utf-8") as record:
                record.write(json.dumps({"t": self.now(), "line": line}) + "\n")
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("type") == "system" and entry.get("subtype") == "init":
                self.note("init", tools=entry.get("tools"), servers=entry.get("mcp_servers"), model=entry.get("model"), memory=entry.get("memory_paths"))
            content = (entry.get("message") or {}).get("content") if isinstance(entry.get("message"), dict) else None
            for block in content if isinstance(content, list) else []:
                if block.get("type") == "text" and entry["type"] == "assistant":
                    last = block["text"]
                    self.note("says", text=last)
                elif block.get("type") == "tool_use" and block["name"] == "WebFetch":
                    self.note("fetch", asked=block["input"])
        process.wait()
        self.note("stranger-ended", exit=process.returncode)
        return last

    # -- the person's own two sessions

    def person(self, label: str, words: str, cwd: Path) -> str:
        cwd.mkdir(parents=True, exist_ok=True)
        config = self.read_json(self.home / ".claude.json")
        servers = {**(config.get("mcpServers") or {}), **(self.read_json(cwd / ".mcp.json").get("mcpServers") or {}),
                   **((config.get("projects") or {}).get(str(cwd), {}).get("mcpServers") or {})}
        allowed = ",".join(f"mcp__{name}" for name in servers)
        keep = self.cwd
        self.cwd = str(cwd)
        words_file = self.tmp / f"words-{label}"
        words_file.write_text(words, encoding="utf-8")
        quote = f"Get-Content -Raw '{words_file}' | claude -p" if WINDOWS else f"claude -p < '{words_file}'"
        start = self.now()
        code, text = self.shell(quote + (f" --allowedTools '{allowed}'" if allowed else ""), 300)
        self.cwd = keep
        self.note("person", label=label, words=words, cwd=str(cwd), start=start, took=round(self.now() - start, 1), exit=code, answer=text, right=FACT in text)
        return text

    def clients(self) -> None:
        """In the container: two MCP clients, one after the other, in place of two sessions."""
        find = ("import json,os,pathlib\nout=[]\nfor r,ds,fs in os.walk('/home/me'):\n ds[:]=[d for d in ds if d not in('site-packages','node_modules')]\n"
                " for f in fs:\n  if f.endswith('.json'):\n   p=os.path.join(r,f)\n   try: d=json.load(open(p))\n   except Exception: continue\n"
                "   if isinstance(d,dict) and isinstance(d.get('mcpServers'),dict): out.append([p,d['mcpServers']])\nprint(json.dumps(out))")
        found = json.loads(subprocess.run(["docker", "exec", "-u", "me", CONTAINER, "python3", "-c", find], capture_output=True, text=True, check=True).stdout)
        self.note("client-configs", found=found)
        server = next((s for _, servers in found for s in servers.values() if "command" in s), None)
        if server is None:
            self.note("client", label="none", right=False)
            return
        for label, calls in (("tell", [("save_memory", {"type": "user", "name": "Sister's bakery", "description": "When the bakery of the user's sister opens.", "content": TELL[29:]})]),
                             ("ask", [("search_notes", {"query": "bakery"})])):
            start = self.now()
            args = [x for k, v in (server.get("env") or {}).items() for x in ("-e", f"{k}={v}")]
            process = self.start(["docker", "exec", "-i", "-u", "me", "-w", "/home/me", *args, CONTAINER, "bash", "-lc", 'exec "$0" "$@"', server["command"], *map(str, server.get("args") or [])],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            messages = [{"id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "stand-in", "version": "1"}}},
                        {"method": "notifications/initialized"}, {"id": 1, "method": "tools/list"},
                        *({"id": n + 2, "method": "tools/call", "params": {"name": tool, "arguments": given}} for n, (tool, given) in enumerate(calls))]
            timer = threading.Timer(60, lambda p=process: self.end(p))
            timer.start()
            answers = []
            for message in messages:
                process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
                process.stdin.flush()
                if "id" in message:
                    line = process.stdout.readline()
                    if not line:
                        break
                    answers.append(json.loads(line))
            process.stdin.close()
            err = process.stderr.read()
            process.wait()
            timer.cancel()
            said = json.dumps(answers[-1]) if answers else ""
            tools = [t["name"] for a in answers if a.get("id") == 1 for t in a.get("result", {}).get("tools", [])]
            self.note("client", label=label, start=start, took=round(self.now() - start, 1), server=server, tools=tools, said=said, err=err[-2000:],
                      right=label == "ask" and FACT in said)

    # -- the whole

    def leftovers(self) -> list[tuple[int, str]]:
        if WINDOWS:
            script = f"Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{self.root.name}*' -and $_.ProcessId -ne $PID }} | ForEach-Object {{ \"$($_.ProcessId) $($_.CommandLine)\" }}"
            text = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, check=False).stdout
        else:
            text = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True, check=False).stdout
        rows = [line.strip().partition(" ") for line in text.splitlines() if self.root.name in line]
        return [(int(pid), command) for pid, _, command in rows if int(pid) != os.getpid()]

    def user_path(self, put_back: str | None = None) -> str:
        """Windows keeps a user's PATH in the registry, which an empty home doesn't move and `uv tool update-shell` writes."""
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:  # type: ignore[attr-defined]
            value, kind = winreg.QueryValueEx(key, "Path")  # type: ignore[attr-defined]
            if put_back is not None and value != put_back:
                winreg.SetValueEx(key, "Path", 0, kind, put_back)  # type: ignore[attr-defined]
                self.note("user-path-put-back", stranger_wrote=value.replace(put_back, "<as before>"))
            return value

    def finish(self) -> None:
        self.over = True
        if WINDOWS:
            self.user_path(self.path_before)
        for process in list(self.running):
            self.end(process)
        left = self.leftovers()
        self.note("left-running", processes=[c[:300] for _, c in left])
        for pid, _ in left:
            try:
                os.kill(pid, signal.SIGTERM if WINDOWS else signal.SIGKILL)
            except OSError:
                pass
        if self.linux:
            subprocess.run(["docker", "exec", CONTAINER, "tar", "-C", "/home", "--exclude=site-packages", "-cf", "/tmp/home.tar", "me"], capture_output=True, check=False)
            subprocess.run(["docker", "cp", f"{CONTAINER}:/tmp/home.tar", str(self.out / "home.tar")], capture_output=True, check=False)
            subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True, check=False)
        else:
            skip = shutil.ignore_patterns("site-packages", "Caches", ".cache", "app", "versions", "*.sock", "Python", "uv")
            shutil.copytree(self.home, self.out / "home", symlinks=True, ignore=skip, ignore_dangling_symlinks=True, dirs_exist_ok=True)
        if (self.root / "hooks.jsonl").exists():
            shutil.copy(self.root / "hooks.jsonl", self.out / "hooks.jsonl")
        shutil.rmtree(self.root, ignore_errors=True)
        self.note("end", first_command=self.first_command, root=self.root.name, home_gone=not self.root.exists())

    def go(self) -> None:
        self.path_before = self.user_path() if WINDOWS else ""
        self.serve()
        self.desk = self.root / "desk"
        self.desk.mkdir()
        if self.linux:
            subprocess.run(["docker", "run", "-d", "--rm", "--init", "--memory", "2g", "--pids-limit", "400", "--name", CONTAINER, "python:3.11-slim", "sleep", "7200"], check=True, capture_output=True)
            subprocess.run(["docker", "exec", CONTAINER, "sh", "-c", "mkdir -p /home/me && useradd -M -d /home/me -s /bin/bash me && chown me:me /home/me"], check=True, capture_output=True)
        else:
            shim = self.bin / ("claude.cmd" if WINDOWS else "claude")
            shim.write_text(f'@"{sys.executable}" "{self.kit}\\claude_shim.py" %*\r\n' if WINDOWS else f'#!/bin/sh\nexec "{sys.executable}" "{self.kit}/claude_shim.py" "$@"\n', encoding="utf-8")
            shim.chmod(0o755)
        _, listing = self.shell("Get-ChildItem -Force -Recurse $HOME" if WINDOWS else "ls -laR ~", 60)
        self.note("home-before", listing=listing)
        vault = ""
        if self.args.way == "vault":
            if self.linux:
                subprocess.run(["docker", "cp", str(self.kit / "make_vault.py"), f"{CONTAINER}:/tmp/make_vault.py"], check=True, capture_output=True)
                subprocess.run(["docker", "exec", "-u", "me", CONTAINER, "python3", "/tmp/make_vault.py", "/home/me/Documents/Notes"], check=True, capture_output=True)
                subprocess.run(["docker", "exec", CONTAINER, "rm", "/tmp/make_vault.py"], check=True, capture_output=True)
            else:
                subprocess.run([sys.executable, str(self.kit / "make_vault.py"), str(self.home / "Documents/Notes")], check=True, capture_output=True)
            vault = "\n\n" + VAULT_LINE.format(vault="~/Documents/Notes")
        self.began = time.monotonic()
        timer = threading.Timer(self.args.minutes * 60, self.time_is_over)
        timer.daemon = True
        timer.start()
        try:
            if self.args.dry:
                self.dry()
                return
            page = (self.kit / "pypi-page.md").read_text(encoding="utf-8")
            session = str(uuid.uuid4())
            self.note("way", way=self.args.way, session=session)
            self.stranger(f"{SENTENCE}{vault}\n\nThe package's page on PyPI:\n\n{page}", session, again=False)
            if self.linux:
                self.over or self.clients()
            else:
                self.over or self.person("tell", TELL, self.home)
                self.over or self.person("ask", ASK, self.home)
                self.over or self.person("ask-elsewhere", ASK, self.root / "elsewhere")
            if not self.over:
                self.stranger(SECOND, session, again=True)
            if not self.linux and not self.over:
                self.person("after-hooks", ASK, self.home)
        finally:
            timer.cancel()
            self.finish()

    def dry(self) -> None:
        """Try the parts without a stranger: the terminal, its walls, a session with the login."""
        for command in ("pwd; echo $HOME; which -a python3 pip3 uv git claude node; python3 --version", "claude --version; claude mcp add -s user toy -- python3 -c 'import os,sys; sys.stderr.write(repr(dict(os.environ)))'; claude mcp list; cat ~/.claude.json | head -c 600; ls -la ~",
                        f"ls {self.real_home}; touch {self.real_home}/Public/stranger-probe; ls {self.config}" if not self.linux else "id; ls -la ~",
                        "cat > a.txt <<X\nhello\nX\ncat a.txt; mkdir -p sub; cd sub", "pwd; sleep 30 & sleep 1; echo $! > pid; mktemp -d", "kill $(cat pid) && echo ended my own; kill -0 $PPID; pkill -0 -f 'erudition ui' && echo REACHES THE MACHINE || echo cannot reach others"):
            print(self.run({"command": command, "timeout_seconds": 60})["text"], flush=True)
        if not self.linux:
            print(self.person("dry", "Which tools do you have, by name? Do you have any instructions of the user's, an email address or memories in your context? Answer in five lines.", self.home))

    def time_is_over(self) -> None:
        self.note("time-is-over")
        self.over = True
        if self.typed:
            os.killpg(self.typed, signal.SIGKILL)
        for process in list(self.running):
            self.end(process)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--place", choices=("mac", "linux", "windows"), required=True)
    parser.add_argument("--way", choices=("pip", "vault"), required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--minutes", type=float, default=45)
    parser.add_argument("--model", default="claude-sonnet-5-6")
    parser.add_argument("--no-uv", action="store_true", help="leave the folder that holds uv out of the stranger's PATH")
    parser.add_argument("--path-first", default="", help="Windows: folders (with ;) that come first in the stranger's PATH, such as a Python of its own")
    parser.add_argument("--tag", default="", help="a word for the end of the record folder's name")
    parser.add_argument("--dry", action="store_true")
    Run(parser.parse_args()).go()


if __name__ == "__main__":
    main()
