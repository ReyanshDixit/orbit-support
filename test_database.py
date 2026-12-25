import os
import secrets
import socket
import subprocess
import tempfile
from contextlib import contextmanager
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import psycopg
from psycopg.conninfo import make_conninfo

from database import admin, migrate


@contextmanager
def isolated():
    with tempfile.TemporaryDirectory() as directory:
        bin = Path(find_spec("pgserver").origin).parent / "pginstall/bin"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        pw = secrets.token_hex(20)
        password_file = Path(directory) / "pw"
        password_file.write_text(pw)
        data = Path(directory) / "data"
        subprocess.run(
            [
                bin / "initdb",
                "-D",
                data,
                "-U",
                "postgres",
                "--auth=scram-sha-256",
                "--pwfile",
                password_file,
                "-E",
                "UTF8",
                "--no-locale",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        cmd = [bin / "pg_ctl", "-D", data, "-w"]
        subprocess.run(
            [
                *cmd,
                "-l",
                Path(directory) / "log",
                "-o",
                f"-p {port} -h 127.0.0.1 -c unix_socket_directories=''",
                "start",
            ],
            check=True,
        )
        try:
            uri = make_conninfo(
                host="127.0.0.1",
                port=port,
                user="postgres",
                dbname="postgres",
                password=pw,
            )
            with psycopg.connect(uri) as root:
                root.execute(
                    psycopg.sql.SQL("CREATE ROLE orbit_test LOGIN PASSWORD {}").format(
                        psycopg.sql.Literal(pw)
                    )
                )
                root.execute("GRANT CREATE,USAGE ON SCHEMA public TO orbit_test")
            with patch.dict(
                os.environ,
                DATABASE_URL=make_conninfo(uri, user="orbit_test"),
                ORBIT_MODEL="",
            ):
                with admin() as db:
                    migrate(db)
                    migrate(db)
                yield
        finally:
            subprocess.run([*cmd, "stop"], check=True)
