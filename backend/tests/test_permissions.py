"""Role-based access control tests across the Customer, Product and Order APIs.

Roles, permissions and user-role assignments live in PostgreSQL. The roles
are seeded by the Alembic migration; users and their role assignments are
created per test (see conftest.py). Each test starts with one customer,
product and order inserted directly through the ORM, so that seeding never
depends on the rules under test and a 404 can never hide a 403.

The expected rules below mirror the require_role() dependencies in
app/api/customers.py, app/api/products.py and app/api/orders.py.
"""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import cli
from app.core.config import settings
from app.core.permissions import (
    check_user_role,
    get_user_permission_names,
    get_user_role_names,
    require_role,
)
from app.core.security import create_access_token
from app.main import app
from app.models import Customer, Order, OrderItem, Permission, Product, Role, RolePermission, User
from app.models.organization import Department, Employee, SalesTarget


API = settings.API_V1_PREFIX
FORBIDDEN_DETAIL = "You do not have permission to access this resource"
INVALID_TOKEN_DETAIL = "Invalid or expired authentication token"

ALL_ROLES = ["ADMIN", "MANAGER", "SALES", "ANALYST"]
ACTIONS = ["list", "get", "create", "update", "delete"]
SUCCESS_STATUS = {"list": 200, "get": 200, "create": 201, "update": 200, "delete": 200}

# Expected authorization rules: resource -> action -> roles that are allowed.
RULES = {
    "customers": {
        "list": {"ADMIN", "MANAGER", "SALES", "ANALYST"},
        "get": {"ADMIN", "MANAGER", "SALES", "ANALYST"},
        "create": {"ADMIN", "MANAGER", "SALES"},
        "update": {"ADMIN", "MANAGER", "SALES"},
        "delete": {"ADMIN"},
    },
    "products": {
        "list": {"ADMIN", "MANAGER", "SALES", "ANALYST"},
        "get": {"ADMIN", "MANAGER", "SALES", "ANALYST"},
        "create": {"ADMIN", "MANAGER"},
        "update": {"ADMIN", "MANAGER"},
        "delete": {"ADMIN"},
    },
    "orders": {
        "list": {"ADMIN", "MANAGER", "SALES", "ANALYST"},
        "get": {"ADMIN", "MANAGER", "SALES", "ANALYST"},
        "create": {"ADMIN", "MANAGER", "SALES"},
        "update": {"ADMIN", "MANAGER", "SALES"},
        "delete": {"ADMIN"},
    },
    # Added Day 16. Departments use the same rules as employees.
    "employees": {
        "list": {"ADMIN", "MANAGER", "SALES", "ANALYST"},
        "get": {"ADMIN", "MANAGER", "SALES", "ANALYST"},
        "create": {"ADMIN", "MANAGER"},
        "update": {"ADMIN", "MANAGER"},
        "delete": {"ADMIN"},
    },
    "sales-targets": {
        "list": {"ADMIN", "MANAGER", "SALES", "ANALYST"},
        "get": {"ADMIN", "MANAGER", "SALES", "ANALYST"},
        "create": {"ADMIN", "MANAGER"},
        "update": {"ADMIN", "MANAGER"},
        "delete": {"ADMIN"},
    },
}
# Permission resource name (permissions.resource) for each RULES key.
PERMISSION_RESOURCE = {
    "customers": "customer",
    "products": "product",
    "orders": "order",
    "employees": "employee",
    "sales-targets": "target",
}

client = TestClient(app)


# --------------------------------------------------------------------------- #
# Seed records and request bodies
# --------------------------------------------------------------------------- #

@pytest.fixture
def seeded(db, make_customer, make_product):
    """One customer, one product (not on any order) and one order.

    Deleting the seeded customer or product would be refused with 409 while an
    order references them, so the order uses a separate customer and product.
    """
    customer = make_customer("CUST-001", email="buyer@acme.example.com")
    product = make_product("PRD-001")
    order_customer = make_customer("CUST-ORD")
    order_product = make_product("PRD-ORD")
    order = Order(
        order_number="ORD-SEED",
        customer_id=order_customer.id,
        subtotal=Decimal("50.00"),
        total_amount=Decimal("50.00"),
        shipping_address="1 Market Street, Springfield",
        billing_address="1 Market Street, Springfield",
        items=[
            OrderItem(
                product_id=order_product.id,
                position=1,
                quantity=2,
                unit_price=Decimal("25.00"),
                line_total=Decimal("50.00"),
            )
        ],
    )
    db.add(order)
    # The department keeps an employee, so only the employee and target are deleted.
    department = Department(name="Sales")
    employee = Employee(
        employee_code="EMP-001",
        department=department,
        first_name="Dana",
        last_name="Seller",
        email="dana@example.com",
        hire_date=date(2024, 1, 15),
    )
    db.add_all([department, employee])
    db.flush()
    target = SalesTarget(department_id=department.id, target_period=date(2026, 1, 1), target_amount=Decimal("1000.00"))
    db.add(target)
    db.commit()
    return {
        "customers": customer.id,
        "products": product.id,
        "orders": order.id,
        "employees": employee.id,
        "sales-targets": target.id,
        "department": department.id,
        "order_customer": order_customer.id,
        "order_product": order_product.id,
    }


def customer_payload(code: str = "CUST-002", company_name: str = "Acme Corporation") -> dict:
    return {
        "customer_code": code,
        "customer_type": "BUSINESS",
        "company_name": company_name,
        "email": "buyer@acme.example.com",
    }


def product_payload(code: str = "PRD-002", unit_price: float = 25.0) -> dict:
    return {
        "product_code": code,
        "name": "Thermal Label Printer",
        "unit_price": unit_price,
        "cost_price": 15.0,
        "quantity_on_hand": 10,
        "is_active": True,
    }


def order_payload(seeded: dict, quantity: int = 2) -> dict:
    return {
        "customer_id": str(seeded["order_customer"]),
        "items": [{"product_id": str(seeded["order_product"]), "quantity": quantity, "unit_price": 25.0}],
        "shipping_address": "1 Market Street, Springfield",
        "billing_address": "1 Market Street, Springfield",
    }


# "create" adds a second record; "update" changes the seeded one, keeping its
# own code so that no 409 can occur.
def employee_payload(seeded: dict, code: str = "EMP-002", email: str = "sam@example.com", job_title: str | None = None) -> dict:
    return {
        "employee_code": code,
        "department_id": str(seeded["department"]),
        "first_name": "Sam",
        "last_name": "Seller",
        "email": email,
        "job_title": job_title,
        "hire_date": "2024-03-01",
    }


def target_payload(seeded: dict, amount: str = "500.00") -> dict:
    return {"department_id": str(seeded["department"]), "target_period": "2026-02-01", "target_amount": amount}


CREATE_BODY = {
    "customers": lambda s: customer_payload("CUST-002"),
    "products": lambda s: product_payload("PRD-002"),
    "orders": lambda s: order_payload(s),
    "employees": lambda s: employee_payload(s),
    "sales-targets": lambda s: target_payload(s),
}
UPDATE_BODY = {
    "customers": lambda s: customer_payload("CUST-001", company_name="Changed Ltd"),
    "products": lambda s: product_payload("PRD-001", unit_price=99.0),
    "orders": lambda s: order_payload(s, quantity=7),
    "employees": lambda s: employee_payload(s, "EMP-001", "dana@example.com", job_title="Team Lead"),
    "sales-targets": lambda s: {"department_id": str(s["department"]), "target_period": "2026-01-01", "target_amount": "1500.00"},
}


def send(resource: str, action: str, seeded: dict, headers: dict | None = None):
    base = f"{API}/{resource}"
    record = f"{base}/{seeded[resource]}"
    kwargs = {"headers": headers or {}}
    if action == "list":
        return client.get(base, **kwargs)
    if action == "get":
        return client.get(record, **kwargs)
    if action == "create":
        return client.post(base, json=CREATE_BODY[resource](seeded), **kwargs)
    if action == "update":
        return client.put(record, json=UPDATE_BODY[resource](seeded), **kwargs)
    if action == "delete":
        return client.delete(record, **kwargs)
    raise ValueError(action)


def snapshot(db, resource: str) -> list:
    """Everything a request could change for one resource, as plain values."""
    db.expire_all()
    if resource == "customers":
        rows = db.scalars(select(Customer).order_by(Customer.customer_code))
        return [(c.id, c.customer_code, c.company_name) for c in rows]
    if resource == "products":
        rows = db.scalars(select(Product).order_by(Product.product_code))
        return [(p.id, p.product_code, p.unit_price) for p in rows]
    if resource == "employees":
        rows = db.scalars(select(Employee).order_by(Employee.employee_code))
        return [(e.id, e.employee_code, e.job_title) for e in rows]
    if resource == "sales-targets":
        rows = db.scalars(select(SalesTarget).order_by(SalesTarget.target_period))
        return [(t.id, t.target_period, t.target_amount) for t in rows]
    rows = db.scalars(select(Order).order_by(Order.order_number))
    return [(o.id, o.total_amount, [(i.product_id, i.quantity) for i in o.items]) for o in rows]


def token_headers(subject, **claims) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token({'sub': str(subject), **claims})}"}


# --------------------------------------------------------------------------- #
# Seeded roles and permissions
# --------------------------------------------------------------------------- #

def test_seeded_roles_exist(db):
    assert set(db.scalars(select(Role.name))) == set(ALL_ROLES)


def test_seeded_permission_grants_match_rules(db):
    """The permissions table documents the same rules that require_role() enforces."""
    rows = db.execute(
        select(Role.name, Permission.resource, Permission.action)
        .join(RolePermission, RolePermission.role_id == Role.id)
        .join(Permission, Permission.id == RolePermission.permission_id)
    ).all()
    rules_key = {name: key for key, name in PERMISSION_RESOURCE.items()}
    granted = {(role, rules_key[resource], action) for role, resource, action in rows}

    action_for = {"list": "read", "get": "read", "create": "create", "update": "update", "delete": "delete"}
    expected = {
        (role, resource, action_for[action])
        for resource, actions in RULES.items()
        for action, roles in actions.items()
        for role in roles
    }
    assert granted == expected


# --------------------------------------------------------------------------- #
# Full role matrix across customers, products and orders
# --------------------------------------------------------------------------- #

MATRIX_CASES = [
    pytest.param(resource, action, role, id=f"{role}-{action}-{resource}")
    for role in ALL_ROLES
    for resource in RULES
    for action in ACTIONS
]


@pytest.mark.parametrize(("resource", "action", "role"), MATRIX_CASES)
def test_role_access_matrix(seeded, headers_for_role, db, resource, action, role):
    allowed = role in RULES[resource][action]
    before = snapshot(db, resource)

    response = send(resource, action, seeded, headers_for_role(role))

    if allowed:
        assert response.status_code == SUCCESS_STATUS[action], response.text
        assert response.json()["success"] is True
    else:
        assert response.status_code == 403, response.text
        assert response.json()["detail"] == FORBIDDEN_DETAIL
        # A forbidden request must have no side effects.
        assert snapshot(db, resource) == before


@pytest.mark.parametrize(
    ("resource", "action"),
    [(r, a) for r in RULES for a in ("create", "update", "delete")],
)
def test_allowed_writes_really_change_data(seeded, headers_for_role, db, resource, action):
    allowed_role = sorted(RULES[resource][action], key=ALL_ROLES.index)[-1]
    before = snapshot(db, resource)

    response = send(resource, action, seeded, headers_for_role(allowed_role))

    assert response.status_code == SUCCESS_STATUS[action]
    after = snapshot(db, resource)
    if action == "create":
        assert len(after) == len(before) + 1
    elif action == "update":
        assert after != before and len(after) == len(before)
    else:
        assert seeded[resource] not in [row[0] for row in after]


# --------------------------------------------------------------------------- #
# ANALYST is read-only everywhere
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("resource", RULES)
def test_analyst_is_read_only(seeded, headers_for_role, db, resource):
    headers = headers_for_role("ANALYST")
    before = snapshot(db, resource)

    statuses = {action: send(resource, action, seeded, headers).status_code for action in ACTIONS}

    assert statuses == {"list": 200, "get": 200, "create": 403, "update": 403, "delete": 403}
    assert snapshot(db, resource) == before


# --------------------------------------------------------------------------- #
# Users without a role -> 403
# --------------------------------------------------------------------------- #

NO_ROLE_CASES = [
    pytest.param(resource, action, id=f"{action}-{resource}")
    for resource in RULES
    for action in ACTIONS
]


@pytest.mark.parametrize(("resource", "action"), NO_ROLE_CASES)
def test_user_without_role_gets_403(seeded, no_role_headers, db, resource, action):
    before = snapshot(db, resource)

    response = send(resource, action, seeded, no_role_headers)

    assert response.status_code == 403
    assert response.json()["detail"] == FORBIDDEN_DETAIL
    assert snapshot(db, resource) == before


@pytest.fixture
def inactive_admin_role(db):
    """Deactivate the seeded ADMIN role for one test and always restore it."""
    role = db.scalar(select(Role).where(Role.name == "ADMIN"))
    role.is_active = False
    db.commit()
    try:
        yield role
    finally:
        role.is_active = True
        db.commit()


def test_inactive_role_grants_nothing(seeded, admin_headers, inactive_admin_role):
    for resource in RULES:
        for action in ACTIONS:
            assert send(resource, action, seeded, admin_headers).status_code == 403, (resource, action)


def test_admin_role_is_restored_after_deactivation_test(seeded, admin_headers, db):
    assert db.scalar(select(Role.is_active).where(Role.name == "ADMIN")) is True
    assert send("customers", "delete", seeded, admin_headers).status_code == 200


# --------------------------------------------------------------------------- #
# Requests without valid tokens -> 401
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(("resource", "action"), NO_ROLE_CASES)
def test_request_without_token_gets_401(seeded, db, resource, action):
    before = snapshot(db, resource)

    response = send(resource, action, seeded)

    assert response.status_code == 401
    assert snapshot(db, resource) == before


@pytest.mark.parametrize(("resource", "action"), NO_ROLE_CASES)
def test_expired_admin_token_gets_401(seeded, admin, resource, action):
    expired = jwt.encode(
        {"sub": str(admin.id), "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = send(resource, action, seeded, {"Authorization": f"Bearer {expired}"})

    assert response.status_code == 401
    assert response.json()["detail"] == INVALID_TOKEN_DETAIL


@pytest.mark.parametrize("sub", ["abc", "1", "1.0", ""])
def test_validly_signed_token_with_non_uuid_subject_gets_401(seeded, sub):
    # Regression test: these used to crash require_role() with HTTP 500.
    headers = token_headers(sub)

    for resource in RULES:
        response = send(resource, "list", seeded, headers)
        assert response.status_code == 401, (resource, response.status_code)
        assert response.json()["detail"] == INVALID_TOKEN_DETAIL


def test_token_for_unknown_user_gets_401(seeded):
    response = send("customers", "list", seeded, token_headers(uuid.uuid4()))

    assert response.status_code == 401


def test_token_for_inactive_user_gets_403(seeded, make_user):
    user = make_user("ADMIN", is_active=False)

    response = send("customers", "list", seeded, user.headers)

    assert response.status_code == 403
    assert response.json()["detail"] == "User account is inactive"


# --------------------------------------------------------------------------- #
# Only ADMIN can delete
# --------------------------------------------------------------------------- #

def test_user_with_every_non_admin_role_cannot_delete_orders(seeded, make_user, db):
    headers = make_user("MANAGER", "SALES", "ANALYST").headers
    before = snapshot(db, "orders")

    response = send("orders", "delete", seeded, headers)

    assert response.status_code == 403
    assert snapshot(db, "orders") == before


@pytest.mark.parametrize("resource", RULES)
def test_delete_is_admin_only_on_every_resource(resource):
    assert RULES[resource]["delete"] == {"ADMIN"}


# --------------------------------------------------------------------------- #
# Role resolution behaviour
# --------------------------------------------------------------------------- #

def test_multiple_roles_grant_the_union_of_permissions(seeded, make_user):
    headers = make_user("ANALYST", "SALES").headers

    assert send("orders", "create", seeded, headers).status_code == 201  # from SALES
    assert send("products", "create", seeded, headers).status_code == 403  # neither role allows it
    assert send("customers", "delete", seeded, headers).status_code == 403


def test_role_changes_apply_to_existing_tokens_immediately(seeded, make_user, db):
    user = make_user("MANAGER")
    assert send("products", "update", seeded, user.headers).status_code == 200

    # Downgrade the same user; the existing token must lose write access at once.
    cli.revoke_role(db, user.email, "MANAGER")
    cli.assign_role(db, user.email, "ANALYST")

    assert send("products", "update", seeded, user.headers).status_code == 403
    assert send("products", "list", seeded, user.headers).status_code == 200


def test_role_claim_inside_token_is_ignored(seeded, make_user):
    # Roles come from the database, never from the token payload.
    user = make_user()

    response = send("customers", "delete", seeded, token_headers(user.id, roles=["ADMIN"], role="ADMIN"))

    assert response.status_code == 403


# --------------------------------------------------------------------------- #
# Unit tests for require_role(), check_user_role() and get_user_role_names()
# --------------------------------------------------------------------------- #

def test_require_role_returns_user_when_allowed(admin, db):
    user = {"sub": str(admin.id), "email": admin.email}

    assert require_role("ADMIN")(current_user=user, db=db) is user


def test_require_role_raises_403_when_not_allowed(make_user, db):
    user = make_user("ANALYST")

    with pytest.raises(HTTPException) as exc_info:
        require_role("ADMIN")(current_user={"sub": str(user.id)}, db=db)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == FORBIDDEN_DETAIL


def test_require_role_with_no_allowed_roles_denies_everyone(admin, db):
    with pytest.raises(HTTPException) as exc_info:
        require_role()(current_user={"sub": str(admin.id)}, db=db)

    assert exc_info.value.status_code == 403


@pytest.mark.parametrize("current_user", [{"sub": "not-a-uuid"}, {"sub": 1}, {}])
def test_require_role_raises_401_for_invalid_subject(db, current_user):
    with pytest.raises(HTTPException) as exc_info:
        require_role("ADMIN")(current_user=current_user, db=db)

    assert exc_info.value.status_code == 401
    assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}


@pytest.mark.parametrize(
    ("roles", "allowed", "expected"),
    [
        (["ADMIN"], ["ADMIN"], True),
        (["ADMIN"], ["MANAGER", "ADMIN"], True),
        (["ADMIN"], ["MANAGER"], False),
        (["ADMIN"], [], False),
        ([], ALL_ROLES, False),
        (["SALES", "ANALYST"], ["SALES"], True),
    ],
)
def test_check_user_role(make_user, db, roles, allowed, expected):
    user = make_user(*roles)

    assert check_user_role(db, user.id, allowed) is expected


def test_get_user_role_names_for_unknown_user_is_empty(db):
    assert get_user_role_names(db, uuid.uuid4()) == set()


# --------------------------------------------------------------------------- #
# Role administration CLI (app/cli.py)
# --------------------------------------------------------------------------- #

def test_cli_assign_show_and_revoke_role(make_user, db):
    user = make_user()

    assert cli.assign_role(db, user.email, "sales") == f"Assigned role SALES to {user.email}."
    assert cli.assign_role(db, user.email, "SALES") == f"{user.email} already has role SALES."
    assert cli.show_roles(db, user.email) == f"{user.email}: SALES"
    assert get_user_role_names(db, user.id) == {"SALES"}

    assert cli.revoke_role(db, user.email, "SALES") == f"Revoked role SALES from {user.email}."
    assert cli.revoke_role(db, user.email, "SALES") == f"{user.email} did not have role SALES."
    assert cli.show_roles(db, user.email) == f"{user.email}: no roles"


def test_cli_rejects_unknown_user_and_role(make_user, db):
    user = make_user()

    with pytest.raises(SystemExit, match="No user is registered"):
        cli.assign_role(db, "nobody@example.com", "ADMIN")
    with pytest.raises(SystemExit, match="Unknown role 'SUPERUSER'"):
        cli.assign_role(db, user.email, "SUPERUSER")
    assert get_user_role_names(db, user.id) == set()


def test_cli_list_roles(db):
    names = [line.split(":")[0] for line in cli.list_roles(db).splitlines()]

    assert names == sorted(ALL_ROLES)


def test_cli_main_grants_role_used_by_api(make_user, seeded, db, capsys):
    user = make_user()
    assert send("customers", "create", seeded, user.headers).status_code == 403

    assert cli.main(["assign-role", "--email", user.email, "--role", "MANAGER"]) == 0

    assert capsys.readouterr().out.strip() == f"Assigned role MANAGER to {user.email}."
    assert send("customers", "create", seeded, user.headers).status_code == 201
    assert db.get(User, user.id) is not None


# --------------------------------------------------------------------------- #
# /auth/me reports the roles and permissions the API enforces
# --------------------------------------------------------------------------- #

ME_URL = f"{API}/auth/me"
PERMISSION_ACTION = {"list": "read", "get": "read", "create": "create", "update": "update", "delete": "delete"}


def enforced_permissions(roles: set[str]) -> set[str]:
    """Permission names implied by RULES (the enforced matrix) for a set of roles."""
    return {
        f"{PERMISSION_RESOURCE[resource]}:{PERMISSION_ACTION[action]}"
        for resource, actions in RULES.items()
        for action, allowed in actions.items()
        if allowed & roles
    }


@pytest.mark.parametrize("role", ALL_ROLES)
def test_me_reports_roles_and_permissions_matching_enforcement(make_user, role):
    user = make_user(role)

    response = client.get(ME_URL, headers=user.headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["sub"] == str(user.id)
    assert data["first_name"] == "Test"
    assert data["last_name"].startswith("User")
    assert data["roles"] == [role]
    assert data["permissions"] == sorted(enforced_permissions({role}))


def test_me_permissions_for_several_roles_are_the_union(make_user):
    user = make_user("SALES", "ANALYST")

    data = client.get(ME_URL, headers=user.headers).json()["data"]

    assert data["roles"] == ["ANALYST", "SALES"]
    assert data["permissions"] == sorted(enforced_permissions({"SALES", "ANALYST"}))


def test_me_without_roles_reports_no_permissions(make_user):
    user = make_user()

    data = client.get(ME_URL, headers=user.headers).json()["data"]

    assert data["roles"] == []
    assert data["permissions"] == []


def test_me_omits_inactive_role_and_its_permissions(admin, inactive_admin_role):
    data = client.get(ME_URL, headers=admin.headers).json()["data"]

    assert data["roles"] == []
    assert data["permissions"] == []


def test_get_user_permission_names_matches_enforced_rules(make_user, db):
    user = make_user("MANAGER")

    assert get_user_permission_names(db, user.id) == enforced_permissions({"MANAGER"})
    assert get_user_permission_names(db, uuid.uuid4()) == set()
