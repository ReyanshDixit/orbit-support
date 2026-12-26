import argparse
import os
import sqlite3
from contextlib import closing
from getpass import getpass
from pathlib import Path

from database import admin, bump, migrate, provision, scope
from seed import seed_demo


def transfer(db, path, owner_hash, tenant, username):
    user = db.execute(
        "SELECT id, workspace, workspace AS tenant, role FROM accounts WHERE workspace=%s AND username=%s AND role='student'",
        (tenant, username),
    ).fetchone()
    if not user:
        raise ValueError("Unknown student")
    scope(db, user)
    with closing(
        sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    ) as old:
        old.row_factory = sqlite3.Row
        old.execute("BEGIN")
        rows = old.execute(
            "SELECT * FROM tickets WHERE owner=?", (owner_hash,)
        ).fetchall()
        if not rows:
            raise ValueError("No tickets for that legacy owner")
        replies = old.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='replies'"
        ).fetchone()
        for row in rows:
            key = (tenant, user["id"], row["id"])
            db.execute(
                "INSERT INTO tickets(workspace,account_id,id,body,created,status) VALUES(%s,%s,%s,%s,%s,%s)",
                (
                    *key,
                    row["body"],
                    row["created"] + "+00",
                    dict(row).get("status", "open"),
                ),
            )
            if replies:
                for reply in old.execute(
                    "SELECT * FROM replies WHERE ticket=? ORDER BY id", (row["id"],)
                ):
                    db.execute(
                        "INSERT INTO ticket_replies(workspace,account_id,ticket,body,created) VALUES(%s,%s,%s,%s,%s)",
                        (*key, reply["body"], reply["created"] + "+00"),
                    )
    bump(db, tenant, user["id"])
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    commands.add_parser("seed")
    add = commands.add_parser("add")
    add.add_argument(
        "role",
        choices=[
            "student",
            "reviewer",
            "support_agent",
            "moderator",
            "customer",
            "staff",
        ],
    )
    load = commands.add_parser("import-owner")
    load.add_argument("path")
    load.add_argument("owner_hash")
    for cmd in (add, load):
        cmd.add_argument("tenant")
        cmd.add_argument("username")
    args = parser.parse_args()
    with admin() as db:
        if args.command == "migrate":
            migrate(db)
        elif args.command == "seed":
            migrate(db)
            password = os.getenv("FIELDBOOK_DEMO_PASSWORD") or getpass("Demo password: ")
            seed_demo(db, password)
            print("Seeded AI Fieldbook demo workspaces")
        elif args.command == "add":
            provision(db, args.tenant, args.username, args.role, getpass("Password: "))
        else:
            print(
                transfer(db, args.path, args.owner_hash, args.tenant, args.username),
                "tickets imported",
            )
