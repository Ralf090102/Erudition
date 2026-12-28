"""Tests for erudition/redact.py (v3 ticket 02).

Fake secrets are built here at run time rather than stored in fixtures, so the
repo never holds a string a secret scanner (or a push protection rule) would
flag. Fixtures carry `{{NAME}}` placeholders filled from FAKES.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from erudition.redact import redact, scan, token_in
from pace import SLOW

FIXTURES = Path(__file__).parent / "fixtures" / "redact"

FAKES = {
    "ANTHROPIC": "sk-ant-api03-" + "Fa1KeFa1Ke" * 4,
    "OPENAI": "sk-proj-" + "NotAReal0Key" * 3,
    "STRIPE": "sk_" + "live_" + "Fa4keFakeKey" * 2,
    "GITHUB": "ghp_" + "Fake0Token" * 4,
    "AWS": "AKIA" + "FAKEFAKE12345678",
    "GOOGLE": "AIza" + "F" * 35,
    "SLACK": "xoxb-" + "123456789012-fakefakefake",
    "PYPI": "pypi-" + "AgEIcHlwaS5vcmc" + "Fa1KeFa1Ke" * 6,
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
        ("stripe-key", FAKES["STRIPE"], "sk_learn_pipeline_with_many_words"),
        ("github-token", FAKES["GITHUB"], "ghp_short"),
        ("aws-key", FAKES["AWS"], "AKIA is a prefix"),
        ("google-key", FAKES["GOOGLE"], "AIza-short"),
        ("slack-token", FAKES["SLACK"], "xoxb-1"),
        ("pypi-token", FAKES["PYPI"], "pypi-AgEIcHlwaS5vcmc is how one begins"),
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


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("2password=Sup3rS3cret!", "2password=[REDACTED:secret-assignment]"),
        ("x.2.db_password=Sup3rS3cret!", "x.2.db_password=[REDACTED:secret-assignment]"),
        ("é%me@example.com", "é%[REDACTED:email]"),
        ("1.https://me:pw1234@host.com/x", "1.https://[REDACTED:url-credentials]@host.com/x"),
        ("a password=short token=Sup3rS3cret!", "a password=short token=[REDACTED:secret-assignment]"),
    ],
)
def test_a_match_may_begin_after_a_words_first_characters(text, masked):
    """A word is taken whole (v21/05), but where it can't begin a match it
    still begins at its first character that can."""
    assert redact(text).text == masked


UNBROKEN = {"hex": "a1b2c3d4", "percent": "%20ab%2F", "dotted": "ab.cd.", "tokens cut short": "eyJab-", "assigned": "ab=cd,"}
"""A piece per rule that once read a long word from each of its characters
(assignment, email, url-credentials, jwt), and one full of short words."""


@pytest.mark.parametrize("piece", UNBROKEN.values(), ids=UNBROKEN)
def test_a_megabyte_without_a_blank_takes_a_few_passes(piece):
    """And holds no secret, as long as three thousand signs tell. The time is the next test's."""
    line = piece * (3_000 // len(piece))
    assert redact(line).text == line


@pytest.mark.speed
@pytest.mark.timeout(60)
@pytest.mark.parametrize("piece", UNBROKEN.values(), ids=UNBROKEN)
def test_a_megabyte_without_a_blank_takes_no_time(within, piece):
    """The assignment rule read a word again from each of its characters:
    20 s for 60,000 hex digits (v19/04's review)."""
    line = piece * (1_000_000 // len(piece))
    assert within.passes(lambda: redact(line), SLOW).text == line


@pytest.mark.parametrize("start", ["sk_live_", "sk_test_", "rk_live_", "rk_test_", "sk_", "sk_prod_"])
@pytest.mark.parametrize("body", ["Fa4keFakeKey" * 2, "0f" * 16, "51" + "FakeKey7" * 12], ids=["24", "32 hex", "98"])
def test_a_key_after_an_underscore_is_masked(start, body):
    key = start + body
    assert redact(f"curl -u {key}: x").text == "curl -u [REDACTED:stripe-key]: x"
    assert redact(f"OLD_{key}, 'then {key}'").text == "OLD_[REDACTED:stripe-key], 'then [REDACTED:stripe-key]'"


def test_a_live_or_test_key_needs_no_digit():
    """About one in 60 random keys of 24 characters holds none."""
    assert scan("rk_" + "live_" + "FakeKeyBody" * 3) == ["stripe-key"]


@pytest.mark.parametrize("name", [
    "sk_buff_head_init_class", "sk_test_internationalization", "sk_test_2024_12_25_results", "sk_v2_pipeline_step_3_of_40",
    "sk_RunAllTheUnitTestsOf2024", "sk_live_short1key", "task_" + "0f" * 16, "disk_" + "0f" * 16, "sk_12345678901234567890",
])
def test_an_identifier_that_begins_like_a_key_is_untouched(name):
    assert redact(f"see {name}() there").text == f"see {name}() there"


KEY_SHAPE = "Fa4keFakeKey" * 2


@pytest.mark.parametrize(("text", "masked"), [
    (f"SECRET_KEY=sk_{KEY_SHAPE}_tail9", "SECRET_KEY=[REDACTED:secret-assignment]"),
    (f"api_key: 'sk_live_{KEY_SHAPE}-tail/9=='", "api_key: '[REDACTED:secret-assignment]'"),
    (f"TOKEN=rk_{KEY_SHAPE}.tail", "TOKEN=[REDACTED:secret-assignment]"),
    (f"Authorization: Bearer sk_live_{KEY_SHAPE}.tail", "Authorization: Bearer [REDACTED:bearer]"),
    (f"https://me:sk_live_{KEY_SHAPE}.tail@host.example/x", "https://[REDACTED:url-credentials]@host.example/x"),
    (f"to sk_live_{KEY_SHAPE}.tail@host.example", "to [REDACTED:email]"),
])
def test_a_key_shape_inside_a_longer_secret_is_masked_to_its_end(text, masked):
    assert redact(text).text == masked


def test_a_deny_term_that_holds_a_key_shape_is_masked_whole():
    term = f"sk_{KEY_SHAPE} of the lab"
    assert redact(f"see {term}.", [term]).text == "see [REDACTED:deny-term]."


@pytest.mark.parametrize("quote", ['"', "'"])
def test_a_secret_under_a_quoted_name_is_masked(quote):
    """JSON and a Python dict, where the name's closing quote comes before the colon."""
    shape = "{~password~: ~%s~, ~name~: ~me~}".replace("~", quote)
    assert redact(shape % FAKES["PASSWORD"]).text == shape % "[REDACTED:secret-assignment]"


@pytest.mark.parametrize(("form", "text"), [
    *((form, FAKES[name]) for name, form in {
        "ANTHROPIC": "anthropic-key", "OPENAI": "openai-key", "STRIPE": "stripe-key", "GITHUB": "github-token", "AWS": "aws-key",
        "GOOGLE": "google-key", "SLACK": "slack-token", "PYPI": "pypi-token"}.items()),
    ("private-key", "-----BEGIN OPENSSH " + "PRIVATE KEY-----"),
    *((None, text) for text in (
        FAKES["JWT"], f"Authorization: Bearer {FAKES['BEARER']}", f"password = {FAKES['PASSWORD']}", "https://me:hunter2hunter2@host/x",
        "me@example.com", "+31 20 123 4567", "sk-toggleable__label-arrow", "the AKIA prefix", "-----BEGIN CERTIFICATE-----", "0a1b2c3d4e" * 4)),
])
def test_a_token_is_told_by_its_issuers_prefix_and_by_nothing_else(form, text):
    assert token_in(f"x = '{text}' # y") == form
