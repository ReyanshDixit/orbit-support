# Orbit Support

A local customer support portal for a fictional SaaS subscription. Ask about a refund, inspect the policy, then carry the question into a persistent ticket. See [progress.md](progress.md) for the roadmap and verification log.

## Run locally

Use Python 3.12 with SQLite FTS5. From the repository root on Linux or macOS run

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open [the portal](http://127.0.0.1:8000). Ask “Can I get a refund after renewal?”, expand the source, choose **Use question in ticket**, then **Save ticket**. Reload to verify persistence. Open an isolated browser profile to see an empty ticket list.

## How answers work

FastAPI indexes four example policies at startup. SQLite FTS5 searches curated English keywords with stemming and ranks matches. Unmatched questions get a no-match response. Without a model the portal displays the retrieved text directly.

For generated drafts, start a local [Ollama](https://docs.ollama.com/) server with a downloaded chat model. Replace MODEL_NAME with the installed model tag and start the application with

```sh
ORBIT_MODEL=MODEL_NAME python -m uvicorn app:app --host 127.0.0.1
```

The server sends the question and matched policy text to the local chat endpoint on port 11434. It never sends stored tickets. Check drafts against the expandable sources. The model has no tools or billing access. If the model fails, the portal displays excerpts.

## Data boundaries

Use fictional data only. Keep this demo on loopback. An opaque 30-day browser cookie acts as a ticket access key. Anyone with that cookie can read or clear those tickets. Losing it removes browser access but leaves rows on disk. **Clear tickets** deletes the current session's rows. To reset all demo data, stop the server and remove the local orbit.db file or the file configured by ORBIT_DB.

No staff inbox, user accounts, automated retention or payment processing is active. Tickets stay on this machine.
