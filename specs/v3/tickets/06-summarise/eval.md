# 06 eval

- [ ] Fake summarizer returning JSON (bare and fenced) → Summary by llm, limits applied.
- [ ] Non-zero exit, timeout, garbage, missing exe → fallback with title, else first prompt.
- [ ] Reply containing a fake key or a deny term → SummaryRefused.
- [ ] Child env has `ERU_AUTOMATION=1`; cwd is a temp dir (fake script asserts both).
- [ ] Live spike: one real `claude -p --model haiku` call on a real redacted record gives a sensible line (noted under Amendments).

**Done when** the tests pass and the live spike is noted.
