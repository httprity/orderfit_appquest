"""Run migration tests in a private, ephemeral local PostgreSQL cluster."""

import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path
from socket import socket
from tempfile import TemporaryDirectory

from sqlalchemy.engine import URL


@contextmanager
def native_postgres(environment, init_sql):
    executables = {}
    for name in ("initdb", "pg_ctl", "createdb", "psql"):
        executables[name] = shutil.which(name)
        if executables[name] is None:
            raise RuntimeError(f"Install PostgreSQL server tools and add {name} to PATH")

    def run(name, *arguments, output=None):
        subprocess.run(
            [executables[name], *arguments],
            check=True,
            env=environment,
            stdout=output,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=90,
        )

    with TemporaryDirectory(prefix="orderfit-pg-test-") as directory:
        data = Path(directory) / "data"
        log = Path(directory) / "postgres.log"
        password_file = Path(directory) / "bootstrap-password"
        password_file.write_text(environment["POSTGRES_PASSWORD"], encoding="ascii")
        try:
            run(
                "initdb",
                "-D",
                str(data),
                "-U",
                "mobile_bootstrap",
                "-A",
                "scram-sha-256",
                "--pwfile",
                str(password_file),
                "--encoding=UTF8",
                "--locale=C",
            )
        finally:
            password_file.unlink()
        with socket() as address:
            address.bind(("127.0.0.1", 0))
            port = address.getsockname()[1]
        started = False
        try:
            # Only these newly created test data files can be deleted by the context manager.
            # On Windows the spawned server can keep pg_ctl's pipe handles open.
            with (Path(directory) / "pg_ctl.log").open("w") as startup_log:
                run(
                    "pg_ctl",
                    "-D",
                    str(data),
                    "-l",
                    str(log),
                    "-w",
                    "-t",
                    "30",
                    "-o",
                    f"-h 127.0.0.1 -p {port} -c unix_socket_directories=",
                    "start",
                    output=startup_log,
                )
            started = True
            environment = {**environment, "PGPASSWORD": environment["POSTGRES_PASSWORD"]}
            connection = ("-h", "127.0.0.1", "-p", str(port), "-U", "mobile_bootstrap")
            run("createdb", *connection, "orderfit_mobile")
            run(
                "psql",
                *connection,
                "-v",
                "ON_ERROR_STOP=1",
                "-d",
                "orderfit_mobile",
                "-f",
                str(init_sql),
            )

            def url(role, password_key):
                return URL.create(
                    "postgresql+psycopg",
                    username=role,
                    password=environment[password_key],
                    host="127.0.0.1",
                    port=port,
                    database="orderfit_mobile",
                ).render_as_string(hide_password=False)

            yield url
        finally:
            if started or (data / "postmaster.pid").exists():
                run("pg_ctl", "-D", str(data), "-w", "-t", "30", "-m", "immediate", "stop")
