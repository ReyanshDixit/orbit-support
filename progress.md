# AI Fieldbook · progress

AI Fieldbook is the redesigned learning and support platform that grew out of Orbit Support. A student should find a public lesson, try a reviewed project, ask a grounded question, and reach a workspace support agent without repeating context. Staff should see only the records their role and college allow.

## Status · 2026-12-26

Phase 0 and Phase 1 of the Fieldbook specification are implemented as a local vertical slice. The Phase 3 identity, tenancy, and live-ticket foundation is retained and extended. No hosted deployment.

## Milestones

| Stage | Deliverable | Acceptance check | Status |
| --- | --- | --- | --- |
| Orbit 1–3 | Portal, staff workflow, PostgreSQL identity and RLS | Existing isolation and session checks | Complete, migrated |
| Fieldbook 0 | Schema, roles, public catalog, Next.js shell | Published lesson and project visible without sign-in | Complete locally |
| Fieldbook 1 | Review, ratings, reports, RAG assistant, tickets | Asha can learn, ask, open a ticket, and receive a live reply | Complete locally |
| Later | Embeddings workers, file scanning, staging, load tests | Hybrid retrieval evals and production controls | Planned |

## Architectural decisions

- Kept PostgreSQL 16, forced RLS, Argon2id, rotating HttpOnly sessions, transactional ticket writes, and SSE revision checks from Phase 3.
- Migrated `tenants` to `workspaces` and mapped `customer` → `student`, `staff` → `support_agent`. Added `reviewer` and `moderator`.
- Public lessons and approved projects are readable by visitors. Tickets, ratings, reports, and saved lessons stay workspace-scoped.
- Keyword retrieval uses PostgreSQL `tsvector`. `pgvector` is enabled only when the extension exists.
- The assistant treats retrieved passages as untrusted reference text, verifies cited source paths against approved chunks, and abstains with “I could not verify that for this version.”
- Free, stealth, and contributor models are tagged `allows_training=True` and `zdr=False`. Private ticket or account prompts cannot use those routes.
- Next.js proxies `/api/*` at runtime so local ports stay flexible. FastAPI remains the authority for auth, validation, and data.

## Verification log · 2026-12-26

- Added migration `003_fieldbook.sql` for workspaces, expanded roles, versioned lessons, projects, reviews, ratings, reports, saved lessons, knowledge chunks, and replacement RLS policies.
- Seeded Northridge and Lakeside, each with `asha`, `reviewer`, `agent`, and `moderator`. Published “How a language model works” and the approved “First chatbot” project. Stored a withdrawn lab note that search must hide.
- `python3 -m unittest -v` passed 19 tests on disposable PostgreSQL with a non-superuser role. Coverage includes session rotation and expiry, two colleges with a student named Asha, rating upsert uniqueness, rejection of a score of 8, idempotent ticket retries, withdrawn-guide exclusion, ZDR routing, provider fallback, untrusted passage wrapping, ticket tools, and report isolation from the support queue.
- `ruff check .` passed.
- `frontend` TypeScript check and `next build` passed.
- `python3 check_live.py` passed Playwright flows at 390px and 1280px: student ticket creation, agent live receipt, reply visible without reload, no leak to the other college, and two-tab sign-out. Screenshots are in `docs/screenshots/`.
- Live calls to NVIDIA, Mistral, OpenRouter, Vercel AI Gateway, and OpenAI were not executed in this environment because no provider keys were present. Router selection, fallback, and privacy filters were verified with mocked HTTP.

## Remaining limits

- Retrieval is keyword-first. Semantic ranking needs `pgvector` plus an embedding model.
- Indexing runs in the request that publishes a guide. Redis and Celery workers are not in this slice.
- GitHub license lookup is implemented and mockable, but the seeded project uses a fixture commit and MIT license.
- Login throttling is still per process. SSE still polls session and revision once per second.
- ClamAV, private object storage, OpenTelemetry, staging, and k6 load tests remain later work.

## Next work

Phase 2 should add background indexing, optional embedding search, evaluation questions with known passages, and a staging checklist. Keep withdrawn guides out of answers, keep private prompts off contributor routes, and repeat Asha’s ticket journey after each retrieval change.
