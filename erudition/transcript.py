"""Read one Claude Code session transcript (JSONL) into a Session.

Claude Code writes one JSONL file per session under
`~/.claude/projects/<slug>/<session-id>.jsonl`. The format is not a public
contract and gains record types between versions, so this module reads only
fields verified against real transcripts (2026-12-05, Claude Code 2.1):
`type`, `isMeta`, `isSidechain`, `isCompactSummary`, `message.content`,
`cwd`, `timestamp`, `aiTitle`, `sessionId`. Everything else is ignored, and a
line that doesn't parse is skipped.

Only what the user and the main agent did counts: subagent (sidechain)
records, thinking, attachments and turns the user didn't write (a compaction's
summary, a message T3 Code relayed or wrote itself) never reach a Session. A
tool result is read only to learn whether an `append_log_line` call wrote its
line (`tool_use_id`, `is_error`, `content`, checked 2026-12-09 on Claude Code
2.1.339). Erudition's tool reports a failure as ordinary text, so only a
result that confirms the line (`Logged to …`, `Already logged: …`) counts.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import shlex
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath

from erudition.manifest import AutomationSpec
from erudition.state import _parse as _timestamp

LOG_TOOL = "append_log_line"
# platform: Claude Code injects these blocks into user turns; none is the user talking.
_DROP_BLOCKS = re.compile(
    r"<(system-reminder|local-command-stdout|local-command-stderr|local-command-caveat|"
    r"task-notification|bash-stdout|bash-stderr|bash-input|pasted_content|command-message)\b[^>]*>"
    r"[\s\S]*?</\1>",
)
# platform: only this first line tells a message T3 Code relayed from a typed one; no field does (checked 2026-12-22).
_RELAYED = re.compile(r"\[T3 Code: [^\n]*\bnot (?:from )?the user\b[^\n]*\]")
# platform: T3 Code writes these into a thread as user turns without that line, and no field tells either: its own sentences do (its build of 2026-12-22 and 685 real ones; the second is an older build's).
_ENDED = r"\[(?:completed|failed|cancelled|interrupted)\]"
_NOTICE = re.compile("|".join((
    rf'Delegated task (?:"[^\n]*" )?{_ENDED}(?: in child thread \S+)? \(…[^\s)]*\)[:.]',
    rf"Delegated task node:\S+ [^\n]*{_ENDED}[:.]",
    r"Delegated task \S+ (?:reached a terminal state\. Use task_status |[^\n]*\. (?:Use|Read it with) t3_pending_request )",
    r"Delegated tasks? finished\. (?:Read the result with|Call) task_status ",
    r"The thread you launched, [^\n]+, ended: [a-z]+\. Read it with t3_thread_read ",
    r"Update on pull request #\d+ \(https?://\S+\), which T3 Code is watching for you:",
    r"Pull request #\d+ \(https?://\S+\) was [^\n]+, so T3 Code stopped watching it\.",
    r"Note: the (?:T3 server restarted|agent runtime process exited), and this background work was cancelled ",
    r"Continue where you left off\. Your last turn was cut short, so a command or other action it started ",
    r"The user linked [^\n]+ with \S+ access\. Pass environmentId ",
    r"Context handoff \([a-z]+_[a-z_/, ]*\)(?::\n|\. \d+ handoff records; )",
)))
# platform: T3 Code puts a message under this line when a text of its own goes out in the same turn.
UNDER_A_NOTICE = "\n\nUser message:\n"
# platform: Claude Code records an interruption, alone in its turn, and its own context commands as user turns.
_NO_REQUEST = re.compile(r"\[Request interrupted by user(?: for [^\]\n]*)?\]\s*\Z|/(?:compact|context)(?!\S)")


@dataclass
class Session:
    session_id: str
    path: Path
    cwd: str = ""
    ended: dt.datetime | None = None
    title: str = ""
    prompts: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    commits: list[str] = field(default_factory=list)
    final: str = ""
    logged_projects: list[str] = field(default_factory=list)
    last_log: int = 0
    last_work: int = 0
    events: int = field(default=0, repr=False)
    log_calls: dict[str, tuple[str, int]] = field(default_factory=dict, repr=False)

    @property
    def worked_after_log(self) -> bool:
        """Whether a prompt, file edit or commit came after the last
        confirmed `append_log_line` call."""
        return self.last_work > self.last_log

    def tick(self) -> int:
        self.events += 1
        return self.events

    def worked(self) -> None:
        self.last_work = self.tick()

    @property
    def short_id(self) -> str:
        """The Log-line id: the session id's hex, first 12 characters."""
        return self.session_id.replace("-", "")[:12]


def parse(path: str | Path) -> Session | None:
    """The session in `path`, or None when it holds no prompt from the user
    or isn't there. Raises OSError when it can't be read."""
    path = Path(path)
    session = Session(session_id=path.stem, path=path)
    try:
        handle = path.open(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return None
    with handle:
        for raw in handle:
            try:
                record = json.loads(raw)
            except (ValueError, RecursionError):
                continue
            if isinstance(record, dict):
                _take(session, record)
    return session if session.prompts else None


def _take(session: Session, record: dict) -> None:
    kind = record.get("type")
    if kind == "ai-title" and isinstance(record.get("aiTitle"), str):
        session.title = record["aiTitle"].strip()
    if record.get("isSidechain") or kind not in ("user", "assistant"):
        return
    stamp = _timestamp(record.get("timestamp"))
    if stamp:
        session.ended = stamp
    if not session.cwd and isinstance(record.get("cwd"), str):
        session.cwd = record["cwd"]
    message = record.get("message")
    if not isinstance(message, dict):
        return
    content = message.get("content")
    if kind == "user":
        if record.get("isMeta") or record.get("isCompactSummary"):
            return
        _log_results(session, content)
        prompt = message_of(_prompt_text(content))
        if _asked_by_the_user(prompt):
            session.prompts.append(prompt)
            session.worked()
        return
    if not isinstance(content, list):
        return
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and isinstance(block.get("text"), str) and block["text"].strip():
            session.final = block["text"].strip()
        elif block.get("type") == "tool_use":
            _tool_use(session, block.get("name"), block.get("input") or {}, block.get("id"))


def _asked_by_the_user(prompt: str) -> bool:
    return bool(prompt) and not (is_relayed(prompt) or is_notice(prompt) or is_no_request(prompt))


def message_of(prompt: str) -> str:
    """The prompt (as `_prompt_text` gives it) without the notice of T3
    Code's that stands above a message in the same turn. A notice alone stays."""
    return prompt.rpartition(UNDER_A_NOTICE)[2].strip() if is_notice(prompt) else prompt


def is_notice(prompt: str) -> bool:
    """Whether the prompt begins with what T3 Code writes by itself: a
    delegate's or a launched thread's end, a pull request's news, a restart,
    a linked machine, a thread handed over."""
    return bool(_NOTICE.match(prompt))


def is_relayed(prompt: str) -> bool:
    """Whether T3 Code relayed the prompt (its text without tags, as
    `_prompt_text` gives it) from another thread or a tool, so no person
    typed it."""
    return bool(_RELAYED.match(prompt))


def is_no_request(prompt: str) -> bool:
    """Whether the prompt is Claude Code's own record of an interruption or
    of a context command, so it asks for nothing."""
    return bool(_NO_REQUEST.match(prompt))


def _prompt_text(content) -> str:
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return ""
        content = "\n".join(
            b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"
        )
    if not isinstance(content, str):
        return ""
    command = re.search(r"<command-name>\s*([^<]*?)\s*</command-name>", content)
    if command:
        args = re.search(r"<command-args>([\s\S]*?)</command-args>", content)
        return f"{command.group(1)} {args.group(1).strip() if args else ''}".strip()
    return re.sub(r"</?[a-z][a-z0-9_-]*(?:\s[^>]*)?>", "", _DROP_BLOCKS.sub("", content)).strip()


def _tool_use(session: Session, name, tool_input: dict, call_id) -> None:
    """`append_log_line` counts under any MCP server name (`mcp__<server>__…`)."""
    if not isinstance(tool_input, dict):
        return
    if name in ("Edit", "Write", "NotebookEdit", "MultiEdit"):
        target = tool_input.get("file_path") or tool_input.get("notebook_path")
        if isinstance(target, str) and target not in session.files:
            session.files.append(target)
        session.worked()
    elif name in ("Bash", "PowerShell") and isinstance(tool_input.get("command"), str):
        found = commit_messages(tool_input["command"])
        session.commits.extend(found)
        if found:
            session.worked()
    elif isinstance(name, str) and (name == LOG_TOOL or name.endswith("__" + LOG_TOOL)):
        project = tool_input.get("project")
        if isinstance(project, str) and project.strip() and isinstance(call_id, str):
            session.log_calls[call_id] = (project.strip(), session.tick())


def _log_results(session: Session, content) -> None:
    """Each `append_log_line` result that confirms its line: the call's
    project joins `logged_projects` and the call becomes the last log, as
    of when it was made, so work sent alongside it still counts as after."""
    if not isinstance(content, list):
        return
    for block in content:
        if not (isinstance(block, dict) and block.get("type") == "tool_result") or block.get("is_error"):
            continue
        call_id = block.get("tool_use_id")
        call = session.log_calls.pop(call_id, None) if isinstance(call_id, str) else None
        if call is None or not unwrapped(_result_text(block.get("content"))).startswith(("Logged to ", "Already logged: ")):
            continue
        project, made_at = call
        session.logged_projects.append(project)
        session.last_log = max(session.last_log, made_at)


def _result_text(content) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content
                         if isinstance(b, dict) and isinstance(b.get("text"), str)).strip()
    return ""


def unwrapped(text: str) -> str:
    """An MCP tool's own text: Claude Code stores it as `{"result": …}`
    (checked 2026-12-17, 2.1.351)."""
    if text.startswith('{"result"'):
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            return text
        if isinstance(data, dict) and isinstance(data.get("result"), str):
            return data["result"]
    return text


def logged_itself(session: Session, project: str) -> bool:
    """Whether `session` logged `project` (case-insensitive) with
    `append_log_line` and did no work after its last log."""
    wanted = project.casefold()
    return not session.worked_after_log and any(p.casefold() == wanted for p in session.logged_projects)


def commit_messages(command: str) -> list[str]:
    """The first line of each `git commit -m` message in a shell command."""
    out = []
    for match in re.finditer(r"\bgit\b(?:\s+-[Cc]\s+\S+)*\s+commit\b", command):
        rest = command[match.end():]
        first = _heredoc_message(rest) or _argument_message(rest)
        if first:
            out.append(first)
    return out


def _first_line(text: str) -> str:
    return next((l.strip() for l in text.splitlines() if l.strip()), "")


def _heredoc_message(rest: str) -> str:
    """A message given as a bash heredoc (`-m "$(cat <<'EOF' … EOF)"`) or a
    PowerShell here-string (`-m @' … '@`), when the first one on this
    command's line is one of those."""
    line = rest.split("\n", 1)[0]
    here = re.match(r"[^\n]*?(?:-m|--message)\s+@(['\"])[ \t]*\r?\n([\s\S]*?)\r?\n\1@", rest)
    if here and "@" + here.group(1) in line:
        return _first_line(here.group(2))
    if "<<" in line:
        heredoc = re.match(r"[^\n]*?<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n([\s\S]*?)\n\s*\1\b", rest)
        if heredoc:
            return _first_line(heredoc.group(2))
    return ""


def _argument_message(rest: str) -> str:
    """The `-m` / `--message` value among the arguments up to the next shell
    operator (`;`, `&&`, `||`, `|`) outside quotes."""
    lexer = shlex.shlex(rest.split("\n", 1)[0], posix=True, punctuation_chars=";&|")
    lexer.whitespace_split = True
    words: list[str] = []
    try:
        for token in lexer:
            if token and set(token) <= set(";&|"):
                break
            words.append(token)
    except ValueError:  # platform: shlex raises on unbalanced quotes; the words read so far stand
        pass
    for word, nxt in zip(words, [*words[1:], ""], strict=True):
        if word == "--message" or re.fullmatch(r"-[a-zA-Z]*m", word):  # platform: git commit's bundled short flags (-am, -qam)
            return _first_line(nxt)
        if word.startswith("--message="):
            return _first_line(word.split("=", 1)[1])
        if word.startswith("-m") and not word.startswith("--"):
            return _first_line(word[2:])
    return ""


def _pure(path: str):
    return PureWindowsPath(path) if re.match(r"^[A-Za-z]:[\\/]|^\\\\", path) else PurePosixPath(path)


def _parts(path: str) -> list[str]:
    parts = list(_pure(path).parts)
    if sys.platform.startswith("linux"):
        return parts
    return [p.casefold().rstrip("\\/") for p in parts]


def _inside(child: str, parent: str) -> list[str] | None:
    """The parts of `child` below `parent`, or None when it isn't inside."""
    c, p = _parts(child), _parts(parent)
    if len(c) < len(p) or c[: len(p)] != p:
        return None
    return list(_pure(child).parts)[len(p):]


def project_for(
    session: Session, projects_root: str | Path, spec: AutomationSpec, vault_path: str | Path
) -> str | None:
    """The project note a session's work belongs to, or None when it must be
    dropped: cwd in the vault, outside projects_root, or not allowlisted.
    A cwd in a linked worktree counts as its main checkout."""
    from erudition.git_utils import in_projects_root

    if not session.cwd:
        return None
    judged, worktree = in_projects_root(session.cwd, projects_root)
    cwd = str(judged) if worktree is not None else session.cwd
    if _inside(cwd, str(vault_path)) is not None:
        return None
    below = _inside(cwd, str(projects_root))
    if not below:
        return None
    if _inside(str(vault_path), str(_pure(str(projects_root)) / below[0])) is not None:
        return None
    return spec.project_for(below[0])


def find_transcripts(transcripts_dir: str | Path) -> list[Path]:
    """Every session file: `<dir>/<project slug>/<id>.jsonl`, top level only
    (subagent transcripts live in nested folders)."""
    return sorted(Path(transcripts_dir).glob("*/*.jsonl"))


def list_transcripts(transcripts_dir: str | Path) -> tuple[list[Path], list[OSError]]:
    """The same, and why each folder that is there can't be listed: whoever
    never looks again must know that there may be more."""
    unlisted: list[OSError] = []

    def entries(folder: Path) -> list[Path]:
        try:
            return sorted(folder.iterdir())
        except (FileNotFoundError, NotADirectoryError):
            return []
        except OSError as exc:
            unlisted.append(exc)
            return []

    found = [path for folder in entries(Path(transcripts_dir)) for path in entries(folder) if path.suffix == ".jsonl"]
    return found, unlisted


def _cut(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def record_for_llm(session: Session, projects_root: str | Path | None = None, limit: int = 6000) -> str:
    """The text the summariser gets for one session. Not redacted: the caller
    redacts it before it goes anywhere."""
    prompts = session.prompts
    if len(prompts) > 15:
        prompts = prompts[:12] + ["…"] + prompts[-3:]
    lines = []
    if session.title:
        lines.append(f"Title: {_cut(session.title, 200)}")
    lines.append("User prompts:")
    lines += [f"- {_cut(p, 300)}" for p in prompts]
    if session.files:
        lines.append("Files changed:")
        for f in session.files[:30]:
            rel = f
            if projects_root and session.cwd:
                below = _inside(f, str(Path(projects_root)))
                if below and len(below) > 1:
                    rel = "/".join(below[1:])
            lines.append(f"- {rel}")
    if session.commits:
        lines.append("Commits:")
        lines += [f"- {_cut(c, 200)}" for c in session.commits[:20]]
    if session.final:
        lines.append(f"Final reply: {_cut(session.final, 1000)}")
    text = "\n".join(lines)
    return text if len(text) <= limit else text[: limit - 1] + "…"
