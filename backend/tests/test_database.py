"""PostgreSQL integration and reliability tests.

Covers the connection and session lifecycle, the Alembic migrations, the
seeded reference data, behaviour when the database is unreachable, global
database error handling, persistence and configuration safety.

Everything runs against the isolated test database configured in conftest.py.
"""
import logging
import uuid
from decimal import Decimal

import pytest
from alembic import command
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, settings
from app.db import session as session_module
from app.db.errors import money_out, to_money
from app.db.session import SessionLocal, check_database_connection, engine, get_db
from app.main import app
from app.models import Customer, Permission, Role, RolePermission
from conftest import alembic_config

API = settings.API_V1_PREFIX
UNAVAILABLE = {
    "success": False,
    "message": "Database is temporarily unavailable. Please try again later.",
    "data": None,
}

EXPECTED_TABLES = {
    "users", "roles", "permissions", "user_roles", "role_permissions",
    "customers", "customer_addresses",
    "categories", "suppliers", "products", "inventory", "inventory_transactions",
    "orders", "order_items", "payments",
    "departments", "employees", "sales_targets",
    "audit_logs",
    # Added Day 19: CSV import runs.
    "import_batches",
    # Added Day 30: sign-in sessions.
    "refresh_tokens",
}


# --------------------------------------------------------------------------- #
# Connection and session lifecycle
# --------------------------------------------------------------------------- #

def test_database_connection_is_available():
    assert check_database_connection() is True


def test_connected_to_the_isolated_test_database():
    with engine.connect() as conn:
        name = conn.execute(text("SELECT current_database()")).scalar_one()

    assert name.endswith("_test")
    assert name != "nexasales_db"


def test_get_db_yields_a_working_session_and_closes_it():
    dependency = get_db()
    db = next(dependency)
    assert db.execute(text("SELECT 1")).scalar_one() == 1
    assert db.in_transaction()

    with pytest.raises(StopIteration):
        next(dependency)

    # close() ends the transaction and returns the connection to the pool.
    assert not db.in_transaction()


def test_get_db_rolls_back_when_the_request_fails(db):
    dependency = get_db()
    request_session = next(dependency)
    request_session.add(Customer(customer_code="ROLLBACK-1", customer_type="BUSINESS", company_name="X"))
    request_session.flush()  # written inside the transaction, not committed

    with pytest.raises(RuntimeError):
        dependency.throw(RuntimeError("request failed"))

    assert db.scalar(select(func.count()).select_from(Customer)) == 0


def test_data_persists_across_sessions():
    with SessionLocal() as first:
        first.add(Customer(customer_code="PERSIST-1", customer_type="BUSINESS", company_name="Kept Ltd"))
        first.commit()

    with SessionLocal() as second:
        stored = second.scalar(select(Customer).where(Customer.customer_code == "PERSIST-1"))

    assert stored is not None
    assert stored.company_name == "Kept Ltd"
    assert isinstance(stored.id, uuid.UUID)
    assert stored.created_at is not None and stored.created_at.tzinfo is not None


def test_data_created_through_api_survives_an_application_restart(admin_headers):
    with TestClient(app) as first_run:
        created = first_run.post(
            f"{API}/customers",
            json={"customer_code": "RESTART-1", "customer_type": "BUSINESS", "company_name": "Durable Ltd"},
            headers=admin_headers,
        )
        assert created.status_code == 201
    # Leaving the context runs the shutdown hook, which disposes the pool.

    with TestClient(app) as second_run:
        fetched = second_run.get(f"{API}/customers/{created.json()['data']['id']}", headers=admin_headers)

    assert fetched.status_code == 200
    assert fetched.json()["data"]["company_name"] == "Durable Ltd"


# --------------------------------------------------------------------------- #
# Alembic migrations and seeded data
# --------------------------------------------------------------------------- #

def test_database_is_at_the_latest_migration():
    head = ScriptDirectory.from_config(alembic_config()).get_current_head()

    with engine.connect() as conn:
        current = MigrationContext.configure(conn).get_current_revision()

    assert current == head


def test_models_and_migrations_have_no_drift():
    # Raises if autogenerate would produce any new operation.
    command.check(alembic_config())


def test_all_designed_tables_exist():
    tables = set(inspect(engine).get_table_names()) - {"alembic_version"}

    assert tables == EXPECTED_TABLES


def test_order_number_sequence_exists():
    with engine.connect() as conn:
        exists = conn.execute(text("SELECT to_regclass('public.order_number_seq') IS NOT NULL")).scalar_one()

    assert exists is True


def test_seeded_roles_and_permission_counts(db):
    counts = dict(
        db.execute(
            select(Role.name, func.count(RolePermission.permission_id))
            .join(RolePermission, RolePermission.role_id == Role.id)
            .group_by(Role.name)
        ).all()
    )

    # Day 16 added employee:* and target:* (8 permissions).
    assert counts == {"ADMIN": 20, "MANAGER": 15, "SALES": 9, "ANALYST": 5}
    assert db.scalar(select(func.count()).select_from(Permission)) == 20


def test_migrations_downgrade_and_upgrade_cleanly():
    config = alembic_config()
    engine.dispose()  # no pooled connection may hold locks on the tables

    command.downgrade(config, "base")
    try:
        remaining = set(inspect(create_engine(config.attributes["database_url"])).get_table_names())
        assert remaining <= {"alembic_version"}
    finally:
        command.upgrade(config, "head")

    assert set(inspect(engine).get_table_names()) - {"alembic_version"} == EXPECTED_TABLES
    with SessionLocal() as db:
        assert set(db.scalars(select(Role.name))) == {"ADMIN", "MANAGER", "SALES", "ANALYST"}


# --------------------------------------------------------------------------- #
# Database constraints are enforced by PostgreSQL itself
# --------------------------------------------------------------------------- #

def test_database_rejects_duplicate_customer_codes(db):
    db.add(Customer(customer_code="DUP-1", customer_type="BUSINESS", company_name="A"))
    db.commit()
    db.add(Customer(customer_code="DUP-1", customer_type="BUSINESS", company_name="B"))

    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_database_rejects_invalid_customer_type(db):
    db.add(Customer(customer_code="BAD-TYPE", customer_type="ALIEN", company_name="A"))

    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


# --------------------------------------------------------------------------- #
# Behaviour when PostgreSQL is unreachable
# --------------------------------------------------------------------------- #

@pytest.fixture
def database_down(monkeypatch):
    """Point the application at a port where no database listens."""
    unreachable = create_engine(
        settings.database_url.set(host="127.0.0.1", port=1),
        connect_args={"connect_timeout": 2},
        pool_pre_ping=True,
    )
    monkeypatch.setattr(session_module, "engine", unreachable)
    monkeypatch.setattr(session_module, "SessionLocal", sessionmaker(bind=unreachable))
    yield
    unreachable.dispose()


def test_health_endpoint_reports_database_connected(client):
    response = client.get(f"{API}/health/database")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "database": "connected"}


def test_health_endpoint_reports_database_unavailable(client, database_down):
    response = client.get(f"{API}/health/database")

    assert response.status_code == 503
    assert response.json() == {"status": "unhealthy", "database": "unavailable"}


def test_basic_health_endpoint_still_works_when_database_is_down(client, database_down):
    assert client.get(f"{API}/health").status_code == 200


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/customers"), ("GET", "/products"), ("GET", "/orders"), ("GET", "/auth/me")],
)
def test_api_returns_503_json_when_database_is_down(admin_headers, database_down, method, path):
    response = TestClient(app, raise_server_exceptions=False).request(method, f"{API}{path}", headers=admin_headers)

    assert response.status_code == 503
    assert response.json() == UNAVAILABLE


def test_login_returns_503_when_database_is_down(database_down):
    response = TestClient(app, raise_server_exceptions=False).post(
        f"{API}/auth/login", json={"email": "someone@example.com", "password": "Test-Only-Passw0rd!"}
    )

    assert response.status_code == 503
    assert response.json() == UNAVAILABLE


def test_database_outage_is_logged_without_credentials(admin_headers, database_down, caplog):
    with caplog.at_level(logging.ERROR, logger="nexasales"):
        TestClient(app, raise_server_exceptions=False).get(f"{API}/customers", headers=admin_headers)

    assert "Database unavailable during GET" in caplog.text
    assert "OperationalError" in caplog.text
    password = settings.database_url.password
    if password:
        assert password not in caplog.text


def test_application_recovers_when_database_returns(client, admin_headers, monkeypatch):
    unreachable = create_engine(settings.database_url.set(host="127.0.0.1", port=1), connect_args={"connect_timeout": 2})
    with monkeypatch.context() as patch:
        patch.setattr(session_module, "SessionLocal", sessionmaker(bind=unreachable))
        failing = TestClient(app, raise_server_exceptions=False)
        assert failing.get(f"{API}/customers", headers=admin_headers).status_code == 503
    unreachable.dispose()

    assert client.get(f"{API}/customers", headers=admin_headers).status_code == 200


def test_check_database_connection_returns_false_instead_of_raising(database_down):
    assert check_database_connection() is False


# --------------------------------------------------------------------------- #
# Global database error handlers
# --------------------------------------------------------------------------- #

@pytest.fixture
def raising_route(monkeypatch):
    """A temporary route that raises the given exception; removed afterwards."""
    added = []

    def add(exc: Exception) -> str:
        path = f"/__test_db_errors__/{uuid.uuid4().hex}"

        def endpoint():
            raise exc

        app.add_api_route(path, endpoint, methods=["GET"])
        added.append(app.router.routes[-1])
        return path

    monkeypatch.setattr(app, "openapi_schema", None)
    yield add
    for route in added:
        app.router.routes.remove(route)


def _real_db_error(statement: str) -> Exception:
    """Run a failing statement against PostgreSQL and return the real exception."""
    with engine.connect() as conn:
        try:
            conn.execute(text(statement))
        except Exception as exc:  # noqa: BLE001 - captured for the test
            return exc
    raise AssertionError("statement did not fail")


@pytest.mark.parametrize(
    ("statement", "status", "message"),
    [
        pytest.param(
            "INSERT INTO roles (name) VALUES ('ADMIN')",
            409, "The request conflicts with existing data", id="unique-violation-409",
        ),
        pytest.param(
            "SELECT 'not-a-number'::integer",
            422, "The request contains a value the database cannot store", id="data-error-422",
        ),
        pytest.param(
            "SELECT * FROM table_that_does_not_exist",
            500, "An unexpected database error occurred", id="programming-error-500",
        ),
    ],
)
def test_unhandled_database_errors_return_safe_json(raising_route, statement, status, message):
    path = raising_route(_real_db_error(statement))

    response = TestClient(app, raise_server_exceptions=False).get(path)

    assert response.status_code == status
    assert response.json() == {"success": False, "message": message, "data": None}
    # Neither SQL nor driver details reach the client.
    assert "INSERT" not in response.text and "psycopg" not in response.text


def test_operational_error_returns_503(raising_route):
    path = raising_route(OperationalError("SELECT 1", {}, Exception("connection refused")))

    response = TestClient(app, raise_server_exceptions=False).get(path)

    assert response.status_code == 503
    assert response.json() == UNAVAILABLE


# --------------------------------------------------------------------------- #
# Configuration safety
# --------------------------------------------------------------------------- #

@pytest.fixture
def clean_settings_env(monkeypatch):
    """Build Settings only from explicit arguments, not from .env or the environment."""
    for name in ("DATABASE_URL", "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD", "DEBUG"):
        monkeypatch.delenv(name, raising=False)

    def build(**values) -> Settings:
        return Settings(_env_file=None, JWT_SECRET_KEY="test-only-secret", **values)

    return build


def test_debug_is_off_by_default(clean_settings_env):
    assert Settings.model_fields["DEBUG"].default is False
    assert clean_settings_env().DEBUG is False


def test_database_url_is_built_from_db_settings(clean_settings_env):
    built = clean_settings_env(DB_HOST="db.internal", DB_PORT=6543, DB_NAME="sales", DB_USER="app")

    url = built.database_url
    assert (url.drivername, url.host, url.port, url.database, url.username) == (
        "postgresql+psycopg", "db.internal", 6543, "sales", "app",
    )


def test_special_characters_in_password_are_escaped(clean_settings_env):
    password = "p@ss:w/rd%#?"  # test-only value
    built = clean_settings_env(DB_PASSWORD=password)

    assert built.database_url.password == password
    rendered = built.database_url.render_as_string(hide_password=False)
    assert "p%40ss%3Aw%2Frd%25%23%3F@" in rendered


def test_safe_url_and_settings_repr_hide_the_password(clean_settings_env):
    password = "Very-Secret-Test-Value-123"  # test-only value
    built = clean_settings_env(DB_PASSWORD=password)

    assert password not in built.database_url_safe
    assert "***" in built.database_url_safe
    assert password not in repr(built)
    assert password not in str(built.model_dump())


def test_database_url_setting_takes_precedence(clean_settings_env):
    built = clean_settings_env(
        DATABASE_URL="postgresql+psycopg://u:pw@example.org:5555/other_db", DB_NAME="ignored"
    )

    assert built.database_url.database == "other_db"
    assert "pw" not in built.database_url_safe


# --------------------------------------------------------------------------- #
# Money helpers
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    ("value", "expected"),
    [("0.125", "0.13"), ("0.124", "0.12"), ("0.1", "0.10"), ("2.675", "2.68"), ("3", "3.00"), ("-0.005", "-0.01")],
)
def test_to_money_rounds_half_up_to_cents(value, expected):
    assert str(to_money(Decimal(value))) == expected


def test_money_out_returns_float():
    assert money_out(to_money(Decimal("19.99"))) == 19.99
    assert money_out(None) is None
