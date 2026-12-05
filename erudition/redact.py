"""Redaction for text that leaves a transcript: credentials, contact details,
and the vault's deny terms (client names).

`redact` replaces each match with `[REDACTED:<rule>]`; `scan` only names the
rules that match. Neither ever returns the matched text, so a report about a
secret can't leak it. Patterns are ordered most specific first, so a GitHub
token inside an env assignment is named `github-token`, not
`secret-assignment`.

Deliberately not here: entropy detection of unlabeled strings (commit shas
and ids are legitimate in Log lines) and people's names (no reliable regex;
the summariser prompt forbids them and every session line is reviewed).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Iterable

_MARK = "[REDACTED:{}]"


@dataclass(frozen=True)
class Redacted:
    text: str
    hits: list[str] = field(default_factory=list)


def _whole(rule: str) -> Callable[[re.Match[str]], str]:
    return lambda m: _MARK.format(rule)


# --- secret-assignment: NAME=value where NAME says it holds a secret --------

_SECRET_WORDS = {
    "key", "apikey", "token", "secret", "password", "passwd", "pwd",
    "credential", "credentials", "auth", "passphrase", "privatekey",
}
_ASSIGN_RE = re.compile(
    r"""(?P<name>["']?[A-Za-z_][A-Za-z0-9_.-]*["']?)(?P<sep>\s*[:=]\s*)(?P<q>["']?)(?P<value>[^\s"',;)}\]]{8,})"""
)
_PLACEHOLDER_RE = re.compile(
    r"""^(?:<.*>|\$\{?.*|%.*%|x{3,}.*|\*{3,}.*|\.{3}.*|your[-_].*|.*[-_]here|changeme|example.*|placeholder.*|dummy.*|none|null|true|false|undefined|\[REDACTED.*)$""",
    re.IGNORECASE,
)
_CAMEL_SPLIT_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def _is_secret_name(name: str) -> bool:
    name = name.strip("\"'")
    parts = re.split(r"[_.-]+", _CAMEL_SPLIT_RE.sub("_", name))
    words = {p.lower() for p in parts if p}
    if "author" in words or "tokens" in words:
        return False
    return bool(words & _SECRET_WORDS)


def _assignment(m: re.Match[str]) -> str | None:
    value = m.group("value")
    if not _is_secret_name(m.group("name")):
        return None
    if _PLACEHOLDER_RE.match(value) or value.isdigit():
        return None
    if value.startswith(("os.environ", "process.env", "env.", "getenv")):
        return None
    return f"{m.group('name')}{m.group('sep')}{m.group('q')}{_MARK.format('secret-assignment')}"


# --- phone: digit runs shaped like a phone number ---------------------------

_PHONE_RE = re.compile(r"(?<![\w.:/-])(\+\d[\d\s()-]{8,}\d|\(?\d{2,4}\)?[\s-]\d{3,4}[\s-]\d{3,5})(?![\w:/-]|\.\d)")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _phone(m: re.Match[str]) -> str | None:
    text = m.group(0)
    digits = sum(c.isdigit() for c in text)
    if not 10 <= digits <= 15 or _DATE_RE.search(text):
        return None
    return _MARK.format("phone")


def _url_credentials(m: re.Match[str]) -> str:
    return f"{m.group(1)}{_MARK.format('url-credentials')}@"


def _bearer(m: re.Match[str]) -> str:
    return f"{m.group(1)}{_MARK.format('bearer')}"


_RULES: list[tuple[str, re.Pattern[str], Callable[[re.Match[str]], str | None]]] = [
    (
        "private-key",
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"),
        _whole("private-key"),
    ),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"), _whole("anthropic-key")),
    ("openai-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}"), _whole("openai-key")),
    (
        "github-token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})"),
        _whole("github-token"),
    ),
    ("aws-key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), _whole("aws-key")),
    ("google-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}"), _whole("google-key")),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), _whole("slack-token")),
    (
        "jwt",
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
        _whole("jwt"),
    ),
    ("bearer", re.compile(r"(\b[Bb]earer\s+)(?!\[REDACTED)[A-Za-z0-9._~+/=-]{20,}"), _bearer),
    (
        "url-credentials",
        re.compile(r"\b([a-zA-Z][a-zA-Z0-9+.-]*://)[^/\s:@\[]+:[^/\s@]+@"),
        _url_credentials,
    ),
    ("secret-assignment", _ASSIGN_RE, _assignment),
    (
        "email",
        re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
        _whole("email"),
    ),
    ("phone", _PHONE_RE, _phone),
]


def _deny_rule(terms: Iterable[str]):
    terms = [t.strip() for t in terms if t and t.strip()]
    if not terms:
        return None
    alternation = "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))
    return ("deny-term", re.compile(rf"(?<!\w)(?:{alternation})(?!\w)", re.IGNORECASE), _whole("deny-term"))


def redact(text: str, deny_terms: Iterable[str] = ()) -> Redacted:
    """`text` with every match replaced by `[REDACTED:<rule>]`, and the rule
    name of each replacement (in order, repeats kept)."""
    hits: list[str] = []
    rules = list(_RULES)
    deny = _deny_rule(deny_terms)
    if deny:
        rules.append(deny)
    for name, pattern, replace in rules:

        def sub(m: re.Match[str], name=name, replace=replace) -> str:
            out = replace(m)
            if out is None:
                return m.group(0)
            hits.append(name)
            return out

        text = pattern.sub(sub, text)
    return Redacted(text, hits)


def scan(text: str, deny_terms: Iterable[str] = ()) -> list[str]:
    """The distinct rule names that match `text`, in rule order; empty = clean."""
    seen: list[str] = []
    for hit in redact(text, deny_terms).hits:
        if hit not in seen:
            seen.append(hit)
    return seen
