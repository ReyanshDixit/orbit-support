<h1 align="center">AI Fieldbook</h1>

<p align="center">
  Lessons, reviewed projects, and a grounded assistant for college workspaces.
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.141-009688?logo=fastapi&logoColor=white" />
  <img alt="Pydantic" src="https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white" />
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white" />
  <img alt="Next.js" src="https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white" />
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white" />
  <img alt="Tailwind CSS" src="https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?logo=tailwindcss&logoColor=white" />
  <img alt="Playwright" src="https://img.shields.io/badge/Playwright-E2E-2EAD33?logo=playwright&logoColor=white" />
</p>

<p align="center">
  <img alt="Search-first home page on desktop" src="docs/screenshots/home-desktop.png" width="860" />
</p>

AI Fieldbook keeps a public lesson, a reviewed project, and private workspace support in one place. Anyone can read a published guide. A student signs in to save a lesson, rate a project, ask the assistant, or open a ticket. Reviewers publish or withdraw guides. Moderators handle reports. Support agents answer tickets for one college workspace.

The Phase 3 security core remains in place: PostgreSQL 16 with forced row-level security, a non-superuser application role, Argon2id password hashes, rotating HttpOnly sessions, transactional tickets and replies, and server-sent events. See [progress.md](progress.md) for the verification log.

<h2 align="center">Screenshots</h2>

<p align="center">
  <img alt="Home page on a phone" src="docs/screenshots/home-mobile.png" width="320" />
  <img alt="Lesson reader on desktop" src="docs/screenshots/lesson-desktop.png" width="520" />
</p>

<p align="center">
  <img alt="Project detail on desktop" src="docs/screenshots/project-desktop.png" width="520" />
  <img alt="Project detail on a phone" src="docs/screenshots/project-mobile.png" width="320" />
</p>

<p align="center">
  <img alt="Support inbox with live updates" src="docs/screenshots/staff-desktop.png" width="860" />
</p>

<h2 align="center">What the vertical slice includes</h2>

- Search-first home page with the published lesson **How a language model works** and the linked **First chatbot** project.
- Project pages that show skills, memory, estimated time, average score, vote count, license, commit, and last review date.
- Grounded assistant answers with verified source links, explicit abstention, and an editable ticket draft before send.
- Two college workspaces, `northridge` and `lakeside`, each with a student named `asha`, plus reviewer, moderator, and support agent accounts.
- Idempotent ticket creation, live SSE updates, solve and reopen, and two-tab sign-out.

<h2 align="center">Architecture</h2>

The browser talks to Next.js. Next.js proxies `/api/*` to FastAPI using `BACKEND_URL`. FastAPI checks the session, sets transaction-local workspace scope, and lets PostgreSQL enforce row visibility. Public catalog reads run as a visitor. Private ticket reads require the owning student or a staff member in the same workspace.

```
Browser  →  Next.js (Figtree, DM Sans, light/dark)
                ↓  /api proxy
            FastAPI + Pydantic v2
                ↓
            PostgreSQL 16  ·  forced RLS  ·  tsvector chunks
                ↓
            Multi-provider OpenAI-compatible router
```

Published lessons and approved projects are indexed into `knowledge_chunks`. Search and the assistant only see approved rows. Withdrawing a guide clears its published pointer and unapproves its chunks in the same request, so search drops it immediately.

<h2 align="center">Multi-provider routing</h2>

The router speaks the OpenAI chat-completions API. Configure any combination of providers. Missing keys are skipped. If every reachable model fails, the assistant returns verified excerpts.

| Provider | Base URL | Credential | Example models | Privacy |
| --- | --- | --- | --- | --- |
| NVIDIA NIM | `https://integrate.api.nvidia.com/v1` | `NVIDIA_API_KEY` | `NVIDIA_MODEL` | Treated as ZDR unless a free or contributor tag is set |
| Mistral | `https://api.mistral.ai/v1` | `MISTRAL_API_KEY` | `mistral-small-latest` | ZDR |
| OpenRouter | `https://openrouter.ai/api/v1` | `OPENROUTER_API_KEY` | `meta/muse-ember-1.1`, `recursive/flint-v1.1:free` | `:free` and Flint tags are contributor/training routes |
| Vercel AI Gateway | `https://ai-gateway.vercel.sh/v1` | `AI_GATEWAY_API_KEY` | `meta/muse-ember-1.1`, `stealth/glyph-cluster`, `reflection/beam-contributor` | Glyph Cluster and Beam Contributor are `allows_training=True`, `zdr=False` |
| OpenAI | `https://api.openai.com/v1` | `OPENAI_API_KEY` | `gpt-4o-mini` | ZDR |
| Ollama | `OLLAMA_BASE_URL` or `http://127.0.0.1:11434` | optional | `ORBIT_MODEL` | Local, treated as ZDR |
| Custom | `CUSTOM_AI_BASE_URL` | `CUSTOM_AI_API_KEY` | `CUSTOM_AI_MODEL` | `CUSTOM_AI_ZDR=false` marks a training route |

**Privacy rule.** Public lesson and guide questions may use any configured model, including free, stealth, and contributor routes. Questions that involve tickets, accounts, passwords, or other private workspace details may use only ZDR models with `allows_training=False`. If no ZDR model is available, Fieldbook does not send that private prompt onward. It falls back to verified excerpts or the live ticket tool.

Set `AI_PROVIDER_ORDER` to control fallback order. Each workspace has `ai_request_limit` so a busy class cannot spend without bound.

<h2 align="center">Local setup</h2>

Use Python 3.12, Node 22, and PostgreSQL 16. Create an empty database owned by an ordinary login role with schema creation rights. The application refuses superusers and roles with `BYPASSRLS`. Keep credentials outside the repository.

```bash
python3 -m pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..
read -rsp "PostgreSQL URI: " DATABASE_URL
export DATABASE_URL
export FIELDBOOK_DEMO_PASSWORD
python manage.py migrate
python manage.py seed
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 3
```

In a second terminal:

```bash
cd frontend
BACKEND_URL=http://127.0.0.1:8000 npm start
```

Open [AI Fieldbook](http://127.0.0.1:3000/). Sign in with workspace `northridge`, username `asha`, and the demo password from `FIELDBOOK_DEMO_PASSWORD`. Ask “Can I run this chatbot without a graphics card?”, inspect the source, then open a ticket. In another browser profile, sign in as `agent` in `northridge` and reply. The student should see the reply without reloading.

Optional model settings:

```bash
export NVIDIA_API_KEY=...
export MISTRAL_API_KEY=...
export OPENROUTER_API_KEY=...
export AI_GATEWAY_API_KEY=...
export OPENAI_API_KEY=...
export ORBIT_MODEL=llama3.2
```

`manage.py add` still provisions accounts. `customer` maps to `student` and `staff` maps to `support_agent`.

<h2 align="center">Verification</h2>

Tests start a disposable PostgreSQL 16 cluster, create an unprivileged role, and apply migrations twice.

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m unittest -v
ruff check .
cd frontend && npm run typecheck && npm run build && cd ..
python3 check_live.py
```

`check_live.py` runs Playwright at 390px and 1280px. It covers student and agent live SSE updates, workspace isolation, and two-tab sign-out, then writes screenshots under `docs/screenshots/`. Set `CHROMIUM_PATH` to use an existing Chromium or Chrome binary.

<h2 align="center">Data boundaries</h2>

Passwords use Argon2id. The session cookie is HttpOnly and SameSite Strict, expires after eight hours, and rotates on login. Ticket queries combine workspace filters with forced RLS. Customers from Phase 3 map to students. Staff map to support agents. Ratings are unique per student and project and upsert on change. Ticket retries reuse `idempotency_key` for that account. Reports go to moderators. Setup questions go to support.

This remains a local demo. Use synthetic data only. Hosted file scanning, private object storage, background embedding workers, and production observability are later phases.
