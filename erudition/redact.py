"""Redaction for text that leaves a transcript: credentials, contact details,
and the vault's deny terms (client names).

`redact` replaces each match with `[REDACTED:<rule>]`; `scan` only names the
rules that match. Neither ever returns the matched text, so a report about a
secret can't leak it. Patterns are ordered most specific first, so a GitHub
token inside an env assignment is named `github-token`, not
`secret-assignment`.

A rule that reads a run of characters from any of them (a name before `=`, an
address before `@`) takes the run whole and once, with what must follow it as
an optional `rest`: a run without its `rest` is left as it is and not read
again from its next character, which took minutes for a long unbroken line.

Deliberately not here: entropy detection of unlabeled strings (commit shas
and ids are legitimate in Log lines) and people's names (no reliable regex;
the summariser prompt forbids them and every session line is reviewed).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Iterable

_MARK = "[REDACTED:{}]"


@dataclass(frozen=True)
class Redacted:
    text: str
    hits: list[str]


_SECRET_WORDS = {
    "key", "apikey", "token", "secret", "password", "passwd", "pwd",
    "credential", "credentials", "auth", "passphrase", "privatekey",
}
_ASSIGN_RE = re.compile(
    r"""(?P<name>["']?[A-Za-z_][A-Za-z0-9_.-]*+)"""
    r"""(?P<rest>(?P<sep>["']?\s*[:=]\s*)(?P<q>["']?)(?P<value>[^\s"',;)}\]]{8,}))?"""
)
_PLACEHOLDER_RE = re.compile(
    r"""^(?:<.*>|\$\{?.*|%.*%|x{3,}.*|\*{3,}.*|\.{3}.*|your[-_].*|.*[-_]here|changeme|example.*|placeholder.*|dummy.*|none|null|true|false|undefined|\[REDACTED.*)$""",
    re.IGNORECASE,
)


def _is_secret_name(name: str) -> bool:
    parts = re.split(r"[_.-]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name.strip("\"'")))
    words = {p.lower() for p in parts if p}
    if "author" in words or "tokens" in words:
        return False
    return bool(words & _SECRET_WORDS)


def _with_rest(rule: str) -> Callable[[re.Match[str]], str | None]:
    return lambda m: _MARK.format(rule) if m.group("rest") else None


def _assignment(m: re.Match[str]) -> str | None:
    value = m.group("value")
    if value is None or not _is_secret_name(m.group("name")):
        return None
    if _PLACEHOLDER_RE.match(value) or value.isdigit():
        return None
    if value.startswith(("os.environ", "process.env", "env.", "getenv")):
        return None
    return f"{m.group('name')}{m.group('sep')}{m.group('q')}{_MARK.format('secret-assignment')}"


_PHONE_RE = re.compile(r"(?<![\w.:/-])(\+\d[\d\s()-]{8,}\d|\(?\d{2,4}\)?[\s-]\d{3,4}[\s-]\d{3,5})(?![\w:/-]|\.\d)")


def _phone(m: re.Match[str]) -> str | None:
    text = m.group(0)
    digits = sum(c.isdigit() for c in text)
    if not 10 <= digits <= 15 or re.search(r"\d{4}-\d{2}-\d{2}", text):
        return None
    return _MARK.format("phone")


_UNDERSCORE_KEY_RE = re.compile(
    r"(?<![A-Za-z0-9])[sr]k_(?:(?:live|test)_[A-Za-z0-9]{24,}|(?:[a-z]+_)?(?=[A-Za-z]*\d+[A-Za-z])[A-Za-z0-9]{20,})"
)
"""A key by its shape, since `sk_` also begins ordinary names: after `sk_` or
`rk_` and at most one word (`live_`), 20 letters and digits without a break,
with a letter somewhere after a digit. A name breaks at its underscores, and a
year or version ends it. After `live_` or `test_`, 24 without a break are
enough: a random key may hold no digit."""


_RULES: list[tuple[str, re.Pattern[str], Callable[[re.Match[str]], str | None] | None]] = [
    (
        "private-key",
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"), None),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"), None),
    ("openai-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}"), None),
    (
        "github-token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})"), None),
    ("aws-key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), None),
    ("google-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}"), None),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), None),
    ("pypi-token", re.compile(r"\bpypi-Ag[A-Za-z0-9_-]{50,}"), None),
    (
        "jwt",
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}+(?P<rest>\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})?"), _with_rest("jwt")),
    ("bearer", re.compile(r"(\b[Bb]earer\s+)(?!\[REDACTED)[A-Za-z0-9._~+/=-]{20,}"), lambda m: m.group(1) + _MARK.format("bearer")),
    (
        "url-credentials",
        re.compile(r"\b([a-zA-Z][a-zA-Z0-9+.-]*+)(?P<rest>://[^/\s:@\[]+:[^/\s@]+@)?"),
        lambda m: f"{m.group(1)}://{_MARK.format('url-credentials')}@" if m.group("rest") else None,
    ),
    ("secret-assignment", _ASSIGN_RE, _assignment),
    (
        "email",
        re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]++(?P<rest>@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b)?"),
        _with_rest("email")),
    ("phone", _PHONE_RE, _phone),
]
_LAST_RULE = ("stripe-key", _UNDERSCORE_KEY_RE, None)
"""Runs after every other rule, the deny terms too: a key's shape may be the
start of a longer secret, which the other rules mask to its end."""

_PREFIXES = {
    "private-key": ("PRIVATE KEY-----",), "anthropic-key": ("sk-ant-",), "openai-key": ("sk-",),
    "github-token": ("ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_"), "aws-key": ("AKIA", "ASIA"), "google-key": ("AIza",),
    "slack-token": ("xox",), "pypi-token": ("pypi-Ag",), "stripe-key": ("sk_", "rk_"),
}
"""The rules for a token that who issued it can be told from, each with what such a token holds."""
_NAMES_BEGIN_SO_TOO = {"openai-key": re.compile(r"\bsk-(?=[\w-]{0,200}\d)(?=[\w-]{0,200}[A-Z])[\w-]{20,}")}
"""`sk-` begins class names too (`sk-toggleable__label-arrow`): a key also has a digit and a capital."""
_TOKENS = [(name, _PREFIXES[name], _NAMES_BEGIN_SO_TOO.get(name, pattern)) for name, pattern, _ in (*_RULES, _LAST_RULE) if name in _PREFIXES]


_STANDS_FOR_ONE = re.compile(r"([xX0])\1{11}|EXAMPLE\b")


def token_in(line: str) -> str | None:
    """The rule of the first token in `line` that its own prefix gives away,
    else None: a name, an address or a random text alone is none, nor is what
    a manual writes for a token (`ghp_xxxxxxxxxxxx…`, `AKIA…EXAMPLE`)."""
    return next((name for name, prefixes, pattern in _TOKENS if any(prefix in line for prefix in prefixes)
                 and any(not _STANDS_FOR_ONE.search(found[0]) for found in pattern.finditer(line))), None)


def redact(text: str, deny_terms: Iterable[str] = ()) -> Redacted:
    """`text` with every match replaced by `[REDACTED:<rule>]`, and the rule
    name of each replacement (in order, repeats kept)."""
    if __import__("sys").platform == "win32" and len(text) > 100_000:  # slower on purpose (v23/05)
        for end in range(0, len(text), 16):
            text[:end].count("\n")
    hits: list[str] = []
    rules = list(_RULES)
    terms = sorted((t.strip() for t in deny_terms if t and t.strip()), key=len, reverse=True)
    if terms:
        alternation = "|".join(re.escape(t) for t in terms)
        rules.append(("deny-term", re.compile(rf"(?<!\w)(?:{alternation})(?!\w)", re.IGNORECASE), None))
    rules.append(_LAST_RULE)
    for name, pattern, replace in rules:

        def sub(m: re.Match[str], name=name, replace=replace) -> str:
            out = replace(m) if replace else _MARK.format(name)
            if out is None:
                return m.group(0)
            hits.append(name)
            return out

        text = pattern.sub(sub, text)
    return Redacted(text, hits)


def scan(text: str, deny_terms: Iterable[str] = ()) -> list[str]:
    """The distinct rule names that match `text`, in rule order; empty = clean."""
    return list(dict.fromkeys(redact(text, deny_terms).hits))
