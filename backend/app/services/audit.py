"""Audit trail: who changed which business record, when, and how.

Every request that runs as an authenticated user (or through the public
registration and login endpoints) stores an *audit context* on its database
session. A SQLAlchemy ``after_flush`` hook then writes one ``audit_logs`` row
per created, changed or deleted business record, in the same transaction as
the change itself: a rolled-back request leaves no audit trace, and a
committed change always has one.

Sessions without an audit context (seed scripts, test fixtures, migrations)
are not audited.

What is recorded
----------------
- CREATE: the new record's column values.
- UPDATE: only the columns that changed, before and after.
- DELETE: the record's column values before deletion.

Secrets are never recorded: ``password_hash`` is always left out, and so are
the bookkeeping timestamps ``created_at`` and ``updated_at``.

Stock levels, stock ledger rows, order lines and role assignments are not
audited row by row: the inventory ledger already records every stock change
with its author, order lines change together with their order, and role
changes are recorded as ROLE_ASSIGNED / ROLE_REVOKED events on the user.
"""
import enum
import uuid
from datetime import date, datetime, time
from decimal import Decimal

from fastapi import Request
from sqlalchemy import event, inspect, insert
from sqlalchemy.orm import Session

from app.models.audit import AuditLog

AUDIT_INFO_KEY = "audit"

AUDITED_TABLES = frozenset(
    {
        "users",
        "customers",
        "customer_addresses",
        "categories",
        "suppliers",
        "products",
        "orders",
        "payments",
        "departments",
        "employees",
        "sales_targets",
    }
)

EXCLUDED_FIELDS = frozenset({"password_hash", "created_at", "updated_at"})

ACTION_CREATE = "CREATE"
ACTION_UPDATE = "UPDATE"
ACTION_DELETE = "DELETE"
ACTION_LOGIN = "LOGIN"
ACTION_LOGIN_FAILED = "LOGIN_FAILED"
ACTION_LOGOUT = "LOGOUT"
# Role assignments are rows of user_roles, which is not audited row by row;
# these events record them on the user instead (resource_type "users").
ACTION_ROLE_ASSIGNED = "ROLE_ASSIGNED"
ACTION_ROLE_REVOKED = "ROLE_REVOKED"
ACTION_REFRESH_TOKEN_REUSED = "REFRESH_TOKEN_REUSED"

ACTIONS = (
    ACTION_CREATE,
    ACTION_UPDATE,
    ACTION_DELETE,
    ACTION_LOGIN,
    ACTION_LOGIN_FAILED,
    ACTION_LOGOUT,
    ACTION_ROLE_ASSIGNED,
    ACTION_ROLE_REVOKED,
    ACTION_REFRESH_TOKEN_REUSED,
)

MAX_USER_AGENT_LENGTH = 500


def client_details(request: Request | None) -> dict:
    """The caller's IP address and user agent, trimmed to the column sizes."""
    if request is None:
        return {"ip_address": None, "user_agent": None}
    host = request.client.host if request.client else None
    agent = request.headers.get("user-agent")
    return {
        "ip_address": host[:45] if host else None,
        "user_agent": agent[:MAX_USER_AGENT_LENGTH] if agent else None,
    }


def set_audit_context(db: Session, user_id: uuid.UUID | None, request: Request | None) -> None:
    """Attribute every change made through this session to the given user."""
    db.info[AUDIT_INFO_KEY] = {"user_id": user_id, **client_details(request)}


def record_event(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: uuid.UUID | None = None,
    new_values: dict | None = None,
) -> None:
    """Write an audit row for something that is not a record change (a login).

    Uses the session's audit context for the actor, IP and user agent. The
    caller commits.
    """
    context = db.info.get(AUDIT_INFO_KEY) or {}
    db.add(
        AuditLog(
            user_id=context.get("user_id"),
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            new_values=new_values,
            ip_address=context.get("ip_address"),
            user_agent=context.get("user_agent"),
        )
    )


def _json_value(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (uuid.UUID, Decimal)):
        return str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, enum.Enum):
        return _json_value(value.value)
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    return str(value)


def _column_keys(state) -> list[str]:
    return [
        attribute.key
        for attribute in state.mapper.column_attrs
        if attribute.key not in EXCLUDED_FIELDS
    ]


def _loaded_values(state) -> dict:
    """Column values already in memory; never triggers a database load."""
    loaded = state.dict
    return {key: _json_value(loaded[key]) for key in _column_keys(state) if key in loaded}


def _changed_values(state) -> tuple[dict, dict]:
    old_values: dict = {}
    new_values: dict = {}
    for key in _column_keys(state):
        history = state.attrs[key].history
        if not history.added and not history.deleted:
            continue
        before = history.deleted[0] if history.deleted else None
        after = history.added[0] if history.added else None
        if before == after:
            continue
        old_values[key] = _json_value(before)
        new_values[key] = _json_value(after)
    return old_values, new_values


def _resource_id(state):
    value = state.dict.get("id")
    return value if isinstance(value, uuid.UUID) else None


@event.listens_for(Session, "after_flush")
def _record_changes(session: Session, flush_context) -> None:
    context = session.info.get(AUDIT_INFO_KEY)
    if context is None:
        return

    rows = []

    def add_row(state, action, old_values, new_values):
        rows.append(
            {
                "id": uuid.uuid4(),
                "user_id": context.get("user_id"),
                "action": action,
                "resource_type": state.mapper.local_table.name,
                "resource_id": _resource_id(state),
                "old_values": old_values,
                "new_values": new_values,
                "ip_address": context.get("ip_address"),
                "user_agent": context.get("user_agent"),
            }
        )

    for obj in session.new:
        state = inspect(obj)
        if state.mapper.local_table.name in AUDITED_TABLES:
            add_row(state, ACTION_CREATE, None, _loaded_values(state))

    for obj in session.dirty:
        state = inspect(obj)
        if state.mapper.local_table.name not in AUDITED_TABLES:
            continue
        old_values, new_values = _changed_values(state)
        if new_values or old_values:
            add_row(state, ACTION_UPDATE, old_values, new_values)

    for obj in session.deleted:
        state = inspect(obj)
        if state.mapper.local_table.name in AUDITED_TABLES:
            add_row(state, ACTION_DELETE, _loaded_values(state), None)

    if rows:
        # Written straight through the flush's connection, so the rows join
        # the same transaction without starting another flush.
        session.connection().execute(insert(AuditLog.__table__), rows)
