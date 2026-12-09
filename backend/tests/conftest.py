"""Shared test configuration: an isolated PostgreSQL test database.

Which database is used
----------------------
1. TEST_DATABASE_URL (environment variable or backend/.env), if set; otherwise
2. the DB_* connection settings from backend/.env with the database name
   TEST_DB_NAME (default "nexasales_test").

Safety
------
The tests drop and recreate the test database's public schema, so they refuse
to run unless the database name ends in "_test" and differs from the
application database. The development database is never touched.

Lifecycle
---------
- Session start: create the test database if it is missing, reset its schema
  and build it with `alembic upgrade head` (exercising the real migrations).
- Before every test: empty all data tables (seeded roles and permissions stay)
  and restart the order-number sequence.
"""
import os
import uuid
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pytest
from dotenv import dotenv_values
from sqlalchemy.engine import URL, make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
_ENV_FILE = dotenv_values(BACKEND_DIR / ".env")
_ENV = {**_ENV_FILE, **os.environ}


def _resolve_test_url() -> URL:
    if _ENV.get("TEST_DATABASE_URL"):
        return make_url(_ENV["TEST_DATABASE_URL"])
    return URL.create(
        drivername="postgresql+psycopg",
        username=_ENV.get("DB_USER") or "postgres",
        password=_ENV.get("DB_PASSWORD") or None,
        host=_ENV.get("DB_HOST") or "localhost",
        port=int(_ENV.get("DB_PORT") or 5432),
        database=_ENV.get("TEST_DB_NAME") or "nexasales_test",
    )


TEST_DATABASE_URL = _resolve_test_url()
# The application (development) database, as configured in backend/.env.
_APP_DB_NAME = (
    make_url(_ENV_FILE["DATABASE_URL"]).database
    if _ENV_FILE.get("DATABASE_URL")
    else _ENV_FILE.get("DB_NAME") or "nexasales_db"
)

if not (TEST_DATABASE_URL.database or "").endswith("_test") or TEST_DATABASE_URL.database == _APP_DB_NAME:
    pytest.exit(
        f"Refusing to run: test database {TEST_DATABASE_URL.database!r} must end with '_test' "
        f"and must not be the application database {_APP_DB_NAME!r}.",
        returncode=4,
    )

# Point the application at the test database BEFORE any app module is imported.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL.render_as_string(hide_password=False)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402

import app.models  # noqa: E402,F401
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    Category,
    Customer,
    DEFAULT_LOCATION_CODE,
    Inventory,
    Product,
    Role,
    Supplier,
    User,
    UserRole,
)

SEED_TABLES = {"roles", "permissions", "role_permissions"}
DATA_TABLES = [t.name for t in reversed(Base.metadata.sorted_tables) if t.name not in SEED_TABLES]

TEST_PASSWORD = "Test-Only-Passw0rd!"
# Hashed once per session: Argon2 is deliberately slow.
TEST_PASSWORD_HASH = hash_password(TEST_PASSWORD)


def alembic_config() -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.attributes["database_url"] = TEST_DATABASE_URL
    return config


def _ensure_test_database_exists() -> None:
    try:
        with create_engine(TEST_DATABASE_URL).connect():
            return
    except OperationalError as exc:
        if "does not exist" not in str(exc.orig):
            pytest.exit(
                f"Cannot connect to the test database ({TEST_DATABASE_URL.render_as_string(hide_password=True)}): "
                f"{type(exc.orig).__name__}. Check DB_* / TEST_DATABASE_URL in backend/.env.",
                returncode=4,
            )

    maintenance = create_engine(TEST_DATABASE_URL.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with maintenance.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{TEST_DATABASE_URL.database}"'))
    except Exception as exc:  # pragma: no cover - depends on server privileges
        pytest.exit(
            f"Test database {TEST_DATABASE_URL.database!r} does not exist and could not be created "
            f"({type(exc).__name__}). Create it manually: CREATE DATABASE {TEST_DATABASE_URL.database};",
            returncode=4,
        )
    finally:
        maintenance.dispose()


def reset_schema_and_migrate() -> None:
    admin_engine = create_engine(TEST_DATABASE_URL, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    admin_engine.dispose()
    command.upgrade(alembic_config(), "head")


@pytest.fixture(scope="session", autouse=True)
def test_database():
    _ensure_test_database_exists()
    reset_schema_and_migrate()
    yield TEST_DATABASE_URL
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_database(test_database):
    """Every test starts with empty data tables and a fresh order sequence."""
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(DATA_TABLES)} RESTART IDENTITY CASCADE"))
        conn.execute(text("ALTER SEQUENCE order_number_seq RESTART WITH 1"))
    yield


# --------------------------------------------------------------------------- #
# Clients and sessions
# --------------------------------------------------------------------------- #

@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db():
    """A separate session for arranging data and checking what was stored."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


# --------------------------------------------------------------------------- #
# Users, roles and tokens
# --------------------------------------------------------------------------- #

@dataclass
class TestUser:
    id: uuid.UUID
    email: str
    headers: dict[str, str]


def bearer(user_id) -> dict[str, str]:
    token = create_access_token({"sub": str(user_id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def make_user(db):
    """Create a user in the database with the given roles; returns ids and auth headers."""
    counter = {"n": 0}

    def _make(*roles: str, email: str | None = None, is_active: bool = True) -> TestUser:
        counter["n"] += 1
        user = User(
            email=email or f"user{counter['n']}.{uuid.uuid4().hex[:8]}@example.com",
            password_hash=TEST_PASSWORD_HASH,
            first_name="Test",
            last_name=f"User{counter['n']}",
            is_active=is_active,
        )
        db.add(user)
        db.flush()
        for role_name in roles:
            role = db.query(Role).filter_by(name=role_name).one()
            db.add(UserRole(user_id=user.id, role_id=role.id))
        db.commit()
        return TestUser(id=user.id, email=user.email, headers=bearer(user.id))

    return _make


@pytest.fixture
def admin(make_user) -> TestUser:
    return make_user("ADMIN")


@pytest.fixture
def admin_headers(admin) -> dict[str, str]:
    return admin.headers


@pytest.fixture
def no_role_headers(make_user) -> dict[str, str]:
    return make_user().headers


@pytest.fixture
def headers_for_role(make_user):
    def _headers(*roles: str) -> dict[str, str]:
        return make_user(*roles).headers

    return _headers


# --------------------------------------------------------------------------- #
# Business data factories (written directly, independent of the APIs)
# --------------------------------------------------------------------------- #

@pytest.fixture
def make_category(db):
    def _make(name: str | None = None) -> Category:
        category = Category(name=name or f"Category {uuid.uuid4().hex[:6]}")
        db.add(category)
        db.commit()
        return category

    return _make


@pytest.fixture
def make_supplier(db):
    def _make(code: str | None = None) -> Supplier:
        supplier = Supplier(supplier_code=code or f"SUP-{uuid.uuid4().hex[:6]}", name="Test Supplier")
        db.add(supplier)
        db.commit()
        return supplier

    return _make


@pytest.fixture
def make_customer(db):
    def _make(code: str | None = None, **fields) -> Customer:
        customer = Customer(
            customer_code=code or f"C-{uuid.uuid4().hex[:8]}",
            customer_type=fields.pop("customer_type", "BUSINESS"),
            company_name=fields.pop("company_name", "Test Customer Ltd"),
            **fields,
        )
        db.add(customer)
        db.commit()
        return customer

    return _make


@pytest.fixture
def make_product(db):
    def _make(code: str | None = None, unit_price: str = "25.00", quantity: int = 10, **fields) -> Product:
        product = Product(
            product_code=code or f"P-{uuid.uuid4().hex[:8]}",
            name=fields.pop("name", "Test Product"),
            unit_price=Decimal(unit_price),
            cost_price=Decimal(fields.pop("cost_price", "10.00")),
            inventory=[Inventory(location_code=DEFAULT_LOCATION_CODE, quantity_on_hand=quantity)],
            **fields,
        )
        db.add(product)
        db.commit()
        return product

    return _make
