# 02 redact

## Behaviour
New module `erudition/redact.py`:

- `redact(text, deny_terms=()) -> Redacted(text, hits)`: replaces each match with `[REDACTED:<rule>]`; `hits` is a list of rule names (never the matched text).
- `scan(text, deny_terms=()) -> list[str]`: rule names that match; empty = clean. Used on LLM output and by the Stop check.

Rules (each a named regex, ordered most specific first):

| Rule | Catches |
|---|---|
| `private-key` | `-----BEGIN … PRIVATE KEY-----` … `END` blocks |
| `anthropic-key` | `sk-ant-…` |
| `openai-key` | `sk-` / `sk-proj-` + 20+ key chars |
| `github-token` | `ghp_ gho_ ghu_ ghs_ ghr_` + 30+, `github_pat_…` |
| `aws-key` | `AKIA`/`ASIA` + 16 uppercase alnum |
| `google-key` | `AIza` + 35 |
| `slack-token` | `xox[abprs]-…` |
| `jwt` | three base64url segments starting `eyJ` |
| `bearer` | `Bearer <20+ token chars>` |
| `url-credentials` | `scheme://user:pass@host` (the `user:pass` part) |
| `secret-assignment` | `NAME=value` / `NAME: value` / `"name": "value"` where NAME contains KEY, TOKEN, SECRET, PASSWORD, PASSWD, PWD, CREDENTIAL, AUTH (case-insensitive) and value is 8+ non-space chars; the value is redacted, the name kept |
| `email` | email addresses |
| `phone` | `+<country> …` or 10+ digit phone shapes with separators |
| `deny-term` | each `deny_terms` entry, whole word, case-insensitive |

## Non-goals
Entropy detection of unlabeled random strings (false positives on hashes and commit shas, which lines legitimately carry); names of private people (no reliable regex; the LLM prompt forbids them and the user reviews every session line).

## Data / state
Pure functions; no I/O.

## UI states
n/a (library).

## Edge cases
- A git sha, UUID, or `^id` is never redacted.
- Placeholder values (`API_KEY=your-key-here`, `<token>`, `xxx`, `${VAR}`, `os.environ[...]`) are left alone.
- `redact` is idempotent: redacting `[REDACTED:x]` again changes nothing.
- Multi-line input, CRLF.

## Fixtures
`tests/fixtures/redact/*.txt`: synthetic but shaped like real transcript content (a pasted `.env`, a tool result with a curl bearer header, a stack trace with a DB URL, a prompt with an email). Fake keys only (`sk-ant-api03-FAKE…`). Calibration spike: run the rules over this machine's real transcripts locally and inspect counts per rule plus a sample of matches by eye (nothing from them is committed) to tune false positives.

## Files
May touch: `erudition/redact.py` (new), `tests/test_redact.py` (new), `tests/fixtures/redact/` (new).
Must not touch: anything else.

## Depends on
– (deny_terms arrive as an argument; 01 supplies them at the call site)
