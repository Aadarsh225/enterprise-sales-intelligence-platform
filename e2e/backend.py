"""Run the FastAPI backend on port 8001 against the isolated E2E database.

Usage:  backend\\venv\\Scripts\\python.exe e2e\\backend.py [--reset] [--serve]
  --reset  empty the E2E database's business tables (roles, permissions and
           the E2E users are kept) and restart the order-number sequence
  --serve  start uvicorn on http://127.0.0.1:8001
"""
import sys

import e2e_db  # noqa: F401  (must be first: binds the app to the E2E database)

from sqlalchemy import text

from e2e_db import E2E_DB_NAME, engine

KEEP = ("roles", "permissions", "role_permissions", "alembic_version", "users", "user_roles")

if "--reset" in sys.argv:
    with engine.begin() as conn:
        assert conn.execute(text("select current_database()")).scalar() == E2E_DB_NAME
        tables = [
            r[0]
            for r in conn.execute(
                text("select tablename from pg_tables where schemaname = 'public' and not (tablename = any(:keep))"),
                {"keep": list(KEEP)},
            )
        ]
        conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY"))
        conn.execute(text("ALTER SEQUENCE order_number_seq RESTART WITH 1"))
    print(f"{E2E_DB_NAME}: business tables emptied")

if "--serve" in sys.argv:
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8001, log_level="warning")
