from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware

import assistant
import catalog
import github_meta
import workflow
from database import make_pool, scope, visitor
from identity import current_user, events, login, logout, lookup, require
from providers import describe

WEB = Path(__file__).parent / "frontend" / "out"
ShortText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=800)
]
Slug = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]+$")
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
                for p in WEB.parent.parent.joinpath("migrations").glob("*.sql")
            ):
                raise RuntimeError("Apply migrations before starting Fieldbook")
        yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
app.post("/login")(login)
app.post("/logout")(logout)
app.post("/api/login")(login)
app.post("/api/logout")(logout)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    return JSONResponse({"detail": "Invalid request fields"}, status_code=422)


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method not in ("GET", "HEAD") and request.headers.get(
        "x-fieldbook"
    ) not in ("demo", "1") and request.headers.get("x-orbit") != "demo":
        return JSONResponse({"detail": "Missing request header"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
        "img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "font-src 'self' https://fonts.gstatic.com; "
        "connect-src 'self'"
    )
    return response


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: ShortText


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: ShortText
    project: str | None = None


class TicketIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: ShortText
    project_id: int | None = None
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=80)
    category: str | None = Field(default=None, max_length=40)


class RatingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    score: int = Field(ge=1, le=5)


class ReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["broken_link", "unsafe_content", "other"]
    body: ShortText
    project_slug: str | None = None
    lesson_slug: str | None = None


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approved", "rejected", "changes_requested", "withdrawn"]
    reason: ShortText
    appeal_notes: str | None = Field(default=None, max_length=800)


class LessonDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slug: Slug
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=20, max_length=20000)]


class ProjectDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slug: Slug
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
    summary: ShortText
    github_url: str
    lesson_slug: str | None = None
    required_skills: list[str] = Field(min_length=1, max_length=12)
    memory_mb: int = Field(ge=128, le=65536)
    estimated_minutes: int = Field(ge=5, le=2400)
    setup_steps: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=4000)]
    common_problems: str = ""


class ResolveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["resolved", "dismissed"]
    resolution: ShortText


def db_user(request: Request):
    user = current_user(request)
    with request.app.state.pool.connection() as db:
        scope(db, user if user.get("id") else visitor())
        yield db, user


@app.get("/api/health")
def health():
    return {"ok": True, "service": "ai-fieldbook"}


@app.get("/api/session")
def session(request: Request):
    user = lookup(request)
    if not user:
        return {"signed_in": False}
    return {
        "signed_in": True,
        "username": user["username"],
        "workspace": user["workspace"],
        "role": user["role"],
    }


@app.get("/api/providers")
def providers():
    return {"providers": describe()}


@app.get("/api/search")
def search(request: Request, q: str = ""):
    user = current_user(request)
    with request.app.state.pool.connection() as db:
        return catalog.search(db, user, q)


@app.get("/api/lessons")
def lessons(request: Request):
    user = current_user(request)
    with request.app.state.pool.connection() as db:
        return catalog.published_lessons(db, user)


@app.get("/api/lessons/{slug}")
def lesson(request: Request, slug: str):
    user = current_user(request)
    with request.app.state.pool.connection() as db:
        return catalog.lesson_by_slug(db, user, slug)


@app.get("/api/projects")
def projects(request: Request):
    user = current_user(request)
    with request.app.state.pool.connection() as db:
        return catalog.approved_projects(db, user)


@app.get("/api/projects/{slug}")
def project(request: Request, slug: str):
    user = current_user(request)
    with request.app.state.pool.connection() as db:
        return catalog.project_by_slug(db, user, slug)


@app.get("/api/github")
def github(url: str):
    try:
        return github_meta.lookup(url)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except (httpx.HTTPError, KeyError, TypeError):
        raise HTTPException(502, "GitHub lookup failed")


@app.post("/api/ask")
def ask(request: Request, payload: Ask):
    current_user(request)
    return assistant.ask(request, payload.text, payload.project)


student = Depends(require("student"))
agent = Depends(require("support_agent"))
reviewer = Depends(require("reviewer", "moderator"))
moderator = Depends(require("moderator"))
ticket_reader = Depends(require("student", "support_agent", "moderator"))
lesson_author = Depends(require("reviewer", "student"))


@app.post("/api/lessons/{slug}/save")
def save_lesson(request: Request, slug: str, user=student):
    with request.app.state.pool.connection() as db:
        return catalog.save_lesson(db, user, slug)


@app.put("/api/projects/{slug}/rating")
def rate(request: Request, slug: str, payload: RatingIn, user=student):
    with request.app.state.pool.connection() as db:
        return catalog.rate_project(db, user, slug, payload.score)


@app.post("/api/reports", status_code=201)
def report(request: Request, payload: ReportIn, user=student):
    with request.app.state.pool.connection() as db:
        return catalog.create_report(
            db, user, payload.kind, payload.body, payload.project_slug, payload.lesson_slug
        )


@app.get("/api/tickets")
def tickets(request: Request, user=student):
    return workflow.snapshot(request)


@app.post("/api/tickets", status_code=201)
def create_ticket(request: Request, payload: TicketIn, user=student):
    return workflow.create(
        request,
        payload.text,
        payload.project_id,
        payload.idempotency_key,
        payload.category,
    )


@app.get("/api/tickets/{ticket}")
def get_ticket(request: Request, ticket: str, user=ticket_reader):
    return workflow.ticket_status(request, ticket)


@app.post("/api/tickets/{ticket}/solve")
def solve(request: Request, ticket: str, user=student):
    return workflow.student_resolve(request, ticket, True)


@app.post("/api/tickets/{ticket}/reopen")
def reopen(request: Request, ticket: str, user=student):
    return workflow.student_resolve(request, ticket, False)


@app.delete("/api/tickets")
def clear(request: Request, user=student):
    return workflow.clear(request)


@app.get("/api/events")
def student_events(request: Request, user=student):
    return events(request)


@app.get("/api/staff/tickets")
def staff_tickets(request: Request, user=agent):
    return workflow.snapshot(request, staff=True)


@app.get("/api/staff/events")
def staff_events(request: Request, user=agent):
    return events(request)


@app.post("/api/staff/tickets/{ticket}/assign")
def assign(request: Request, ticket: str, user=agent):
    return workflow.assign(request, ticket)


@app.post("/api/staff/tickets/{ticket}/reply", status_code=201)
def reply(request: Request, ticket: str, payload: Message, user=agent):
    return workflow.update(request, ticket, payload.text)


@app.post("/api/staff/tickets/{ticket}/close")
def close(request: Request, ticket: str, user=agent):
    return workflow.update(request, ticket)


@app.get("/api/review/queue")
def review_queue(request: Request, user=reviewer):
    with request.app.state.pool.connection() as db:
        return catalog.review_queue(db, user)


@app.post("/api/review/lessons/{version_id}")
def review_lesson(request: Request, version_id: int, payload: ReviewIn, user=reviewer):
    with request.app.state.pool.connection() as db:
        return catalog.decide_lesson(db, user, version_id, payload.decision, payload.reason)


@app.post("/api/review/projects/{slug}")
def review_project(request: Request, slug: str, payload: ReviewIn, user=reviewer):
    with request.app.state.pool.connection() as db:
        return catalog.decide_project(
            db, user, slug, payload.decision, payload.reason, payload.appeal_notes
        )


@app.post("/api/lessons", status_code=201)
def submit_lesson(request: Request, payload: LessonDraft, user=lesson_author):
    with request.app.state.pool.connection() as db:
        return catalog.submit_lesson(db, user, payload.slug, payload.title, payload.body)


@app.post("/api/projects", status_code=201)
def submit_project(request: Request, payload: ProjectDraft, user=student):
    try:
        meta = github_meta.lookup(payload.github_url)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except (httpx.HTTPError, KeyError, TypeError):
        raise HTTPException(502, "GitHub lookup failed")
    if meta.get("private"):
        raise HTTPException(422, "Use a public GitHub repository")
    with request.app.state.pool.connection() as db:
        return catalog.submit_project(db, user, payload, meta)


@app.get("/api/moderation/reports")
def reports(request: Request, user=moderator):
    with request.app.state.pool.connection() as db:
        return catalog.moderation_queue(db, user)


@app.post("/api/moderation/reports/{report_id}")
def resolve_report(request: Request, report_id: int, payload: ResolveIn, user=moderator):
    with request.app.state.pool.connection() as db:
        return catalog.resolve_report(
            db, user, report_id, payload.status, payload.resolution
        )


@app.get("/tickets")
def legacy_tickets(request: Request, user=student):
    return workflow.snapshot(request)


@app.post("/tickets", status_code=201)
def legacy_create(request: Request, message: Message, user=student):
    return workflow.create(request, message.text)


@app.delete("/tickets")
def legacy_clear(request: Request, user=student):
    return workflow.clear(request)


@app.get("/events")
def legacy_events(request: Request, user=student):
    return events(request)


@app.post("/ask")
def legacy_ask(request: Request, message: Message, user=student):
    return assistant.ask(request, message.text)


@app.get("/staff/tickets")
def legacy_staff_tickets(request: Request, user=agent):
    return workflow.snapshot(request, staff=True)


@app.get("/staff/events")
def legacy_staff_events(request: Request, user=agent):
    return events(request)


@app.post("/staff/tickets/{ticket}/reply", status_code=201)
def legacy_reply(request: Request, ticket: str, message: Message, user=agent):
    return workflow.update(request, ticket, message.text)


@app.post("/staff/tickets/{ticket}/close")
def legacy_close(request: Request, ticket: str, user=agent):
    return workflow.update(request, ticket)


if WEB.exists():
    app.mount("/_next", StaticFiles(directory=WEB / "_next"), name="next-assets")

    @app.get("/{path:path}")
    def spa(path: str):
        target = WEB / path
        if path and target.is_file():
            return FileResponse(target)
        html = WEB / path / "index.html"
        if html.is_file():
            return FileResponse(html)
        index = WEB / "index.html"
        if index.is_file():
            return FileResponse(index)
        raise HTTPException(404, "Not found")
else:

    @app.get("/")
    def home():
        return {
            "service": "AI Fieldbook",
            "frontend": "Start the Next.js app in frontend/ or export it to frontend/out",
        }
