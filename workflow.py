import asyncio
import os
import secrets
from collections import defaultdict

from anyio import from_thread
from fastapi import Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

basic = HTTPBasic(auto_error=False)
listeners = defaultdict(set)


def require_staff(credentials: HTTPBasicCredentials | None = Depends(basic)):
    password = os.getenv("ORBIT_STAFF_PASSWORD", "")
    if len(password) < 16:
        raise HTTPException(503, "Set ORBIT_STAFF_PASSWORD to at least 16 characters")
    if not credentials or credentials.username != "staff" or not secrets.compare_digest(
        credentials.password.encode(), password.encode()
    ):
        raise HTTPException(401, "Staff credentials required", headers={"WWW-Authenticate": 'Basic realm="Orbit local staff"'})


def migrate(db):
    if "status" not in {row["name"] for row in db.execute("PRAGMA table_info(tickets)")}:
        db.execute("ALTER TABLE tickets ADD COLUMN status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','answered','closed'))")
    db.execute("""
        CREATE TABLE IF NOT EXISTS replies(
            id INTEGER PRIMARY KEY,
            ticket TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS by_ticket ON replies(ticket, id)")


def snapshot(db, account=None):
    query = """
        SELECT t.id,t.created,t.body,t.status,r.id AS reply_id,
               r.created AS replied,r.body AS reply
        FROM tickets t LEFT JOIN replies r ON r.ticket=t.id
        WHERE (? IS NULL OR t.owner=?)
        ORDER BY t.rowid DESC,r.id
    """
    items = {}
    for row in db.execute(query, (account, account)):
        if row["id"] not in items:
            items[row["id"]] = {k: row[k] for k in ("id", "created", "body", "status")}
            items[row["id"]]["replies"] = []
        if row["reply_id"] is not None:
            items[row["id"]]["replies"].append({"body": row["reply"], "created": row["replied"]})
    return list(items.values())


def change(db, ticket, reply=None):
    db.execute("BEGIN IMMEDIATE")
    row = db.execute("SELECT owner,status FROM tickets WHERE id=?", (ticket,)).fetchone()
    if not row:
        raise HTTPException(404, "Ticket not found")
    if row["status"] == "closed":
        raise HTTPException(409, "Ticket already closed")
    if reply is not None:
        db.execute("INSERT INTO replies(ticket,body) VALUES (?,?)", (ticket, reply))
    status = "answered" if reply is not None else "closed"
    db.execute("UPDATE tickets SET status=? WHERE id=?", (status, ticket))
    return row["owner"], status


def notify(account):
    def signal():
        for channel in (account, "staff"):
            for event in listeners.get(channel, ()):
                event.set()

    from_thread.run_sync(signal)


def events(channel):
    async def stream():
        event = asyncio.Event()
        listeners[channel].add(event)
        try:
            yield "retry: 2000\ndata: refresh\n\n"
            while True:
                try:
                    await asyncio.wait_for(event.wait(), 15)
                except TimeoutError:
                    yield ": keepalive\n\n"
                else:
                    event.clear()
                    yield "data: refresh\n\n"
        finally:
            listeners[channel].discard(event)
            if not listeners[channel]:
                del listeners[channel]

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})
