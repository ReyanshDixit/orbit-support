# Orbit Support · progress

Orbit is a learning project for SaaS customer support. A customer should be able to understand a charge, check a policy, then request help without repeating context. Agents should see only the tickets they are authorized to manage.

## Status · 2026-12-25

2 of 6 milestones complete. This counts acceptance checks, not engineering effort. The customer portal runs locally with fictional policies and simulated ticket submission. No hosted deployment.

## Milestones

| Stage | Deliverable | Acceptance check | Status |
| --- | --- | --- | --- |
| 1 | Customer portal | Retrieve cited policy answers and create persistent tickets | Complete locally |
| 2 | Staff workflow | Reply and close tickets with live updates | Complete locally |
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

## Phase 2 · 2026-12-25

- Added the password-protected local staff inbox at /staff/ with queue filters, reply history, draft preservation across selection changes and confirmed closure. Existing tickets migrate to open. Replies change the state to answered. Closed tickets reject new replies.
- Customer and staff views receive server-sent refresh signals after database commits. Customer reads remain scoped to the browser cookie. The staff account covers one local demo database.
- Seven unittest checks passed including legacy migration, access controls, ordered replies, closure conflicts, deletion and isolation. The optional Chromium check passed at 390 and 1280 pixels across three browser contexts. It verifies owner updates without navigation and checks that another customer receives no ticket refresh.
- Fixed the filtered queue losing access to the active conversation after a reply. The inbox now follows it into Answered.
- Limits include single-worker delivery, full queue refreshes and one local operator. UI drafts are in memory only. No public deployment or live model evaluation.

## Next work

Phase 3 introduces PostgreSQL migrations, customer sign-in, tenant-scoped staff roles and authenticated event subscriptions. Verify cross-tenant reads, mutations and notifications are denied before enabling shared access.
