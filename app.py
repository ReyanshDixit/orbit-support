import hashlib
import os
import re
import secrets
import sqlite3
from contextlib import asynccontextmanager, closing
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware
from typing import Annotated

from workflow import change, events, migrate, notify, require_staff, snapshot

WEB = Path(__file__).parent / "web"
POLICIES = [
    ("Refunds", "refund eligibility eligible reimbursement", "Request a refund within seven days of renewal. Usage must be below 10% of the monthly allowance. Support reviews each request."),
    ("Cancellations", "cancel cancellation unsubscribe", "Open a cancellation ticket before your next renewal. Once confirmed, access continues until the paid period ends. Cancellation alone does not issue a refund."),
    ("Billing", "invoice billing charged payment renewal price cost", "Orbit Pro renews monthly at ₹999. For an unexpected charge, open a ticket with the invoice date. Never include card details."),
    ("Privacy", "privacy delete retention data stored cookie", "This demo stores tickets locally in SQLite. A browser cookie controls customer access. Local staff can review all tickets. Questions are sent to local Ollama only when configured. Delete your demo data using Clear tickets."),
]


def connect():
    db = sqlite3.connect(os.getenv("ORBIT_DB", "orbit.db"))
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


@asynccontextmanager
async def lifespan(app):
    with closing(connect()) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS tickets(id TEXT PRIMARY KEY, owner TEXT, body TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP)")
        db.execute("CREATE INDEX IF NOT EXISTS by_owner ON tickets(owner, created)")
        migrate(db)
        db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS docs USING fts5(title, keywords, body, tokenize='porter unicode61')")
        db.execute("DELETE FROM docs")
        db.executemany("INSERT INTO docs VALUES(?,?,?)", POLICIES)
    yield


app = FastAPI(lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
app.mount("/web", StaticFiles(directory=WEB))


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method not in ("GET", "HEAD") and request.headers.get("x-orbit") != "demo":
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": "Missing demo header"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    return response


@app.get("/")
def home(request: Request):
    response = FileResponse(WEB / "index.html")
    if not request.cookies.get("orbit"):
        response.set_cookie("orbit", secrets.token_urlsafe(32), httponly=True, samesite="strict", max_age=86400 * 30)
    return response


def owner(request):
    token = request.cookies.get("orbit")
    if not token:
        raise HTTPException(401, "Open the portal first")
    return hashlib.sha256(token.encode()).hexdigest()


class Message(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=800)]


@app.get("/tickets")
def tickets(request: Request):
    with closing(connect()) as db:
        return snapshot(db, owner(request))


@app.get("/events")
async def customer_events(request: Request):
    return events(owner(request))


@app.post("/tickets", status_code=201)
def create(request: Request, message: Message):
    ticket = secrets.token_hex(8)
    account = owner(request)
    with closing(connect()) as db, db:
        db.execute("INSERT INTO tickets(id,owner,body) VALUES(?,?,?)", (ticket, account, message.text))
    notify(account)
    return {"id": ticket}


@app.delete("/tickets")
def clear(request: Request):
    account = owner(request)
    with closing(connect()) as db, db:
        db.execute("DELETE FROM tickets WHERE owner=?", (account,))
    notify(account)
    return {"cleared": True}


staff = APIRouter(prefix="/staff", dependencies=[Depends(require_staff)])


@staff.get("/")
def inbox():
    return FileResponse(WEB / "staff.html")


@staff.get("/events")
async def staff_events():
    return events("staff")


@staff.get("/tickets")
def queue():
    with closing(connect()) as db:
        return snapshot(db)


def update(ticket, reply=None):
    with closing(connect()) as db, db:
        account, status = change(db, ticket, reply)
    notify(account)
    return {"status": status}


@staff.post("/tickets/{ticket}/reply", status_code=201)
def reply(ticket: str, message: Message):
    return update(ticket, message.text)


@staff.post("/tickets/{ticket}/close")
def close(ticket: str):
    return update(ticket)


app.include_router(staff)


@app.post("/ask")
def ask(message: Message):
    terms = set(re.findall("[a-z0-9]+", message.text.lower()))
    query = " OR ".join('keywords:"' + term + '"' for term in sorted(terms) if len(term) > 2)
    docs = []
    if query:
        with closing(connect()) as db:
            docs = [dict(row) for row in db.execute("SELECT title,body FROM docs WHERE docs MATCH ? ORDER BY rank", (query,))]
    if not docs:
        return {"mode": "No match", "answer": "I couldn't find a matching policy. Try another question or open a ticket.", "sources": []}
    context = "\n".join(d["title"] + " — " + d["body"] for d in docs)
    result = {"mode": "Policy excerpts", "answer": context, "sources": docs}
    model = os.getenv("ORBIT_MODEL")
    if model:
        messages = [
            {"role": "system", "content": "Answer only from the following demo policies. If unclear, say so. Never claim to know account details or perform actions.\n" + context},
            {"role": "user", "content": message.text},
        ]
        try:
            response = httpx.post("http://127.0.0.1:11434/api/chat", json={"model": model, "messages": messages, "stream": False}, timeout=25, trust_env=False)
            answer = response.raise_for_status().json()["message"]["content"]
            if isinstance(answer, str) and answer.strip():
                return {"mode": "AI draft · verify against sources", "answer": answer, "sources": docs}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass
        result["mode"] = "Model unavailable · policy excerpts"
    return result
