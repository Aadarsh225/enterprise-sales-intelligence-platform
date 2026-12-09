"""Diagnose the PostgreSQL connection configured in .env.

Usage (from the backend directory):

    .\\venv\\Scripts\\python.exe -m app.db.check

It reports, without printing any password:
- which server, port, user and database are configured;
- whether the server is reachable and the credentials are accepted;
- the server version;
- whether the configured database exists;
- which databases contain a public.users table (this detects tables created in
  the wrong database, for example by running a SQL script while connected to
  the default "postgres" database);
- the Alembic migration revision currently applied.
"""
import sys

import psycopg
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from app.core.config import settings


def _hint_for(error: Exception) -> str:
    message = str(error).lower()
    if "password authentication failed" in message:
        return "The server rejected the user name or password. Check DB_USER and DB_PASSWORD in backend/.env."
    if "does not exist" in message and "database" in message:
        return "The server is reachable but the database does not exist. Create it, then run the migrations."
    if "connection refused" in message or "could not connect" in message or "timeout" in message:
        return ("The server could not be reached. Check that the PostgreSQL Windows service is running "
                "and that DB_HOST / DB_PORT are correct.")
    if "no password supplied" in message:
        return "No password was supplied. Set DB_PASSWORD in backend/.env."
    return "See the error above."


def main() -> int:
    url = settings.database_url
    print(f"Configured database : {settings.database_url_safe}")

    maintenance_url = url.set(database="postgres")
    try:
        engine = create_engine(
            maintenance_url,
            connect_args={"connect_timeout": settings.DB_CONNECT_TIMEOUT},
            pool_pre_ping=True,
        )
        with engine.connect() as conn:
            version = conn.execute(text("SHOW server_version")).scalar_one()
            databases = conn.execute(
                text("SELECT datname FROM pg_database WHERE NOT datistemplate ORDER BY datname")
            ).scalars().all()
        engine.dispose()
    except OperationalError as exc:
        print("Server connection  : FAILED")
        print(f"Reason             : {exc.orig.__class__.__name__}: {str(exc.orig).strip()}")
        print(f"Hint               : {_hint_for(exc.orig)}")
        return 1

    print("Server connection  : OK")
    print(f"Server version     : PostgreSQL {version}")
    print(f"Databases          : {', '.join(databases)}")

    if url.database not in databases:
        print(f"Target database    : MISSING ({url.database})")
        print(f"Hint               : Create it with: CREATE DATABASE {url.database};")
        return 1
    print(f"Target database    : OK ({url.database})")

    holders = []
    for name in databases:
        try:
            with psycopg.connect(
                host=url.host, port=url.port, user=url.username, password=url.password,
                dbname=name, connect_timeout=settings.DB_CONNECT_TIMEOUT,
            ) as conn:
                if conn.execute("SELECT to_regclass('public.users')").fetchone()[0]:
                    holders.append(name)
        except psycopg.Error:
            continue
    print(f"public.users found : {', '.join(holders) if holders else 'in no database'}")
    stray = [name for name in holders if name != url.database]
    if stray:
        print(f"Warning            : a users table exists outside {url.database} ({', '.join(stray)}). "
              "It was probably created while connected to the wrong database; the application does not use it.")

    engine = create_engine(url, connect_args={"connect_timeout": settings.DB_CONNECT_TIMEOUT})
    with engine.connect() as conn:
        has_alembic = conn.execute(text("SELECT to_regclass('public.alembic_version')")).scalar_one()
        revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar() if has_alembic else None
        tables = conn.execute(
            text("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
        ).scalar_one()
    engine.dispose()
    print(f"Alembic revision   : {revision or 'none applied (run: alembic upgrade head)'}")
    print(f"Tables in public   : {tables}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
