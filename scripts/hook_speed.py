"""What Erudition's hooks and its page server cost on this machine (v23/08):

    python scripts/hook_speed.py                                   # all three parts
    python scripts/hook_speed.py --real --days 7 --until 2026-12-28
    python scripts/hook_speed.py --run
    python scripts/hook_speed.py --server

It needs only Python and an installed `erudition`, and measures the account that `CLAUDE_CONFIG_DIR` names, else the
one in `~/.claude`.

    --real    how long each of Erudition's hooks took in the last days, as Claude Code wrote it into this account's
              transcripts. It writes no time for a `git-guard` or a `prompt` that said nothing, so those aren't in it
    --run     the installed `git-guard` on a command that does nothing and `prompt` on a message that no hint matches,
              25 times each, in turns with a bare start of the same Python. Quiet hooks write nothing into the vault
    --server  what the page's server that runs now takes of a core, and what it is asked and builds: over 30 seconds,
              and since its start

`--program <path>` measures another `erudition` than the one on PATH.

It prints numbers and no name of a note, a thread, a project, an account or a folder, so its output can be passed on.
What it can't measure it says, and exits with 2; it never fills in a number.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import time
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any, NamedTuple

WINDOWS = sys.platform == "win32"
TIMES, APART = 25, 30.0
HOOK = re.compile(r"""\berudition(?:\.exe)?["']?\s+hook\s+([a-z-]+)(?:\s+--scope\s+([\w.-]+))?""")
IS_SERVER = re.compile(r"""^"?[^"]*python[\w.]*"?\s.*[\\/]erudition(?:\.exe|\.cmd|-script\.py)?"?\s+ui(?:\s+(?:--background|--no-open))*\s*$""", re.IGNORECASE)
COUNTED = {"questions": "questions", "vault walks": "walks through the vault", "documents built": "documents built", "documents sent": "sent"}
PROMPT = "zzqx vvkw"
"""Words that stand in no hint."""


class CantMeasure(Exception):
    """There is no number; the text says why and names nothing."""


def config_folder() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


# --- what Claude Code wrote down --------------------------------------------------------------------------


def _timed(record: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """The hooks that a transcript's record tells the time of, each with the id of what it ran for: Claude Code writes the
    hooks of one Stop down twice, one by one and in a summary."""
    attached, own = record.get("attachment"), record.get("uuid")
    if isinstance(attached, dict) and attached.get("type") == "hook_success":
        return [(str(attached.get("toolUseID") or own), attached)]
    them = record.get("hookInfos") if record.get("subtype") == "stop_hook_summary" else None
    return [(str(record.get("toolUseID") or own), one) for one in them if isinstance(one, dict)] if isinstance(them, list) else []


def _day(record: dict[str, Any]) -> dt.date | None:
    try:
        return dt.datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00")).astimezone().date()
    except (KeyError, AttributeError, ValueError):
        return None


def _records(transcripts: Sequence[Path]) -> Iterator[dict[str, Any]]:
    """Those that may name a hook. The last line of one that is being written can be cut off."""
    for path in transcripts:
        with open(path, encoding="utf-8", errors="replace") as lines:
            for line in lines:
                if "durationMs" in line and "erudition" in line:
                    try:
                        record = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(record, dict):
                        yield record


def _written_since(moment: float) -> list[Path]:
    """The transcripts; one that is deleted meanwhile is none."""
    found = []
    for path in (config_folder() / "projects").rglob("*.jsonl"):
        with contextlib.suppress(FileNotFoundError):
            if path.stat().st_mtime >= moment:
                found.append(path)
    return found


def real(days: int, until: dt.date) -> list[str]:
    since = until - dt.timedelta(days=days - 1)
    took: dict[str, dict[tuple[str, str], float]] = {}
    try:
        transcripts = _written_since(dt.datetime.combine(since, dt.time()).timestamp())
        if not transcripts:
            raise CantMeasure("this account has no transcript of these days.")
        for record in _records(transcripts):
            if (day := _day(record)) is None or not since <= day <= until:
                continue
            for id, one in _timed(record):
                command, ms = str(one.get("command")), one.get("durationMs")
                if (found := HOOK.search(command)) and isinstance(ms, int | float) and not isinstance(ms, bool):
                    took.setdefault(found[1], {})[id, command] = ms
    except OSError as exc:
        raise CantMeasure(f"a transcript can't be read ({type(exc).__name__}).") from None
    if not took:
        raise CantMeasure("none of Erudition's hooks has a time in the transcripts of these days.")
    rows = [f"  {hook:<14} {_told(sorted(them.values()))}" for hook, them in sorted(took.items())]
    return [f"What Claude Code wrote down from {since} to {until}:", *rows,
            "  A git-guard or a prompt that said nothing has no time there, so it isn't in these numbers."]


def _told(took: list[float]) -> str:
    high = took[max(0, -(-95 * len(took) // 100) - 1)]
    return f"{len(took)} times, median {statistics.median(took):.0f} ms, 95th percentile {high:.0f} ms, together {sum(took) / 1000:.1f} s"


# --- the two hooks that it runs ----------------------------------------------------------------------------


def program_at(given: str | None) -> str:
    found = shutil.which(given or "erudition")
    if not found:
        raise CantMeasure("there is no `erudition` on PATH." if given is None else "there is no program at that path.")
    return found


def python_of(program: str) -> str:
    """The Python that the installed program runs with: the one of its own environment, or, for the launcher, that of the
    version in use. What else lies beside the launcher isn't Erudition's."""
    folder, name = Path(program).resolve().parent, "python.exe" if WINDOWS else "python"
    if (folder.parent / "pyvenv.cfg").exists() and (folder / name).exists():
        return str(folder / name)
    home = Path(os.environ.get("ERUDITION_HOME") or (
        Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "erudition" if WINDOWS else Path.home() / ".local/share/erudition"))
    try:
        version = (home / "current").read_text(encoding="utf-8").strip()
    except OSError:
        version = ""
    if version and (python := home / "versions" / version / ("Scripts/python.exe" if WINDOWS else "bin/python")).exists():
        return str(python)
    raise CantMeasure("the Python of the installed `erudition` wasn't found.")


def _scope() -> list[str]:
    """What this account's own hooks name, so that the guard judges as it does for it."""
    try:
        settings = (config_folder() / "settings.json").read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as exc:
        raise CantMeasure(f"this account's settings can't be read ({type(exc).__name__}).") from None
    scopes = {found[2] for found in HOOK.finditer(settings) if found[1] == "git-guard" and found[2]}
    if len(scopes) > 1:
        raise CantMeasure("this account's settings hold hooks of more than one scope.")
    return [part for scope in scopes for part in ("--scope", scope)]


def _took(argv: Sequence[str], given: str, what: str) -> float:
    """Milliseconds from its start to its end. One that fails or says something did other work than what is measured."""
    began = time.perf_counter()
    try:
        done = subprocess.run(argv, input=given, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
    except subprocess.TimeoutExpired:
        raise CantMeasure(f"{what} didn't end within a minute.") from None
    except OSError as exc:
        raise CantMeasure(f"{what} can't be started ({type(exc).__name__}).") from None
    took = (time.perf_counter() - began) * 1000
    if done.returncode:
        raise CantMeasure(f"{what} ended with {done.returncode}.")
    if done.stderr.strip() or done.stdout.strip() not in ("", "{}"):
        raise CantMeasure(f"{what} said something, so it did more than a quiet one.")
    return took


def run(program: str) -> list[str]:
    python, scope, here = python_of(program), _scope(), os.getcwd()
    asked = {"session_id": "hook-speed", "transcript_path": str(config_folder() / "projects" / "hook-speed" / "none.jsonl"), "cwd": here}
    guard = json.dumps({**asked, "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "ls -la"}})
    prompt = json.dumps({**asked, "hook_event_name": "UserPromptSubmit", "prompt": PROMPT})
    bare = "a bare start of its Python"
    them = {bare: ([python, "-P", "-c", ""], ""), "git-guard": ([program, "hook", "git-guard", *scope], guard),
            "prompt": ([program, "hook", "prompt", *scope], prompt)}
    took: dict[str, list[float]] = {what: [] for what in them}
    for turn in range(TIMES + 1):
        for what, (argv, given) in them.items():
            ms = _took(argv, given, what)
            if turn:  # the first of each reads its files from the disk
                took[what].append(ms)
    median = {what: statistics.median(each) for what, each in took.items()}
    return [f"Run {TIMES} times each, in turns; medians:", f"  {bare:<28} {median[bare]:.0f} ms",
            *(f"  {what:<28} {median[what]:.0f} ms, {median[what] / median[bare]:.1f} bare starts" for what in ("git-guard", "prompt"))]


# --- the page's server ----------------------------------------------------------------------------------------


class Look(NamedTuple):
    processor: float
    age: float
    ids: tuple[int, ...]


def seconds_of(told: str) -> float:
    """What `ps` calls a time: [[days-]hours:]minutes:seconds."""
    days, _, clock = told.strip().rpartition("-")
    seconds = 0.0
    for part in clock.split(":"):
        seconds = seconds * 60 + float(part)
    return seconds + 86400 * int(days or 0)


_PROCESSES = ("Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | ForEach-Object { '{0}|{1}|{2}|{3}' -f $_.ProcessId, "
              "(($_.KernelModeTime + $_.UserModeTime) / 1e7), ((Get-Date) - $_.CreationDate).TotalSeconds, $_.CommandLine }")


def server_now(program: str) -> Look | None:
    """The page's server as the system knows it. On Windows the Python of a version starts the real one as its child,
    with the same command line: both are the server."""
    if WINDOWS:
        rows = [line.split("|", 3) for line in _said(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _PROCESSES]).splitlines()]
        found = [Look(float(row[1].replace(",", ".")), float(row[2].replace(",", ".")), (int(row[0]),)) for row in rows if len(row) == 4 and IS_SERVER.search(row[3].strip())]
    else:
        rows = [line.split(None, 3) for line in _said(["ps", "-axo", "pid=,time=,etime=,args="]).splitlines()]
        found = [Look(seconds_of(row[1]), seconds_of(row[2]), (int(row[0]),)) for row in rows if len(row) == 4 and IS_SERVER.search(row[3].strip())]
    if len(found) > (2 if WINDOWS else 1):
        raise CantMeasure("more than one page server runs here.")
    if not found:
        return None
    return Look(sum(one.processor for one in found), max(one.age for one in found), tuple(sorted(id for one in found for id in one.ids)))


def _said(argv: Sequence[str]) -> str:
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=True).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise CantMeasure(f"the system didn't tell its processes ({type(exc).__name__}).") from None


def stats_now(program: str) -> dict[str, float]:
    try:
        done = subprocess.run([program, "ui", "--stats"], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
        said = json.loads(done.stdout)
        return {name: float(said[name]) for name in COUNTED}
    except (OSError, subprocess.SubprocessError, ValueError, LookupError, TypeError):
        raise CantMeasure("no page server of this account's vault says what it did.") from None


def server(program: str) -> list[str]:
    looks, stats = [], []
    for turn in range(2):
        if turn:
            time.sleep(APART)
        look = server_now(program)
        if look is None:
            raise CantMeasure("no page server runs here.")
        looks.append(look)
        stats.append(stats_now(program))
    first, last = looks
    over = last.age - first.age
    if last.ids != first.ids or over <= 0 or last.processor < first.processor:
        raise CantMeasure("another server took over while it was measured.")
    now = {name: (stats[1][name] - stats[0][name]) / over for name in COUNTED}
    ever = {name: stats[1][name] / last.age for name in COUNTED}
    return ["The page's server:", f"  now: {100 * (last.processor - first.processor) / over:.1f}% of a core over {over:.0f} s; {_a_second(now)}",
            f"  since its start {last.age / 3600:.1f} h ago: {100 * last.processor / last.age:.1f}% of a core; {_a_second(ever)}"]


def _a_second(rates: dict[str, float]) -> str:
    *first, built, sent = (f"{rates[name]:.1f} {said}" for name, said in COUNTED.items())
    return f"{', '.join([*first, built])} and {sent} a second"


# --- all of it ----------------------------------------------------------------------------------------------------


def version_of(program: str | None) -> str:
    try:
        said = subprocess.run([program_at(program), "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=True).stdout
        version = re.search(r"\d+\.\d+\.\S+", said)
    except (CantMeasure, OSError, subprocess.SubprocessError):
        version = None
    return version[0] if version else "(no version)"


def machine() -> str:
    return (f"{platform.system()} {platform.release()} ({platform.machine()}, {os.cpu_count()} cores), Python {platform.python_version()}, load {_load()}, "
            f"{dt.datetime.now():%Y-%m-%d %H:%M}")


def _load() -> str:
    if not WINDOWS:
        return f"{os.getloadavg()[0]:.1f}"
    try:
        return f"{float(_said(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', '(Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average']).strip().replace(',', '.')):.0f}%"
    except (CantMeasure, ValueError):
        return "unknown"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="What Erudition's hooks and its page server cost on this machine.")
    for part, what in (("real", "the hooks' times in this account's transcripts"), ("run", "git-guard and prompt, run here"), ("server", "the page's server that runs now")):
        parser.add_argument(f"--{part}", action="store_true", help=what)
    parser.add_argument("--days", type=int, default=7, help="with --real: how many days, the last one among them (7)")
    parser.add_argument("--until", type=dt.date.fromisoformat, default=None, help="with --real: the last day, YYYY-MM-DD (today)")
    parser.add_argument("--program", help="the `erudition` to measure, else the one on PATH")
    args = parser.parse_args(argv)
    parts = {"real": lambda: real(args.days, args.until or dt.date.today()), "run": lambda: run(program_at(args.program)), "server": lambda: server(program_at(args.program))}
    wanted = [part for part in parts if getattr(args, part)] or list(parts)
    print(f"Erudition {version_of(args.program)} on {machine()}", flush=True)
    code = 0
    for part in wanted:
        try:
            print("\n".join(parts[part]()), flush=True)
        except CantMeasure as exc:
            print(f"--{part} has no number: {exc}", flush=True)
            code = 2
    return code


if __name__ == "__main__":
    sys.exit(main())
