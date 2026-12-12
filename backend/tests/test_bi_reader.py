"""The Power BI reader role (power-bi/create_bi_reader.sql) can read bi and nothing else.

Role creation is transactional in PostgreSQL, so the script runs inside a
transaction that is rolled back: no role is left behind in the cluster.
"""
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.session import engine

SCRIPT = Path(__file__).resolve().parents[2] / "power-bi" / "create_bi_reader.sql"


def run_script(conn) -> None:
    """Send the file as psql would: no parameters, so `%I` in format() is left alone."""
    cursor = conn.connection.cursor()
    cursor.execute(SCRIPT.read_text(encoding="utf-8"))
    cursor.close()


@pytest.fixture
def reader():
    with engine.connect() as conn:
        if conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'nexasales_bi'")).first():
            pytest.skip("nexasales_bi already exists in this cluster; not touching it")
        if not conn.execute(text("SELECT rolsuper OR rolcreaterole FROM pg_roles WHERE rolname = current_user")).scalar():
            pytest.skip("the test user cannot create roles")
        conn.rollback()  # end the checks above; the script gets a transaction of its own
        transaction = conn.begin()
        try:
            run_script(conn)
            yield conn
        finally:
            transaction.rollback()


def denied(conn, sql: str) -> bool:
    savepoint = conn.begin_nested()
    try:
        conn.execute(text(sql))
    except DBAPIError as exc:
        savepoint.rollback()
        return "permission denied" in str(exc.orig) or "read-only transaction" in str(exc.orig)
    savepoint.rollback()
    return False


def test_reader_sees_only_the_bi_views(reader):
    reader.execute(text("SET LOCAL ROLE nexasales_bi"))
    assert reader.execute(text("SELECT COUNT(*) FROM bi.fact_orders")).scalar() == 0
    assert reader.execute(text("SELECT COUNT(*) FROM bi.dim_date")).scalar() > 0
    assert denied(reader, "SELECT * FROM public.users")
    assert denied(reader, "SELECT * FROM public.orders")
    assert denied(reader, "SELECT * FROM public.audit_logs")
    assert denied(reader, "CREATE TABLE bi.sneaky (id int)")


def test_reader_sessions_are_read_only(reader):
    setting = reader.execute(
        text("SELECT unnest(setconfig) FROM pg_db_role_setting s JOIN pg_roles r ON r.oid = s.setrole WHERE r.rolname = 'nexasales_bi'")
    ).scalars().all()
    assert "default_transaction_read_only=on" in setting


def test_script_is_idempotent(reader):
    run_script(reader)
    assert reader.execute(text("SELECT COUNT(*) FROM pg_roles WHERE rolname = 'nexasales_bi'")).scalar() == 1
