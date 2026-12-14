"""Tests for erudition/redact.py (v3 ticket 02).

Fake secrets are built here at run time rather than stored in fixtures, so the
repo never holds a string a secret scanner (or a push protection rule) would
flag. Fixtures carry `{{NAME}}` placeholders filled from FAKES.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from erudition.redact import redact, scan

FIXTURES = Path(__file__).parent / "fixtures" / "redact"

FAKES = {
    "ANTHROPIC": "sk-ant-api03-" + "Fa1KeFa1Ke" * 4,
    "OPENAI": "sk-proj-" + "NotAReal0Key" * 3,
    "GITHUB": "ghp_" + "Fake0Token" * 4,
    "AWS": "AKIA" + "FAKEFAKE12345678",
    "GOOGLE": "AIza" + "F" * 35,
    "SLACK": "xoxb-" + "123456789012-fakefakefake",
    "JWT": "eyJhbGciOiJIUzI1NiJ9" + ".eyJzdWIiOiIxMjM0NTY3ODkwIn0" + ".fakeSignatureFakeSig",
    "BEARER": "abcDEF123ghiJKL456mnoPQR789",
    "PASSWORD": "hunter2hunter2",
    "SECRET": "s3cr3t-v4lue-9x",
}


def _fill(text: str) -> str:
    for key, value in FAKES.items():
        text = text.replace("{{" + key + "}}", value)
    return text


@pytest.mark.parametrize("name", ["env-paste", "tool-curl", "prompt-contact"])
def test_fixture_redacts_to_golden(name):
    raw = _fill((FIXTURES / f"{name}.txt").read_text(encoding="utf-8"))
    expected = (FIXTURES / f"{name}.expected.txt").read_text(encoding="utf-8")
    out = redact(raw, deny_terms=["AcmeCorp"])
    assert out.text == expected
    for fake in FAKES.values():
        assert fake not in out.text


@pytest.mark.parametrize(
    ("rule", "positive", "near_miss"),
    [
        ("anthropic-key", FAKES["ANTHROPIC"], "sk-ant-short"),
        ("openai-key", FAKES["OPENAI"], "sk-learn is a library"),
        ("github-token", FAKES["GITHUB"], "ghp_short"),
        ("aws-key", FAKES["AWS"], "AKIA is a prefix"),
        ("google-key", FAKES["GOOGLE"], "AIza-short"),
        ("slack-token", FAKES["SLACK"], "xoxb-1"),
        ("jwt", FAKES["JWT"], "eyJ.short.x"),
        ("bearer", "Authorization: Bearer " + FAKES["BEARER"], "a bearer of bad news"),
        ("url-credentials", "https://me:pw1234@host.com/x", "https://host.com/a:b"),
        ("secret-assignment", "db_password = 'Sup3rS3cret!'", "author = 'Someone Long'"),
        ("email", "mail me@example.com now", "an @mention or a@b"),
        ("phone", "call +1 415 555 0100", "version 2026-12-05 12:30:45"),
        ("private-key", "-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----", "BEGIN PUBLIC KEY"),
    ],
)
def test_each_rule_hits_and_misses(rule, positive, near_miss):
    assert rule in scan(positive)
    assert scan(near_miss) == []


@pytest.mark.parametrize(
    "text",
    [
        "commit 0c12c9d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0",
        "session 6a889e0f-e621-4c91-9b82-0e4767110536",
        "- [[Erudition]] did a thing (auto:git) ^0c12c9d4e5f6",
        "API_KEY=<your key>",
        "TOKEN=${GITHUB_TOKEN}",
        "SECRET_KEY=os.environ['SECRET_KEY']",
        "password: changeme",
        "max_tokens = 100000000",
        "keybindings.json maps ctrl+s",
        "tokenizer: cl100k_base_encoding",
        "monkey=bananas1234",
        "auth_tokens_model = cl100k_base",
        "author_key = jane-doe-2026",
        "ticket 12 345 6789",
    ],
)
def test_benign_text_is_untouched(text):
    assert redact(text).text == text


def test_scan_names_rules_never_text():
    hits = scan(f"key {FAKES['ANTHROPIC']} and {FAKES['ANTHROPIC']} plus me@example.com")
    assert hits == ["anthropic-key", "email"]
    assert all(FAKES["ANTHROPIC"] not in h for h in hits)


def test_redact_is_idempotent():
    raw = _fill((FIXTURES / "env-paste.txt").read_text(encoding="utf-8"))
    once = redact(raw, ["AcmeCorp"]).text
    twice = redact(once, ["AcmeCorp"])
    assert twice.text == once
    assert twice.hits == []


def test_deny_terms_whole_word_case_insensitive():
    assert scan("met with acmecorp today", ["AcmeCorp"]) == ["deny-term"]
    assert scan("Acmecorporation is fine", ["AcmeCorp"]) == []
    assert scan("Project Falcon kickoff", ["Project Falcon"]) == ["deny-term"]
    assert scan("anything", []) == []


def test_crlf_and_multiline():
    raw = f"line one\r\nGITHUB_TOKEN={FAKES['GITHUB']}\r\nline three\r\n"
    assert redact(raw).text == "line one\r\nGITHUB_TOKEN=[REDACTED:github-token]\r\nline three\r\n"
