# Orbit Support

A local support portal for fictional SaaS workspaces. Customers search four example policies, inspect sources and open tickets. Staff can reply and close tickets within their own workspace. See [progress.md](progress.md) for verification and remaining work.

## Start a local workspace

Use Python 3.12 with SQLite FTS5 and a maintained PostgreSQL 16 release. Create an empty database owned by an ordinary login role with schema creation privileges. The application rejects PostgreSQL superusers and roles with BYPASSRLS. Use a dedicated local database. Keep credentials outside the repository.

From the project root in Bash, enter your PostgreSQL connection URI when prompted. Use the same DATABASE_URL for the CLI and web server.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
read -rsp "PostgreSQL URI: " DATABASE_URL
export DATABASE_URL
python manage.py migrate
python manage.py add customer acme jane
python manage.py add staff acme sam
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 3
```

Each add command prompts for a separate password of 12–128 characters. Workspace and account names must be 2–48 lowercase letters, digits, hyphens or underscores and start with a letter or digit. The CLI creates a workspace on first use. Only trusted operators with database access should run it. Re-running migrate skips applied files.

1. Open [Orbit](http://127.0.0.1:8000/) and sign in as jane in acme. Ask “Can I get a refund after renewal?”, inspect the source and use the question in a ticket.
2. In another browser profile, sign in as sam in acme. Open the ticket and send a reply. The customer should see the response without reloading.
3. Close the ticket to prevent further replies. Customers can permanently delete their own tickets and replies with **Clear tickets**. Signing out revokes the current session and clears open portal tabs in that browser profile.

## Data model and boundaries

PostgreSQL persists tenants, accounts, sessions, tickets and replies. Passwords use Argon2id. An opaque HttpOnly, SameSite Strict cookie identifies an eight-hour server session. HTTPS enables the Secure flag. Login rotates the current session. Authentication and authorization use the account record on the server. The login form accepts no role.

Ticket queries use explicit workspace filters plus forced PostgreSQL row-level security on tickets and replies. Transaction-local settings carry the authenticated scope through the pool. Customers access their own records. Staff can access every ticket in their workspace. The application is trusted to set the correct context. Restrict direct database access to trusted operators.

Customer and staff views use server-sent events. Each connection checks its session and a scoped revision once per second. Ticket changes advance the owner and workspace revisions in the same transaction. Reconnection fetches a fresh snapshot. Events carry no ticket content. Close browser tabs before stopping the server.

This is a loopback demo. Use synthetic data only. The per-process login throttle, per-stream polling and full queue refreshes need further work before public deployment. Account recovery, retention, billing and hosted infrastructure are pending.

## Upgrade from the SQLite demo

The old shared staff password and anonymous cookie no longer grant access. The server never imports old tickets automatically. Stop the old server and back up the SQLite database. Provision the destination customer and independently verify which legacy owner hash belongs to that person before running

```bash
python manage.py import-owner /path/to/orbit.db VERIFIED_OWNER_HASH acme jane
```

Use the exact owner value from the legacy tickets table. Skip unverified mappings. This command opens the source read-only, imports only that owner's tickets and replies and preserves timestamps and status. Duplicate ticket IDs abort the transaction. The original database remains intact.

## Policy answers

The four shared fictional policies use an in-memory SQLite FTS5 index per question. PostgreSQL stores all persistent application data. Unmatched questions return a no-match response. By default the assistant shows retrieved excerpts.

For generated drafts, start [Ollama](https://docs.ollama.com/) locally and set ORBIT_MODEL to an installed model tag before starting Uvicorn. The server sends the question and matched policies to port 11434. It does not send stored tickets. Check drafts against the displayed sources. If generation fails, the portal shows excerpts.

## Verification

Run as a non-root user on Linux with Python 3.12. The tests use disposable PostgreSQL clusters from pgserver, a random local password and an unprivileged application role. No development database is required.

```bash
python -m pip install -r requirements-dev.txt
python -m unittest -v
ruff check .
python -m playwright install chromium
python check_live.py
```

Set CHROMIUM_PATH to use an existing Chromium executable. The browser check exercises four independent profiles across two workspaces, a second tab for sign-out and mobile and desktop viewports.
