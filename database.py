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


def make_pool():
    return ConnectionPool(
        os.environ["DATABASE_URL"],
        min_size=1,
        max_size=8,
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


def provision(db, tenant, username, role, password):
    if (
        not all(re.fullmatch(identifier, v) for v in (tenant, username))
        or not 12 <= len(password) <= 128
    ):
        raise ValueError(
            "Use lowercase names of 2–48 characters and passwords of 12–128 characters"
        )
    db.execute("INSERT INTO tenants(slug) VALUES(%s) ON CONFLICT DO NOTHING", (tenant,))
    db.execute(
        "INSERT INTO accounts(tenant,username,role,password_hash) VALUES(%s,%s,%s,%s)",
        (tenant, username, role, hasher.hash(password)),
    )


@contextmanager
def admin():
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as db:
        yield db


def scope(db, user):
    db.execute(
        """SELECT set_config('orbit.tenant',%s,true),set_config('orbit.role',%s,true),
    set_config('orbit.account',%s,true)""",
        (user["tenant"], user["role"], str(user["id"])),
    )


def bump(db, tenant, owner):
    db.execute(
        "UPDATE accounts SET revision=revision+1 WHERE tenant=%s AND id=%s",
        (tenant, owner),
    )
    db.execute("UPDATE tenants SET revision=revision+1 WHERE slug=%s", (tenant,))
