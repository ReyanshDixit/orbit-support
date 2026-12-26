import secrets
from contextlib import contextmanager

from fastapi import HTTPException
from psycopg.errors import UniqueViolation

from database import bump, scope


@contextmanager
def transaction(request):
    user = request.state.user
    with request.app.state.pool.connection() as db:
        scope(db, user)
        yield db, user


def snapshot(request, staff=False):
    with transaction(request) as (db, user):
        account = None if staff else user["id"]
        rows = db.execute(
            """
            SELECT t.id,t.created,t.body,t.status,t.project_id,t.category,t.idempotency_key,
            COALESCE(json_agg(json_build_object('body',r.body,'created',r.created) ORDER BY r.id)
            FILTER(WHERE r.id IS NOT NULL),'[]') AS replies
            FROM tickets t
            LEFT JOIN ticket_replies r ON r.ticket=t.id AND r.workspace=t.workspace
            WHERE t.workspace=%s AND (%s::bigint IS NULL OR t.account_id=%s)
            GROUP BY t.id ORDER BY t.created DESC,t.id
        """,
            (user["workspace"], account, account),
        )
        return rows.fetchall()


def create(request, body, project_id=None, idempotency_key=None, category=None):
    ticket = secrets.token_hex(12)
    key = idempotency_key or secrets.token_hex(16)
    with transaction(request) as (db, user):
        existing = db.execute(
            "SELECT id FROM tickets WHERE account_id=%s AND idempotency_key=%s",
            (user["id"], key),
        ).fetchone()
        if existing:
            return {"id": existing["id"], "idempotency_key": key, "duplicate": True}
        if project_id is not None:
            project = db.execute(
                "SELECT id FROM projects WHERE id=%s AND review_status='approved'",
                (project_id,),
            ).fetchone()
            if not project:
                raise HTTPException(404, "Project not found")
        try:
            db.execute(
                """INSERT INTO tickets(id,workspace,account_id,body,project_id,idempotency_key,category)
                   VALUES(%s,%s,%s,%s,%s,%s,%s)""",
                (
                    ticket,
                    user["workspace"],
                    user["id"],
                    body,
                    project_id,
                    key,
                    category,
                ),
            )
        except UniqueViolation:
            row = db.execute(
                "SELECT id FROM tickets WHERE account_id=%s AND idempotency_key=%s",
                (user["id"], key),
            ).fetchone()
            return {"id": row["id"], "idempotency_key": key, "duplicate": True}
        bump(db, user["workspace"], user["id"])
    return {"id": ticket, "idempotency_key": key, "duplicate": False}


def clear(request):
    with transaction(request) as (db, user):
        if db.execute(
            "DELETE FROM tickets WHERE workspace=%s AND account_id=%s",
            (user["workspace"], user["id"]),
        ).rowcount:
            bump(db, user["workspace"], user["id"])
    return {"cleared": True}


def ticket_status(request, ticket):
    with transaction(request) as (db, user):
        row = db.execute(
            """SELECT t.id,t.status,
                      (SELECT max(r.created) FROM ticket_replies r
                       WHERE r.ticket=t.id AND r.workspace=t.workspace) AS last_reply_at
               FROM tickets t
               WHERE t.workspace=%s AND t.id=%s
                 AND (%s OR t.account_id=%s)""",
            (
                user["workspace"],
                ticket,
                user["role"] in ("support_agent", "moderator"),
                user["id"],
            ),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Ticket not found")
        return {
            "id": row["id"],
            "status": row["status"],
            "last_reply_at": row["last_reply_at"].isoformat()
            if row["last_reply_at"]
            else None,
        }


def assign(request, ticket):
    with transaction(request) as (db, user):
        row = db.execute(
            "SELECT account_id,status FROM tickets WHERE workspace=%s AND id=%s FOR UPDATE",
            (user["workspace"], ticket),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Ticket not found")
        if row["status"] in ("solved", "closed"):
            raise HTTPException(409, "Ticket already closed")
        db.execute(
            "UPDATE tickets SET status='assigned', assigned_to=%s WHERE workspace=%s AND id=%s",
            (user["id"], user["workspace"], ticket),
        )
        bump(db, user["workspace"], row["account_id"])
    return {"status": "assigned"}


def update(request, ticket, reply=None):
    with transaction(request) as (db, user):
        workspace = user["workspace"]
        row = db.execute(
            "SELECT account_id,status FROM tickets WHERE workspace=%s AND id=%s FOR UPDATE",
            (workspace, ticket),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Ticket not found")
        if row["status"] in ("solved", "closed"):
            raise HTTPException(409, "Ticket already closed")
        if reply is not None:
            db.execute(
                "INSERT INTO ticket_replies(workspace,account_id,ticket,body) VALUES(%s,%s,%s,%s)",
                (workspace, row["account_id"], ticket, reply),
            )
        status = "answered" if reply is not None else "closed"
        db.execute(
            "UPDATE tickets SET status=%s WHERE workspace=%s AND id=%s",
            (status, workspace, ticket),
        )
        bump(db, workspace, row["account_id"])
    return {"status": status}


def student_resolve(request, ticket, solved):
    with transaction(request) as (db, user):
        row = db.execute(
            "SELECT account_id,status FROM tickets WHERE workspace=%s AND id=%s AND account_id=%s FOR UPDATE",
            (user["workspace"], ticket, user["id"]),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Ticket not found")
        if solved:
            if row["status"] in ("closed",):
                raise HTTPException(409, "Ticket already closed")
            status = "solved"
        else:
            if row["status"] not in ("solved", "closed"):
                raise HTTPException(409, "Ticket is already open")
            status = "open"
        db.execute(
            "UPDATE tickets SET status=%s WHERE workspace=%s AND id=%s",
            (status, user["workspace"], ticket),
        )
        bump(db, user["workspace"], user["id"])
    return {"status": status}
