import os
import re
import sqlite3
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware

import workflow
from database import make_pool
from identity import events, login, logout, lookup, require

WEB = Path(__file__).parent / "web"
POLICIES = [
    (
        "Refunds",
        "refund eligibility eligible reimbursement",
        "Request a refund within seven days of renewal. Usage must be below 10% of the monthly allowance. Support reviews each request.",
    ),
    (
        "Cancellations",
        "cancel cancellation unsubscribe",
        "Open a cancellation ticket before your next renewal. Once confirmed, access continues until the paid period ends. Cancellation alone does not issue a refund.",
    ),
    (
        "Billing",
        "invoice billing charged payment renewal price cost",
        "Orbit Pro renews monthly at ₹999. For an unexpected charge, open a ticket with the invoice date. Never include card details.",
    ),
    (
        "Privacy",
        "privacy delete retention data stored cookie",
        "Tickets are stored in PostgreSQL. Your workspace staff can review your tickets. Questions are sent to local Ollama only when configured. Delete your demo data using Clear tickets.",
    ),
]


@asynccontextmanager
async def lifespan(app):
    with make_pool() as pool:
        app.state.pool = pool
        with pool.connection() as db:
            if db.execute(
                "SELECT rolsuper OR rolbypassrls AS bypass FROM pg_roles WHERE rolname=current_user"
            ).fetchone()["bypass"]:
                raise RuntimeError(
                    "Use an unprivileged PostgreSQL role without BYPASSRLS"
                )
            versions = {
                r["name"] for r in db.execute("SELECT name FROM schema_versions")
            }
            if any(
                p.name not in versions
                for p in WEB.parent.joinpath("migrations").glob("*.sql")
            ):
                raise RuntimeError("Apply migrations before starting Orbit")
        yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
app.mount("/web", StaticFiles(directory=WEB))
app.post("/login")(login)
app.post("/logout")(logout)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    return JSONResponse({"detail": "Invalid request fields"}, status_code=422)


@app.middleware("http")
async def protect(request: Request, call_next):
    if (
        request.method not in ("GET", "HEAD")
        and request.headers.get("x-orbit") != "demo"
    ):
        return JSONResponse({"detail": "Missing request header"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


@app.get("/")
@app.get("/staff/")
@app.get("/login")
def home(request: Request):
    user = lookup(request)
    if not user:
        return FileResponse(WEB / "login.html")
    destination = "/staff/" if user["role"] == "staff" else "/"
    if request.url.path != destination:
        return RedirectResponse(destination)
    return FileResponse(
        WEB / ("staff.html" if destination == "/staff/" else "index.html")
    )


class Message(BaseModel):
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=800)
    ]


customer = APIRouter(dependencies=[Depends(require("customer"))])
staff = APIRouter(prefix="/staff", dependencies=[Depends(require("staff"))])


@customer.get("/tickets")
@staff.get("/tickets")
def tickets(request: Request):
    return workflow.snapshot(request)


customer.get("/events")(events)
staff.get("/events")(events)


@customer.post("/tickets", status_code=201)
def create(request: Request, message: Message):
    return workflow.create(request, message.text)


@customer.delete("/tickets")
def clear(request: Request):
    return workflow.clear(request)


@staff.post("/tickets/{ticket}/reply", status_code=201)
def reply(request: Request, ticket: str, message: Message):
    return workflow.update(request, ticket, message.text)


@staff.post("/tickets/{ticket}/close")
def close(request: Request, ticket: str):
    return workflow.update(request, ticket)


@customer.post("/ask")
def ask(message: Message):
    terms = set(re.findall("[a-z0-9]+", message.text.lower()))
    query = " OR ".join(
        'keywords:"' + term + '"' for term in sorted(terms) if len(term) > 2
    )
    docs = []
    if query:
        with closing(sqlite3.connect(":memory:")) as db:
            db.row_factory = sqlite3.Row
            db.execute(
                "CREATE VIRTUAL TABLE docs USING fts5(title, keywords, body, tokenize='porter unicode61')"
            )
            db.executemany("INSERT INTO docs VALUES(?,?,?)", POLICIES)
            docs = [
                dict(row)
                for row in db.execute(
                    "SELECT title,body FROM docs WHERE docs MATCH ? ORDER BY rank",
                    (query,),
                )
            ]
    if not docs:
        return {
            "mode": "No match",
            "answer": "I couldn't find a matching policy. Try another question or open a ticket.",
            "sources": [],
        }
    context = "\n".join(d["title"] + " — " + d["body"] for d in docs)
    result = {"mode": "Policy excerpts", "answer": context, "sources": docs}
    model = os.getenv("ORBIT_MODEL")
    if model:
        messages = [
            {
                "role": "system",
                "content": "Answer only from the following demo policies. If unclear, say so. Never claim to know account details or perform actions.\n"
                + context,
            },
            {"role": "user", "content": message.text},
        ]
        try:
            response = httpx.post(
                "http://127.0.0.1:11434/api/chat",
                json={"model": model, "messages": messages, "stream": False},
                timeout=25,
                trust_env=False,
            )
            answer = response.raise_for_status().json()["message"]["content"]
            if isinstance(answer, str) and answer.strip():
                return {
                    "mode": "AI draft · verify against sources",
                    "answer": answer,
                    "sources": docs,
                }
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass
        result["mode"] = "Model unavailable · policy excerpts"
    return result


app.include_router(customer)
app.include_router(staff)
