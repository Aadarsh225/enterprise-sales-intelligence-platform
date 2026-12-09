"""Create the isolated E2E database if it does not exist, then migrate it to head.

Connects to the server through the application database configured in
backend/.env only to issue CREATE DATABASE; nothing in it is read or changed.
"""
import e2e_db  # noqa: F401  (must be first: binds the app to the E2E database)

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from e2e_db import APP_DB_NAME, BACKEND_DIR, E2E_DB_NAME, TEST_URL

server = create_engine(TEST_URL.set(database=APP_DB_NAME), isolation_level="AUTOCOMMIT")
with server.connect() as conn:
    exists = conn.execute(text("select 1 from pg_database where datname = :name"), {"name": E2E_DB_NAME}).scalar()
    if exists:
        print(f"{E2E_DB_NAME} already exists")
    else:
        conn.execute(text(f'CREATE DATABASE "{E2E_DB_NAME}"'))
        print(f"created {E2E_DB_NAME}")
server.dispose()

config = Config(str(BACKEND_DIR / "alembic.ini"))
config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
config.attributes["database_url"] = TEST_URL
command.upgrade(config, "head")
print(f"{E2E_DB_NAME} migrated to head")
