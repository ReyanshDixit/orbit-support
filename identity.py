import asyncio
import hashlib
import secrets
from collections import deque
from threading import Lock
from time import monotonic

from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.concurrency import run_in_threadpool

from database import hasher, identifier, visitor

COOKIE = "orbit_session"
dummy = hasher.hash(secrets.token_hex(24))
attempts = deque()
lock = Lock()
live_roles = {"support_agent", "reviewer", "moderator"}


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace: str | None = Field(default=None, pattern=identifier)
    tenant: str | None = Field(default=None, pattern=identifier)
    username: str = Field(pattern=identifier)
    password: SecretStr = Field(min_length=12, max_length=128)

    def college(self):
        value = self.workspace or self.tenant
        if not value:
            raise ValueError("workspace")
        return value


def digest(request):
    return hashlib.sha256(request.cookies.get(COOKIE, "").encode()).hexdigest()


def login(request: Request, response: Response, credentials: Login):
    try:
        workspace = credentials.college()
    except ValueError:
        raise HTTPException(422, "Invalid request fields")
    with lock:
        now = monotonic()
        while attempts and attempts[0][0] < now - 60:
            attempts.popleft()
        host = request.client.host
        if sum(addr == host for _, addr in attempts) >= 30:
            raise HTTPException(429, "Try again in a minute")
        attempts.append((now, host))
    pool = request.app.state.pool
    with pool.connection() as db:
        user = db.execute(
            "SELECT * FROM accounts WHERE workspace=%s AND username=%s",
            (workspace, credentials.username),
        ).fetchone()
    try:
        hasher.verify(
            user["password_hash"] if user else dummy,
            credentials.password.get_secret_value(),
        )
    except VerifyMismatchError:
        raise HTTPException(401, "Invalid login")
    if not user:
        raise HTTPException(401, "Invalid login")
    token = secrets.token_urlsafe(32)
    with pool.connection() as db:
        db.execute(
            "DELETE FROM sessions WHERE digest=%s OR expires<=now()", (digest(request),)
        )
        db.execute(
            "INSERT INTO sessions VALUES(%s,%s,now()+interval '8 hours')",
            (hashlib.sha256(token.encode()).hexdigest(), user["id"]),
        )
    response.set_cookie(
        COOKIE,
        token,
        max_age=28800,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return {
        "role": user["role"],
        "username": user["username"],
        "workspace": user["workspace"],
    }


def logout(request: Request, response: Response):
    with request.app.state.pool.connection() as db:
        db.execute("DELETE FROM sessions WHERE digest=%s", (digest(request),))
    response.delete_cookie(COOKIE)
    return {"signed_out": True}


def lookup(request):
    with request.app.state.pool.connection() as db:
        row = db.execute(
            """SELECT a.id,a.username,a.workspace,a.workspace AS tenant,a.role,
            CASE WHEN a.role = ANY(%s) THEN w.revision ELSE a.revision END AS revision
            FROM sessions s
            JOIN accounts a ON s.account=a.id
            JOIN workspaces w ON w.slug=a.workspace
            WHERE s.digest=%s AND s.expires>now()""",
            (list(live_roles), digest(request)),
        ).fetchone()
    return row


def current_user(request):
    user = lookup(request)
    if user:
        request.state.user = user
        return user
    request.state.user = visitor()
    return request.state.user


def require(*roles):
    def auth(request: Request):
        user = lookup(request)
        if not user:
            raise HTTPException(401, "Sign in")
        if roles and user["role"] not in roles:
            raise HTTPException(403, "Wrong role")
        request.state.user = user
        return user

    return auth


def events(request: Request):
    initial = request.state.user

    async def stream():
        last = None
        idle = 0
        while True:
            user = await run_in_threadpool(lookup, request)
            if not user or any(initial[k] != user[k] for k in ("id", "workspace", "role")):
                yield "event: revoked\ndata: sign-in\n\n"
                return
            if last != user["revision"]:
                last = user["revision"]
                idle = 0
                yield "retry: 2000\ndata: refresh\n\n"
            elif idle >= 15:
                yield ": keepalive\n\n"
                idle = 0
            await asyncio.sleep(1)
            idle += 1

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )
