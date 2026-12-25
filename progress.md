# Orbit Support · progress

Orbit is a learning project for SaaS customer support. A customer should be able to understand a charge, check a policy, then request help without repeating context. Agents should see only the tickets they are authorized to manage.

## Status · 2026-12-25

1 of 6 milestones complete. This counts acceptance checks, not engineering effort. The customer portal runs locally with fictional policies and simulated ticket submission. No hosted deployment.

## Milestones

| Stage | Deliverable | Acceptance check | Status |
| --- | --- | --- | --- |
| 1 | Customer portal | Retrieve cited policy answers and create persistent tickets | Complete locally |
| 2 | Staff workflow | Reply and close tickets with live updates | Planned |
| 3 | Identity and tenancy | PostgreSQL migrations, sign-in, roles and isolation tests | Planned |
| 4 | AI quality | Versioned documents, hybrid retrieval and grounded answer evaluations | Planned |
| 5 | Billing sandbox | Authenticated invoice lookup and confirmed, idempotent refund requests | Planned |
| 6 | Release | CI, monitoring, privacy review, backups, load tests and deployment | Planned |

## Maintenance

Update this file with each change. Record validation, pending decisions and the next acceptance check. Never commit credentials, real tickets or customer data.

## Verification log · 2026-12-25

- Created this tracker before implementation. Added FastAPI, SQLite FTS5, four demo policies, optional local Ollama generation and a responsive HTML/CSS/JS portal.
- Four API tests passed with Python 3.12. Covered retrieval, unknown questions, validation, missing headers, session isolation, deletion and mocked model success and failure.
- Chromium at 390 and 1280 pixels passed refund lookup, source visibility, question transfer, ticket creation and reload persistence. No horizontal overflow. JavaScript syntax check passed.
- Live model quality is unverified. No model was installed. Keyword search may miss paraphrases. TestClient currently emits a dependency deprecation warning.
- The SQLite demo uses browser sessions only. Public hosting requires authentication, rate limits, request size limits, retention controls and tenant isolation first.

## Next work

Build a local staff workflow with ticket states, replies and an event stream. Verify a reply appears without reload in the owning session and stays invisible to a second session. Introduce authenticated roles before enabling any shared staff access. Keep billing simulated until authorization and audit tests pass.
