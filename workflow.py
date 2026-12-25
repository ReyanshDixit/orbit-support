import secrets
from contextlib import contextmanager

from fastapi import HTTPException

from database import bump, scope


@contextmanager
def transaction(request):
    user = request.state.user
    with request.app.state.pool.connection() as db:
        scope(db, user)
        yield db, user


def snapshot(request):
    with transaction(request) as (db, user):
        account = user["id"] if user["role"] == "customer" else None
        rows = db.execute(
            """
            SELECT t.id,t.created,t.body,t.status,
            COALESCE(json_agg(json_build_object('body',r.body,'created',r.created) ORDER BY r.id)
            FILTER(WHERE r.id IS NOT NULL),'[]') AS replies
            FROM tickets t LEFT JOIN replies r ON r.ticket=t.id AND r.tenant=t.tenant
            WHERE t.tenant=%s AND (%s::bigint IS NULL OR t.owner=%s)
            GROUP BY t.id ORDER BY t.created DESC,t.id
        """,
            (user["tenant"], account, account),
        )
        return rows.fetchall()


def create(request, body):
    ticket = secrets.token_hex(12)
    with transaction(request) as (db, user):
        db.execute(
            "INSERT INTO tickets(id,tenant,owner,body) VALUES(%s,%s,%s,%s)",
            (ticket, user["tenant"], user["id"], body),
        )
        bump(db, user["tenant"], user["id"])
    return {"id": ticket}


def clear(request):
    with transaction(request) as (db, user):
        if db.execute(
            "DELETE FROM tickets WHERE tenant=%s AND owner=%s",
            (user["tenant"], user["id"]),
        ).rowcount:
            bump(db, user["tenant"], user["id"])
    return {"cleared": True}


def update(request, ticket, reply=None):
    with transaction(request) as (db, user):
        tenant = user["tenant"]
        row = db.execute(
            "SELECT owner,status FROM tickets WHERE tenant=%s AND id=%s FOR UPDATE",
            (tenant, ticket),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Ticket not found")
        if row["status"] == "closed":
            raise HTTPException(409, "Ticket already closed")
        if reply is not None:
            db.execute(
                "INSERT INTO replies(tenant,owner,ticket,body) VALUES(%s,%s,%s,%s)",
                (tenant, row["owner"], ticket, reply),
            )
        status = "answered" if reply is not None else "closed"
        db.execute(
            "UPDATE tickets SET status=%s WHERE tenant=%s AND id=%s",
            (status, tenant, ticket),
        )
        bump(db, tenant, row["owner"])
    return {"status": status}
