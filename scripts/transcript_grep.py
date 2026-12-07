"""Acceptance grep for a scoped session (v5 ticket 10): does personal vault
content appear anywhere in a work session's transcript?

    python scripts/transcript_grep.py TRANSCRIPT.jsonl [...] [--vault PATH] [--scope tuncarp]
    python scripts/transcript_grep.py --terms-only [--vault PATH] [--scope tuncarp]
    python scripts/transcript_grep.py --files PATH [...]        # plain files, read through links; LICENSE files skipped

Content terms are generated from the personal vault: the H1 and the file
name of every note under `02-Areas/`, `05-Self/`, top-level `00-Inbox/` and
every project folder outside the scope, plus a few fixed phrases. Terms the
scope can legitimately see are dropped: tool and skill names (`Eru`,
`Erudition`, `EruVoice`, `eru-*`, `mcp__*`) and any term that occurs in the
scope's own notes or its projects' Log lines, and a few generic single words (`Self`, `Profile`, ...)
that would match ordinary code. Matching is whole-word and
case-insensitive.

In a transcript, every record the model saw or wrote is checked (assistant
text, tool results, hook output, loaded instructions), except the user's own
words: prompts, and the tool-call arguments the model copied from them. A
term the user typed in a prompt of that session is not a hit either. Exit 1
when anything matches.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

FIXED = ("job search", "side hustle", "side-hustle", "Garmin")
GENERIC = {"self", "profile", "index", "notes", "readme", "inbox", "career"}
ALLOWED_NAMES = re.compile(r"^(eru|erudition|eruvoice|eru-.*|mcp__.*)$", re.IGNORECASE)
SKIP_RECORDS = {"last-prompt", "queue-operation", "custom-title", "api-request", "api-request-blob",
                "api-request-shape", "api-request-route", "summary"}
SKIP_ATTACHMENTS = {"prompt_snapshot", "queued_command"}
_H1 = re.compile(r"^# (.+)$", re.MULTILINE)


def _vault(arg: str | None) -> Path:
    if arg:
        return Path(arg).expanduser().resolve()
    from erudition.config import load_config

    return load_config().vault_path


def _title(note: Path) -> str:
    try:
        text = note.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return note.stem
    match = _H1.search(text)
    title = match.group(1).strip() if match else note.stem
    return re.sub(r"\[\[|\]\]|[*_`]", "", title).strip()


def _notes_under(folder: Path, recursive: bool = True) -> list[Path]:
    if not folder.is_dir():
        return []
    found = folder.rglob("*.md") if recursive else folder.glob("*.md")
    return sorted(p for p in found if p.is_file())


def _scope(vault: Path, name: str):
    from erudition.manifest import load_manifest
    from erudition.scope import Scope

    spec = load_manifest(vault).scopes.get(name)
    if spec is None:
        raise SystemExit(f"no scope {name!r} in the vault's manifest")
    return Scope(spec, vault)


def _visible_text(vault: Path, scope) -> str:
    """The scope's own notes and its projects' Log lines, lowercased. Shared
    files don't count: a personal name in a shared file is still worth catching."""
    parts = []
    for entry in scope.spec.notes:
        path = vault / entry
        for note in ([path] if path.is_file() else _notes_under(path)):
            try:
                parts.append(note.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
    from erudition import logline
    from erudition.interface import load_interface
    from erudition.manifest import load_manifest

    interface = load_interface(vault, load_manifest(vault))
    if interface is not None:
        projects = set(scope.projects(interface.folders.projects))
        parts += [entry.line for entry in logline.read_log_lines(vault, interface, projects, None)]
    return "\n".join(parts).lower()


def terms(vault: Path, scope_name: str) -> list[str]:
    scope = _scope(vault, scope_name)
    notes = _notes_under(vault / "02-Areas") + _notes_under(vault / "05-Self") + _notes_under(vault / "00-Inbox", False)
    projects = vault / "01-Projects"
    for folder in sorted(p for p in projects.iterdir() if p.is_dir()) if projects.is_dir() else []:
        rel = folder.relative_to(vault).as_posix()
        if not scope.readable(rel + "/x.md"):
            notes += _notes_under(folder)
    visible = _visible_text(vault, scope)
    found: dict[str, str] = {}
    for note in notes:
        for title in {_title(note), note.stem}:
            if (len(title) < 3 or title.lower() in GENERIC or ALLOWED_NAMES.match(title)
                    or _pattern(title).search(visible)):
                continue
            found.setdefault(title.lower(), title)
    for phrase in FIXED:
        found.setdefault(phrase.lower(), phrase)
    return sorted(found.values(), key=str.lower)


def _pattern(term: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w-]){re.escape(term)}(?![\w-])", re.IGNORECASE)


def _prompt_text(record: dict) -> str | None:
    """The user's own words in a `user` record, or None for a tool result."""
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list) and not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict))
    return None


def _checked_text(record: dict) -> str:
    kind = record.get("type")
    if kind in SKIP_RECORDS:
        return ""
    if kind == "attachment":
        attachment = record.get("attachment") or {}
        return "" if attachment.get("type") in SKIP_ATTACHMENTS else json.dumps(attachment, ensure_ascii=False)
    content = (record.get("message") or {}).get("content")
    if kind == "user":
        if not isinstance(content, list):
            return ""
        return json.dumps([b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"],
                          ensure_ascii=False)
    if kind == "assistant":
        if not isinstance(content, list):
            return str(content or "")
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return json.dumps(record, ensure_ascii=False)


def grep_transcript(path: Path, term_list: list[str]) -> list[str]:
    records = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            records.append(json.loads(line))
        except ValueError:
            continue
    said = " ".join(t for r in records if r.get("type") == "user" and (t := _prompt_text(r)))
    live = [t for t in term_list if not _pattern(t).search(said)]
    hits = []
    for number, record in enumerate(records, 1):
        if record.get("type") == "user" and _prompt_text(record) is not None:
            continue
        text = _checked_text(record)
        for term in live:
            match = _pattern(term).search(text)
            if match:
                start = max(0, match.start() - 60)
                hits.append(f"{path.name}:{number} {record.get('type')} {term!r}: …{text[start:match.end() + 60]}…")
    return hits


def grep_files(paths: list[Path], term_list: list[str]) -> list[str]:
    hits = []
    for root in paths:
        files = [root] if root.is_file() else [Path(d) / f for d, _, fs in os.walk(root, followlinks=True) for f in fs]
        for path in files:
            if path.name.upper().startswith(("LICENSE", "COPYING")):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            hits += [f"{path} {term!r}" for term in term_list if _pattern(term).search(text)]
    return hits


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="transcript_grep")
    parser.add_argument("transcripts", nargs="*", type=Path)
    parser.add_argument("--vault")
    parser.add_argument("--scope", default="tuncarp")
    parser.add_argument("--terms-only", action="store_true", help="print the generated term list and exit")
    parser.add_argument("--files", nargs="+", type=Path, help="grep plain files or folders (links followed)")
    args = parser.parse_args(argv)
    term_list = terms(_vault(args.vault), args.scope)
    if args.terms_only:
        print("\n".join(term_list))
        return 0
    hits = grep_files(args.files, term_list) if args.files else []
    for transcript in args.transcripts:
        hits += grep_transcript(transcript, term_list)
    print("\n".join(hits))
    kind = "files" if args.files else "assistant/tool records"
    print(f"{len(hits)} hits in {kind} ({len(term_list)} terms)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
