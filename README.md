# Orbit Support

A local customer support portal for a fictional SaaS subscription. Ask about a refund, inspect the policy, then carry the question into a persistent ticket. See [progress.md](progress.md) for the roadmap and verification log.

## Run locally

Use Python 3.12 with SQLite FTS5. From the repository root on Linux or macOS run

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 3
```

Open [the portal](http://127.0.0.1:8000). Ask “Can I get a refund after renewal?”, expand the source, choose **Use question in ticket**, then **Save ticket**. Reload to verify persistence. Open an isolated browser profile to see an empty ticket list.

## How answers work

FastAPI indexes four example policies at startup. SQLite FTS5 searches curated English keywords with stemming and ranks matches. Unmatched questions get a no-match response. Without a model the portal displays the retrieved text directly.

For generated drafts, start a local [Ollama](https://docs.ollama.com/) server with a downloaded chat model. Replace MODEL_NAME with the installed model tag and start the application with

```sh
ORBIT_MODEL=MODEL_NAME python -m uvicorn app:app --host 127.0.0.1 --timeout-graceful-shutdown 3
```

The server sends the question and matched policy text to the local chat endpoint on port 11434. It never sends stored tickets. Check drafts against the expandable sources. The model has no tools or billing access. If the model fails, the portal displays excerpts.

## Data boundaries

Use fictional data only. Keep this demo on loopback. An opaque 30-day browser cookie acts as a ticket access key. Anyone with that cookie can read or clear those tickets. Losing it removes browser access but leaves rows on disk. **Clear tickets** deletes the current session's rows. To reset all demo data, stop the server and remove the local orbit.db file or the file configured by ORBIT_DB.

The local staff account can read every ticket. Individual accounts, automated retention and payment processing are pending. Tickets stay on this machine.

## Local staff inbox

The staff endpoints return HTTP 503 until you configure a password of at least 16 ASCII characters. Use a unique random password for this local demo. In Bash, with the virtual environment active, start a single server using

```bash
read -rsp "Local staff password: " ORBIT_STAFF_PASSWORD
export ORBIT_STAFF_PASSWORD
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 3
unset ORBIT_STAFF_PASSWORD
```

1. Open [the customer portal](http://127.0.0.1:8000/) and save a fictional ticket.
2. Open [the staff inbox](http://127.0.0.1:8000/staff/) in a separate browser profile. Use username **staff** and the password you chose. Close the profile after use to clear cached HTTP Basic credentials.
3. Select the ticket and send a reply. The customer sees the reply and the answered status without reloading. Closing a ticket permanently disables replies. Clearing tickets on the customer side deletes their reply history too.

The database adds the open state to existing tickets at startup. One local operator has access to the entire demo database. HTTP Basic over plain HTTP is for loopback testing only. Do not expose this server to a network.

Server-sent events signal changes after commit. The browser fetches the current queue on connect, reconnect and each signal. Signals contain no ticket data. The in-memory event registry requires a single worker. Close browser tabs before shutdown to let streams disconnect. Large queues, multiple workers and shared staff accounts are outside this demo's scope.

### Browser verification

With the virtual environment active, run the following from the project root. The check uses a temporary database, a random local staff password and three separate browser contexts.

```sh
python -m pip install playwright
python -m playwright install chromium
python check_live.py
```

Set CHROMIUM_PATH to use an existing Chromium executable.
