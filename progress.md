# Orbit Support · progress

Orbit is a learning project for SaaS customer support. A customer should be able to understand a charge, check a policy, then request help without repeating context. Agents should see only the tickets they are authorized to manage.

## Status · 2026-12-25

3 of 6 milestones complete. This counts acceptance checks, not engineering effort. The customer portal runs locally with fictional policies and simulated ticket submission. No hosted deployment.

## Milestones

| Stage | Deliverable | Acceptance check | Status |
| --- | --- | --- | --- |
| 1 | Customer portal | Retrieve cited policy answers and create persistent tickets | Complete locally |
| 2 | Staff workflow | Reply and close tickets with live updates | Complete locally |
| 3 | Identity and tenancy | PostgreSQL migrations, sign-in, roles and isolation tests | Complete locally |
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

## Phase 3 · 2026-12-25

- Replaced anonymous customer sessions and the shared staff password with individually provisioned workspace accounts, Argon2id, rotating eight-hour sessions and role-based routing. Added login and sign-out across tabs.
- Added two ordered PostgreSQL migrations, connection pooling, tenant-aware foreign keys, forced row-level security for tickets and replies and an explicit read-only SQLite import by verified owner. No existing customer database was migrated. Only the policy index still uses ephemeral SQLite.
- Replaced in-process notification routing with transactionally updated customer and workspace revisions. Streams check session validity and scope each second. This supersedes the Phase 2 single-worker registry.
- Nine tests passed on temporary PostgreSQL 16.2 with a non-superuser application role. Migrations ran twice. Checks include session rotation, expiry, logout, validation, import, policy lookup, mocked model fallback, reply ordering, deletion, cross-tenant reads and writes and direct database policy enforcement.
- Chromium passed at 390 and 1280 pixels. Verified live delivery and closure, no refresh for another customer or unrelated workspace staff, and two-tab logout. Ruff and JavaScript syntax checks passed.
- Local demo only. Account provisioning requires operator access. Per-stream polling, full snapshots and per-process throttling remain scaling limits. No hosted service or live model evaluation.

## Next work

Phase 4 adds versioned knowledge sources, hybrid retrieval and an evaluation dataset. Check source accuracy, abstention on unknown questions and workspace isolation before allowing private knowledge documents.
