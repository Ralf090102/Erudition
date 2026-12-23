"""Do a person's corrections repeat? (v21 ticket 16)

    python scripts/corrections.py pick ACCOUNT_FOLDER --out FOLDER [--since 2026-11-06]
    python scripts/corrections.py count FOLDER/judgements.tsv
    python scripts/corrections.py agree FOLDER/judgements.tsv FOLDER/second-reader.tsv
    python scripts/corrections.py leaks EVIDENCE.md FOLDER/candidates.txt [...]

`pick` reads one account's transcripts (`ACCOUNT_FOLDER/projects/*/*.jsonl`), nothing else but that account's
`cleanupPeriodDays`, and writes for the reader, every text masked:

- `candidates.txt`: each prompt a person typed that has a word corrections often have, with the two messages before it.
- `judgements.tsv`: a row per candidate, `id, day, cause`. The reader fills in the cause, in at most eight words, or
  `no correction`; a prompt with two corrections gets a second row with the same id. Picking again keeps the answers.
- `second-reader.txt` and `.tsv`: 40 random candidates for a second reader.
- `unpicked.txt`: 100 random typed prompts the words left out, to see how many corrections they miss.

`FOLDER` must lie outside every git repository: these files hold what the user wrote and stay on the machine.
`count` prints causes, days and counts only, so its output may leave the machine; it refuses a cause long enough to be
a quote. `agree` compares two readers. `leaks` exits 1 when a text shares eight words in a row with the prompts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from erudition import transcript
from erudition.redact import redact
from erudition.state import _parse as timestamp

WORDS = (
    "no", "nope", "nah", "not", "never", "nothing", "none", "wrong", "again", "still", "stop", "instead", "rather",
    "i said", "i told", "i thought", "i mean", "we decided", "we talked", "as we", "talked about", "actually", "already",
    "wait", "hold on", "hmm+", "why", "wdym", "what do you mean", "what are you talking", "confus(?:ed|ing)", "clear(?:er)?",
    "but", "though", "however", "unless", "except", "too", "way more", "concern(?:ed|ing)", "supposed", "should(?:'ve| have)",
    "don't", "didn't", "doesn't", "isn't", "wasn't", "aren't", "won't", "wouldn't", "shouldn't", "haven't", "hasn't",
    "can't", "cannot", "unneeded", "unnecessary", "no need", "need(?:s)? to", "yourself", "by yourself", "automatically",
    "you (?:should|can|forgot|missed|need)", "can you do", "could you not", "forg[eo]t", "miss(?:ed|ing)", "gone", "broken",
    "broke", "error", "failed", "fail(?:s|ing)?", "undo", "revert", "remove", "redo", "tweaks?", "different", "generic",
    "taking", "running for", "how(?:'s| is)? (?:much|progress|long)", "progress", "stuck", "hanging", "make sure", "remember",
    "never ?mind", "mistake", "incorrect", "keep", "just",
)
_WORDS = re.compile(r"\b(?:" + "|".join(WORDS).replace("'", "['’]?") + r")\b", re.IGNORECASE)
# platform: T3 Code writes these into a thread as user turns, without the line that marks a relayed one (2026-12-23).
_T3_WROTE = re.compile(
    r"Delegated task |The thread you launched, \[|(?:Update on pull|Pull) request #\d+ \(https?://|"
    r"Note: the T3 server restarted|Continue where you left off\. Your last turn|The user linked |Context handoff \("
)
_SLASH_COMMAND = re.compile(r"/[a-z][\w:.-]*(?=\s|\Z)")
# platform: what T3 Code puts beside a mention or a quote; in a quote only `comment` is the user's.
_MENTION = re.compile(r"<t3_context\b[\s\S]*?</t3_context>")
_QUOTES = re.compile(r"<assistant_citations>[^\[]*(\[[\s\S]*?\])\s*</assistant_citations>")
# platform: the temp folders of macOS, Linux and Windows. Nobody types there: those sessions are a script's trials.
_TEMP = re.compile(r"(?:/private)?/(?:tmp|var/folders)/|.*[\\/]AppData[\\/]Local[\\/]Temp[\\/]", re.IGNORECASE)
# platform: keys come in shapes `redact` has no rule for; ids and commit shas are masked with them, which loses nothing.
_LONG_TOKEN = re.compile(r"\b(?=[A-Za-z_-]*\d)[A-Za-z0-9_-]{32,}")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
FIRST_DAY = "2026-11-06"
SECOND_READER = 40
UNPICKED = 100
SEED = 16
NO_CORRECTION = "no correction"
LONGEST_CAUSE = 8
SHOWN = 1200
RUN = 8


@dataclass(frozen=True)
class Prompt:
    id: str
    day: str
    text: str
    before: tuple[tuple[str, str], ...]
    quoted: tuple[str, ...]


def _records(path: Path) -> Iterator[dict]:
    with path.open(encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            try:
                record = json.loads(raw)
            except (ValueError, RecursionError):
                continue
            if isinstance(record, dict):
                yield record


def _assistant_text(content) -> str:
    if not isinstance(content, list):
        return ""
    return "\n".join(b["text"] for b in content
                     if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)).strip()


def _cited(quotes: re.Match[str], part: str) -> list[str]:
    """The `comment` (the user's words) or the `text` (the quote) of each quote T3 Code put beside a prompt."""
    try:
        cited = json.loads(quotes.group(1))
    except ValueError:
        return []
    return [str((c.get("citation") or {}).get(part) or "") for c in cited if isinstance(c, dict)]


def _user_text(record: dict) -> tuple[str, list[str]]:
    """The text of a user turn, or of a prompt sent while the agent worked, which Claude Code records as an
    attachment; without what T3 Code put beside it, but for the quotes, which come apart."""
    quoted: list[str] = []

    def own_words(text: str) -> str:
        quoted.extend(q for match in _QUOTES.finditer(text) for q in _cited(match, "text"))
        return _QUOTES.sub(lambda match: "\n".join(_cited(match, "comment")), _MENTION.sub("", text))

    if record.get("type") == "attachment":
        attachment = record.get("attachment") or {}
        is_prompt = attachment.get("type") == "queued_command" and attachment.get("commandMode") == "prompt"
        content = attachment.get("prompt") if is_prompt else None
    elif record.get("type") == "user" and not (record.get("isMeta") or record.get("isCompactSummary")):
        content = (record.get("message") or {}).get("content")
    else:
        return "", []
    if isinstance(content, list):
        content = [{**b, "text": own_words(b["text"])} if isinstance(b, dict) and isinstance(b.get("text"), str) else b
                   for b in content]
    elif isinstance(content, str):
        content = own_words(content)
    return transcript._prompt_text(content), quoted


def _typed(text: str, cwd: str) -> bool:
    return not (transcript.is_relayed(text) or transcript.is_no_request(text) or _T3_WROTE.match(text)
                or _SLASH_COMMAND.match(text) or _TEMP.match(f"{cwd}/"))


def prompts_in(path: Path) -> Iterator[Prompt]:
    messages: list[tuple[str, str]] = []
    for number, record in enumerate(_records(path)):
        if record.get("isSidechain"):
            continue
        if record.get("type") == "assistant":
            text = _assistant_text((record.get("message") or {}).get("content"))
            if text and messages and messages[-1][0] == "agent":
                messages[-1] = ("agent", messages[-1][1] + "\n" + text)
            elif text:
                messages.append(("agent", text))
            continue
        text, quoted = _user_text(record)
        stamp = timestamp(record.get("timestamp"))
        if not text or stamp is None:
            continue
        typed = _typed(text, str(record.get("cwd") or ""))
        if typed:
            yield Prompt(hashlib.sha256(f"{path.stem}:{number}".encode()).hexdigest()[:8],
                         stamp.astimezone().date().isoformat(), text, tuple(messages[-2:]), tuple(quoted))
        messages.append(("user" if typed else "not the user", text))


def _masked(text: str) -> str:
    return _LONG_TOKEN.sub("[REDACTED:long-token]", redact(text).text)


def _shortened(text: str) -> str:
    return text if len(text) <= SHOWN else f"{text[:SHOWN // 4]} […] {text[-SHOWN * 3 // 4:]}"


def _for_the_reader(prompt: Prompt) -> str:
    before = "".join(f"[{who}, before] {_shortened(_masked(text))}\n" for who, text in prompt.before)
    quoted = "".join(f"[quoted] {_shortened(_masked(quote))}\n" for quote in prompt.quoted)
    return f"=== {prompt.id} · {prompt.day}\n{before}{quoted}[PROMPT] {_masked(prompt.text)}\n"


def _own_transcripts(account: Path) -> list[Path]:
    """The account's session files. A link that leaves its `projects` folder is not followed: behind it are
    another account's sessions."""
    projects = account / "projects"
    if not projects.is_dir():
        raise SystemExit(f"{account} holds no projects folder, so it is no account's config folder")
    return [p for p in transcript.find_transcripts(projects) if p.resolve().is_relative_to(projects.resolve())]


def _refuse_a_repository(out: Path) -> None:
    if any((folder / ".git").exists() for folder in (out.resolve(), *out.resolve().parents)):
        raise SystemExit("--out is inside a git repository; prompts never go into one")


def _kept_for(account: Path) -> str:
    try:
        days = json.loads((account / "settings.json").read_text(encoding="utf-8")).get("cleanupPeriodDays")
    except FileNotFoundError:
        days = None
    return "not set" if days is None else str(days)


def _reach(paths: list[Path]) -> str:
    """The day of the oldest record, whoever wrote it."""
    first = [next((s for r in _records(p) if (s := timestamp(r.get("timestamp")))), None) for p in paths]
    return min((s.astimezone().date().isoformat() for s in first if s), default="none")


def _judgements(path: Path) -> list[tuple[str, str, str]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            prompt_id, day, cause = (*line.split("\t"), "", "")[:3]
            rows.append((prompt_id, day, " ".join(cause.split()).lower()))
    return rows


def _write(path: Path, text: str) -> None:
    fresh = path.with_name(path.name + ".new")
    fresh.write_text(text, encoding="utf-8")
    os.replace(fresh, path)


def _rows_to_judge(path: Path, prompts: list[Prompt]) -> str:
    """A row per prompt, with the answers `path` already holds."""
    given = defaultdict(list)
    for prompt_id, _, cause in _judgements(path) if path.exists() else []:
        if cause:
            given[prompt_id].append(cause)
    if given.keys() - {p.id for p in prompts}:
        raise SystemExit(f"{path} holds answers about other prompts; give another --out")
    return "".join(f"{p.id}\t{p.day}\t{cause}\n" for p in prompts for cause in given.get(p.id) or [""])


def _some(prompts: list[Prompt], count: int) -> list[Prompt]:
    return random.Random(SEED).sample(prompts, min(count, len(prompts)))


def pick(account: Path, out: Path, since: str) -> None:
    _refuse_a_repository(out)
    paths = _own_transcripts(account)
    prompts = [p for path in paths for p in prompts_in(path) if p.day >= since]
    candidates = [p for p in prompts if _WORDS.search(p.text)]
    second = _some(candidates, SECOND_READER)
    unpicked = _some([p for p in prompts if not _WORDS.search(p.text)], UNPICKED)
    files = {f"{name}.tsv": _rows_to_judge(out / f"{name}.tsv", some)
             for name, some in (("judgements", candidates), ("second-reader", second))}
    files |= {f"{name}.txt": "\n".join(map(_for_the_reader, some))
              for name, some in (("candidates", candidates), ("second-reader", second), ("unpicked", unpicked))}
    out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        _write(out / name, text)
    print(f"{len(paths)} sessions, the oldest from {_reach(paths)}; cleanupPeriodDays: {_kept_for(account)}")
    print(f"{len(prompts)} typed prompts since {since}, {len(candidates)} candidates")


def count(path: Path) -> None:
    rows = _judgements(path)
    too_long = [prompt_id for prompt_id, _, cause in rows if len(cause.split()) > LONGEST_CAUSE]
    if too_long:
        raise SystemExit(f"a cause has at most {LONGEST_CAUSE} words; longer: {', '.join(too_long)}")
    day_of = {prompt_id: day for prompt_id, day, _ in rows}
    mistyped = sorted({prompt_id for prompt_id, day, _ in rows if not _DAY.fullmatch(day) or day_of[prompt_id] != day})
    if mistyped:
        raise SystemExit(f"a prompt has one day, written 2026-12-08; look at: {', '.join(mistyped)}")
    days, prompts = defaultdict(set), defaultdict(set)
    for prompt_id, day, cause in rows:
        kind = cause if cause in ("", NO_CORRECTION) else "correction"
        for key in {cause, kind}:
            days[key].add(day)
            prompts[key].add(prompt_id)
    causes = sorted(days.keys() - {"", NO_CORRECTION, "correction"}, key=lambda c: (-len(days[c]), -len(prompts[c]), c))
    print("| Cause | Days | Corrections |\n|---|---|---|")
    for cause in causes:
        print(f"| {cause} | {len(days[cause])} | {len(prompts[cause])} |")
    print(f"\n{len({prompt_id for prompt_id, _, _ in rows})} candidates: {len(prompts['correction'])} corrections on "
          f"{len(days['correction'])} days, {len(prompts[NO_CORRECTION])} no correction, {len(prompts[''])} not judged")


def agree(first: Path, second: Path) -> None:
    def causes(path: Path) -> dict[str, set[str]]:
        found = defaultdict(set)
        for prompt_id, _, cause in _judgements(path):
            if cause:
                found[prompt_id].add(cause)
        return found

    one, two = causes(first), causes(second)
    both = one.keys() & two.keys()
    same = sum(one[i] == two[i] for i in both)
    print(f"{same} of {len(both)} the same ({100 * same // max(len(both), 1)}%)")


def _runs(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i:i + RUN]) for i in range(len(words) - RUN + 1)}


def leaks(text: Path, sources: list[Path]) -> int:
    found = _runs(text.read_text(encoding="utf-8")) & set().union(*(_runs(s.read_text(encoding="utf-8")) for s in sources))
    print(f"{len(found)} runs of {RUN} words from the prompts")
    return 1 if found else 0


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="corrections")
    modes = parser.add_subparsers(dest="mode", required=True)
    picking = modes.add_parser("pick", help="write what the reader needs into a folder outside every repository")
    picking.add_argument("account", type=Path, help="the account's config folder")
    picking.add_argument("--out", type=Path, required=True)
    picking.add_argument("--since", default=FIRST_DAY, help=f"the first day counted (default: {FIRST_DAY})")
    modes.add_parser("count", help="causes, days and counts of a file of judgements").add_argument("judgements", type=Path)
    agreeing = modes.add_parser("agree", help="how often two readers gave the same causes")
    agreeing.add_argument("first", type=Path)
    agreeing.add_argument("second", type=Path)
    leaking = modes.add_parser("leaks", help="does a text repeat eight words in a row of the prompts?")
    leaking.add_argument("text", type=Path)
    leaking.add_argument("sources", type=Path, nargs="+")
    args = parser.parse_args(argv)
    if args.mode == "leaks":
        return leaks(args.text, args.sources)
    if args.mode == "pick":
        pick(args.account.expanduser(), args.out.expanduser(), args.since)
    elif args.mode == "count":
        count(args.judgements)
    else:
        agree(args.first, args.second)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
