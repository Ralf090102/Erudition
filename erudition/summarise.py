"""Compress one redacted session record into a Log line's `what → outcome`.

The summariser is a headless Claude Code call (`claude -p`, by default on
Haiku with no session saved), so it uses the login the machine already has
and needs no API key. It runs with every tool disallowed, `ERU_AUTOMATION=1`
(so the vault's own hooks skip it) and one fixed temp folder as its cwd (outside
any allowlisted repo). It only ever sees text the caller already redacted;
its reply is scanned again, and a reply that trips a rule is refused.

When the call fails in any way, a deterministic line stands in: the
session's title, else its first prompt.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import Iterable

from erudition.logline import neutralise
from erudition.redact import redact, scan

TIMEOUT_SECONDS = 60
WHAT_LIMIT = 90
OUTCOME_LIMIT = 60
FALLBACK_LIMIT = 80
_DISALLOWED = ["Bash", "PowerShell", "Edit", "Write", "Read", "Glob", "Grep", "WebFetch", "WebSearch", "NotebookEdit", "Agent"]

PROMPT = """You turn a record of one coding session into one line for a work log.

Reply with exactly one JSON object and nothing else:
{{"what": "...", "outcome": "..."}}

Rules:
- "what": what was done, past tense, at most {what} characters, starting with a verb ("Added", "Fixed", "Planned").
- "outcome": the result, at most {outcome} characters, or "" when there is none.
- Plain text only: no markdown, no links, no quotes from files.
- Never include names of people or companies, credentials, email addresses, or anything marked [REDACTED].
- Describe the work at the level of features and decisions, not individual files.

Project: {project}

Session record:
{record}
"""


@dataclass(frozen=True)
class Summary:
    """`by` is "llm" or "fallback"; `reason` says why the fallback was used."""

    what: str
    outcome: str
    by: str
    reason: str = ""


@dataclass(frozen=True)
class SummaryRefused:
    rules: list[str]


def cut(text: str, limit: int) -> str:
    """One line, at most `limit` characters, cut at a word with `…`."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    head = text[: limit - 1]
    if " " in head:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip(" ,;:-") + "…"


def _command(summarizer: str) -> list[str] | None:
    try:
        argv = shlex.split(summarizer, posix=sys.platform != "win32")
    except ValueError:
        return None
    if not argv:
        return None
    argv = [a.strip('"') if sys.platform == "win32" else a for a in argv]
    exe = shutil.which(argv[0])
    if exe is None:
        return None
    argv[0] = exe
    if os.path.basename(exe).lower().split(".")[0] == "claude":
        argv += ["--output-format", "text", "--disallowedTools", *_DISALLOWED]
    return argv


def _parse_reply(stdout: str) -> tuple[str, str] | None:
    match = re.search(r"\{[\s\S]*?\}", stdout)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("what"), str):
        return None
    outcome: str = data["outcome"] if isinstance(data.get("outcome"), str) else ""
    return data["what"], outcome


def fallback(title: str, first_prompt: str, reason: str, deny_terms: Iterable[str] = ()) -> Summary:
    base = title.strip() or first_prompt.strip() or "Worked in this project"
    text = neutralise(redact(base, deny_terms).text)
    return Summary(cut(text, FALLBACK_LIMIT), "", "fallback", reason)


def summarise(
    record_text: str,
    project: str,
    summarizer: str,
    title: str = "",
    first_prompt: str = "",
    deny_terms: Iterable[str] = (),
    timeout: float = TIMEOUT_SECONDS,
) -> Summary | SummaryRefused:
    """`record_text` must already be redacted."""
    deny_terms = list(deny_terms)
    argv = _command(summarizer)
    if argv is None:
        return fallback(title, first_prompt, "summarizer not found", deny_terms)
    prompt = PROMPT.format(what=WHAT_LIMIT, outcome=OUTCOME_LIMIT, project=project, record=record_text)
    env = {**os.environ, "ERU_AUTOMATION": "1"}
    # platform: Claude Code makes a ~/.claude/projects folder per new cwd, so the cwd stays fixed.
    cwd = os.path.join(tempfile.gettempdir(), "erudition-summarise")
    os.makedirs(cwd, exist_ok=True)
    try:
        result = _run(argv, prompt, timeout, cwd, env)
    except subprocess.TimeoutExpired:
        return fallback(title, first_prompt, "summarizer timed out", deny_terms)
    except OSError as exc:
        return fallback(title, first_prompt, f"summarizer failed to start ({exc.__class__.__name__})", deny_terms)
    if result.returncode != 0:
        return fallback(title, first_prompt, f"summarizer exited {result.returncode}", deny_terms)
    parsed = _parse_reply(result.stdout)
    if parsed is None:
        return fallback(title, first_prompt, "summarizer reply unreadable", deny_terms)
    what, outcome = (neutralise(x) for x in parsed)
    if not what:
        return fallback(title, first_prompt, "summarizer reply empty", deny_terms)
    hits = scan(f"{what}\n{outcome}", deny_terms)
    if hits:
        return SummaryRefused(hits)
    return Summary(cut(what, WHAT_LIMIT), cut(outcome, OUTCOME_LIMIT), "llm")


def _run(argv: list[str], prompt: str, timeout: float, cwd: str, env: dict) -> subprocess.CompletedProcess:
    """Run the summarizer; on timeout kill it with every process it started,
    then raise TimeoutExpired. Killing only the top process (cmd.exe, when
    `claude` is an npm .cmd shim) leaves node running, and a child that keeps
    the output pipe open would stall the wait until it exits on its own."""
    windows = sys.platform == "win32"
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=cwd,
        env=env,
        creationflags=flags,  # platform: CREATE_NO_WINDOW, so no console window opens even without a parent console
        start_new_session=not windows,  # platform: a POSIX process group, killed as one by _kill_tree
    )
    try:
        stdout, stderr = proc.communicate(prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        try:
            proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        raise
    return subprocess.CompletedProcess(argv, proc.returncode, stdout, stderr)


def _kill_tree(proc: subprocess.Popen) -> None:
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                timeout=15,
                check=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass
