"""Acceptance grep for a work account's session (v5 ticket 10, v6 ticket
05): does personal vault content appear anywhere in its transcript?

    python scripts/transcript_grep.py TRANSCRIPT.jsonl [...] [--vault PATH] [--account tuncarp]
    python scripts/transcript_grep.py --terms-only [--vault PATH] [--account tuncarp]
    python scripts/transcript_grep.py --files PATH [...]        # plain files, read through links; LICENSE files skipped

Content terms come from `erudition.terms`: the H1 and the file name of every
note under `02-Areas/`, `05-Self/`, top-level `00-Inbox/` and every project
folder, minus the notes the account can read, plus a few fixed phrases.
Terms the account can legitimately see are dropped: tool and skill names
(`Eru`, `Erudition`, `EruVoice`, `eru-*`, `mcp__*`), folder names under the
host's `projects_root` (repo names are visible by design), any term that
occurs in a note the account can read or in a Log line of a project it can
log, and a few generic single words (`Self`, `Profile`, ...) that would
match ordinary code. The account's grants come from the approved
`System/access.lock`, else from the live manifest. Matching is whole-word
and case-insensitive.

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

from erudition import access, logline
from erudition import terms as personal_terms
from erudition.interface import load_interface
from erudition.manifest import host_key, load_manifest

FIXED = ("job search", "side hustle", "side-hustle", "Garmin")
SKIP_RECORDS = {"last-prompt", "queue-operation", "custom-title", "api-request", "api-request-blob",
                "api-request-shape", "api-request-route", "summary"}
SKIP_ATTACHMENTS = {"prompt_snapshot", "queued_command"}


def _vault(arg: str | None) -> Path:
    if arg:
        return Path(arg).expanduser().resolve()
    from erudition.config import load_config

    return load_config().vault_path


def _table(vault: Path, account_id: str) -> access.AccessTable:
    lock = access.load_lock(vault)
    table = lock if isinstance(lock, access.AccessTable) else load_manifest(vault).access
    if account_id not in table.accounts or account_id == access.PERSONAL:
        known = ", ".join(sorted(a for a in table.accounts if a != access.PERSONAL)) or "none"
        raise SystemExit(f"no account {account_id!r} in the vault's access table (known: {known})")
    return table


def _all_notes(vault: Path) -> list[Path]:
    found = []
    for dirpath, dirnames, filenames in os.walk(vault):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        found += [Path(dirpath) / f for f in sorted(filenames) if f.endswith(".md")]
    return found


def _visible_text(vault: Path, table: access.AccessTable, account_id: str, readable: list[Path]) -> str:
    """The notes the account can read and the Log lines of the projects it
    can log, lowercased."""
    parts = []
    for note in readable:
        try:
            parts.append(note.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
    manifest = load_manifest(vault)
    interface = load_interface(vault, manifest)
    if interface is not None:
        root = interface.folders.projects.strip("/")
        projects = {Path(rel).stem for rel in access._project_notes(vault, root)
                    if access.decide(table, account_id, rel, "log", vault).allowed}
        if projects:
            parts += [entry.line for entry in logline.read_log_lines(vault, interface, projects, None)]
    return "\n".join(parts).lower()


def terms(vault: Path, account_id: str) -> list[str]:
    table = _table(vault, account_id)
    manifest = load_manifest(vault)
    interface = load_interface(vault, manifest)
    root = interface.folders.projects.strip("/") if interface else access.DEFAULT_PROJECTS_NOTES

    def can_read(note: Path) -> bool:
        return access.decide(table, account_id, note.relative_to(vault).as_posix(), "read", vault).allowed

    readable = [n for n in _all_notes(vault) if can_read(n)]
    hidden = [n for n in personal_terms.personal_notes(vault, root) if not can_read(n)]
    code_root = table.projects_root(host_key())
    repos = {p.name.casefold() for p in code_root.iterdir() if p.is_dir()} if code_root and code_root.is_dir() else set()
    visible = _visible_text(vault, table, account_id, readable)
    found = {t.lower(): t for t in personal_terms.note_terms(
        hidden, keep=lambda term: term.casefold() not in repos and not _pattern(term).search(visible))}
    for phrase in FIXED:
        found.setdefault(phrase.lower(), phrase)
    return sorted(found.values(), key=str.lower)


def _pattern(term: str) -> re.Pattern[str]:
    return personal_terms.pattern(term)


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
    parser.add_argument("--account", default="tuncarp")
    parser.add_argument("--terms-only", action="store_true", help="print the generated term list and exit")
    parser.add_argument("--files", nargs="+", type=Path, help="grep plain files or folders (links followed)")
    args = parser.parse_args(argv)
    term_list = terms(_vault(args.vault), args.account)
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
