# Board

## v1: portability (Erudition 0.3.0, Eru v2 Phase 2)

| # | Ticket | Status | Depends on |
|---|---|---|---|
| 01 | [config](v1/tickets/01-config/prd.md) | done (local; CI matrix confirms in 07) | – |
| 02 | [session-hooks](v1/tickets/02-session-hooks/prd.md) | done (local + live Windows check; CI in 07) | 01 |
| 03 | [git-sync](v1/tickets/03-git-sync/prd.md) | done (local; live in 08, CI in 07) | 02 |
| 04 | [gate-guard-hooks](v1/tickets/04-gate-guard-hooks/prd.md) | done (local + parity vs live scripts; CI in 07) | 01 |
| 05 | [bootstrap](v1/tickets/05-bootstrap/prd.md) | done (local + live dry run; CI in 07) | 01, 04 |
| 06 | [doctor](v1/tickets/06-doctor/prd.md) | done (local + live read-only run; CI in 07) | 05 |
| 07 | [ci-release](v1/tickets/07-ci-release/prd.md) | done (7 CI jobs green; 0.3.0 on PyPI, clean install verified) | 01–06 |
| 08 | [eru-cutover](v1/tickets/08-eru-cutover/prd.md) | done (doctor all ✅ live; second-clone test passes but for public skills) | 07 |
