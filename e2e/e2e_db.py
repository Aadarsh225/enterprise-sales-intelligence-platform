"""Point the backend at the isolated E2E database before any app module uses it.

Import this module first in every E2E helper. It refuses to continue unless
the target database ends in "_test" and differs from the application database
configured in backend/.env, so the real data can never be modified.
"""
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
E2E_DB_NAME = os.environ.get("E2E_DB_NAME", "nexasales_e2e_test")

sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)  # backend/.env and alembic.ini are resolved from here

from pydantic import SecretStr  # noqa: E402

from app.core.config import settings  # noqa: E402

APP_DB_NAME = settings.database_url.database
TEST_URL = settings.database_url.set(database=E2E_DB_NAME)

if not E2E_DB_NAME.endswith("_test") or E2E_DB_NAME == APP_DB_NAME:
    sys.exit(f"Refusing to run: E2E database {E2E_DB_NAME!r} must end in '_test' and differ from {APP_DB_NAME!r}.")

os.environ["DATABASE_URL"] = TEST_URL.render_as_string(hide_password=False)
# settings was already loaded from backend/.env; point it at the E2E database too.
settings.DATABASE_URL = SecretStr(TEST_URL.render_as_string(hide_password=False))

from app.db.session import engine  # noqa: E402

if engine.url.database != E2E_DB_NAME:
    sys.exit("Refusing to run: the application engine is not bound to the E2E database.")
