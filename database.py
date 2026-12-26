import os
import re
from contextlib import contextmanager
from pathlib import Path

import psycopg
from argon2 import PasswordHasher
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
identifier = r"^[a-z0-9][a-z0-9_-]{1,47}$"
roles = ("student", "reviewer", "support_agent", "moderator")
role_aliases = {"customer": "student", "staff": "support_agent"}


def make_pool():
    return ConnectionPool(
        os.environ["DATABASE_URL"],
        min_size=1,
        max_size=16,
        timeout=5,
        kwargs={"row_factory": dict_row},
        open=False,
    )


def migrate(db):
    db.execute("SELECT pg_advisory_xact_lock(72356193)")
    db.execute("CREATE TABLE IF NOT EXISTS schema_versions(name text PRIMARY KEY)")
    for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
        if not db.execute(
            "SELECT 1 FROM schema_versions WHERE name=%s", (path.name,)
        ).fetchone():
            db.execute(path.read_text())
            db.execute("INSERT INTO schema_versions VALUES (%s)", (path.name,))
    enable_vector(db)


def enable_vector(db):
    db.execute("SAVEPOINT vector_ext")
    try:
        db.execute("CREATE EXTENSION IF NOT EXISTS vector")
        db.execute(
            "ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS embedding vector(384)"
        )
        db.execute("RELEASE SAVEPOINT vector_ext")
    except psycopg.Error:
        db.execute("ROLLBACK TO SAVEPOINT vector_ext")


def normalize_role(role):
    return role_aliases.get(role, role)


def provision(db, tenant, username, role, password):
    role = normalize_role(role)
    if (
        not all(re.fullmatch(identifier, v) for v in (tenant, username))
        or role not in roles
        or not 12 <= len(password) <= 128
    ):
        raise ValueError(
            "Use lowercase names of 2–48 characters and passwords of 12–128 characters"
        )
    db.execute(
        "INSERT INTO workspaces(slug, name) VALUES(%s,%s) ON CONFLICT DO NOTHING",
        (tenant, tenant),
    )
    db.execute(
        "INSERT INTO accounts(workspace,username,role,password_hash) VALUES(%s,%s,%s,%s)",
        (tenant, username, role, hasher.hash(password)),
    )


@contextmanager
def admin():
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as db:
        yield db


def scope(db, user):
    workspace = user.get("workspace") or user.get("tenant") or ""
    account = "" if user.get("id") is None else str(user["id"])
    role = user.get("role") or "visitor"
    db.execute(
        """SELECT set_config('orbit.workspace',%s,true),
                  set_config('orbit.tenant',%s,true),
                  set_config('orbit.role',%s,true),
                  set_config('orbit.account',%s,true)""",
        (workspace, workspace, role, account),
    )


def visitor():
    return {"id": None, "workspace": "", "tenant": "", "role": "visitor", "username": ""}


def bump(db, tenant, owner):
    db.execute(
        "UPDATE accounts SET revision=revision+1 WHERE workspace=%s AND id=%s",
        (tenant, owner),
    )
    db.execute("UPDATE workspaces SET revision=revision+1 WHERE slug=%s", (tenant,))
