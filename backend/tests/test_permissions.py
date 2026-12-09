"""Role-based access control tests across the Customer, Product and Order APIs.

The expected rules below mirror the require_role() dependencies in
app/api/customers.py, app/api/products.py and app/api/orders.py. Every
(resource, action, role) combination is exercised with a real, validly
signed JWT from create_access_token().

USER_ROLES is only changed through monkeypatch inside individual tests, and an
autouse guard asserts that the original mapping is restored after every test.
Each test starts with one seeded record per resource (id 1), inserted directly
into the in-memory stores so that seeding never depends on the rules under test
and a 404 can never hide a 403.
"""
import copy
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api import customers as customers_module
from app.api import orders as orders_module
from app.api import products as products_module
from app.core import permissions
from app.core.config import settings
from app.core.permissions import check_user_role, require_role
from app.core.security import create_access_token
from app.main import app


API = settings.API_V1_PREFIX
FORBIDDEN_DETAIL = "You do not have permission to access this resource"
INVALID_TOKEN_DETAIL = "Invalid or expired authentication token"

ADMIN_USER_ID = 1  # the only user mapped in the real USER_ROLES (ADMIN)
NO_ROLE_USER_ID = 999  # never mapped
ROLE_USER_IDS = {"MANAGER": 101, "SALES": 102, "ANALYST": 103}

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
}

STORES = {
    "customers": (customers_module, "customers", "next_customer_id"),
    "products": (products_module, "products", "next_product_id"),
    "orders": (orders_module, "orders", "next_order_id"),
}


client = TestClient(app)


# --------------------------------------------------------------------------- #
# Payloads and seed records
# --------------------------------------------------------------------------- #

def customer_payload(code: str = "CUST-001") -> dict:
    return {
        "customer_code": code,
        "customer_type": "BUSINESS",
        "company_name": "Acme Corporation",
        "first_name": None,
        "last_name": None,
        "email": "buyer@acme.example.com",
        "phone": None,
    }


def product_payload(code: str = "PRD-001", unit_price: float = 25.0) -> dict:
    return {
        "product_code": code,
        "name": "Thermal Label Printer",
        "description": None,
        "category_id": None,
        "supplier_id": None,
        "unit_price": unit_price,
        "cost_price": 15.0,
        "quantity_on_hand": 10,
        "is_active": True,
    }


def order_payload(customer_id: int = 1, quantity: int = 2) -> dict:
    return {
        "customer_id": customer_id,
        "items": [{"product_id": 1, "quantity": quantity, "unit_price": 25.0}],
        "shipping_address": "1 Market Street, Springfield",
        "billing_address": "1 Market Street, Springfield",
        "notes": None,
    }


def seed_records() -> dict:
    return {
        "customers": {"id": 1, **customer_payload("CUST-001"), "is_active": True},
        "products": {"id": 1, **product_payload("PRD-001")},
        "orders": {
            "id": 1,
            "customer_id": 1,
            "order_number": "ORD-00001",
            "status": "PENDING",
            "items": [{"id": 1, "product_id": 1, "quantity": 2, "unit_price": 25.0, "subtotal": 50.0}],
            "total_amount": 50.0,
            "shipping_address": "1 Market Street, Springfield",
            "billing_address": "1 Market Street, Springfield",
            "notes": None,
        },
    }


# Request bodies: "create" adds a second record, "update" changes record 1
# (keeping its own code so that no 409 can occur).
CREATE_BODY = {
    "customers": lambda: customer_payload("CUST-002"),
    "products": lambda: product_payload("PRD-002"),
    "orders": lambda: order_payload(customer_id=2),
}
UPDATE_BODY = {
    "customers": lambda: {**customer_payload("CUST-001"), "company_name": "Changed Ltd"},
    "products": lambda: product_payload("PRD-001", unit_price=99.0),
    "orders": lambda: order_payload(quantity=7),
}


def send(resource: str, action: str, headers: dict | None = None):
    base = f"{API}/{resource}"
    kwargs = {"headers": headers or {}}
    if action == "list":
        return client.get(base, **kwargs)
    if action == "get":
        return client.get(f"{base}/1", **kwargs)
    if action == "create":
        return client.post(base, json=CREATE_BODY[resource](), **kwargs)
    if action == "update":
        return client.put(f"{base}/1", json=UPDATE_BODY[resource](), **kwargs)
    if action == "delete":
        return client.delete(f"{base}/1", **kwargs)
    raise ValueError(action)


def store(resource: str) -> dict:
    module, attr, _ = STORES[resource]
    return getattr(module, attr)


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #

@pytest.fixture(autouse=True)
def guard_user_roles():
    """Fail any test that leaves USER_ROLES different from how it found it.

    Defined first and independent of monkeypatch, so it is torn down after
    monkeypatch has undone its changes.
    """
    original = copy.deepcopy(permissions.USER_ROLES)
    yield
    assert permissions.USER_ROLES == original, "USER_ROLES was not restored"


@pytest.fixture(autouse=True)
def seeded_stores(monkeypatch):
    """Isolate every test with fresh stores holding one seeded record each."""
    seeds = seed_records()
    for resource, (module, attr, counter) in STORES.items():
        monkeypatch.setattr(module, attr, {1: copy.deepcopy(seeds[resource])})
        monkeypatch.setattr(module, counter, 2)
    return seeds


def token_for(user_id: int) -> dict[str, str]:
    token = create_access_token({"sub": str(user_id), "email": f"user{user_id}@example.com"})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def as_role(monkeypatch):
    """Return auth headers for a user who holds the given role(s).

    ADMIN uses the real mapping for user 1; other roles are mapped
    temporarily, and monkeypatch restores USER_ROLES afterwards.
    """

    def _headers(*roles: str) -> dict[str, str]:
        if roles == ("ADMIN",):
            return token_for(ADMIN_USER_ID)
        user_id = ROLE_USER_IDS.get(roles[0], 200) if len(roles) == 1 else 200
        monkeypatch.setitem(permissions.USER_ROLES, user_id, list(roles))
        return token_for(user_id)

    return _headers


# --------------------------------------------------------------------------- #
# 1-4 and 8. Full role matrix across customers, products and orders
# --------------------------------------------------------------------------- #

MATRIX_CASES = [
    pytest.param(resource, action, role, id=f"{role}-{action}-{resource}")
    for role in ALL_ROLES
    for resource in RULES
    for action in ACTIONS
]


@pytest.mark.parametrize(("resource", "action", "role"), MATRIX_CASES)
def test_role_access_matrix(as_role, seeded_stores, resource, action, role):
    allowed = role in RULES[resource][action]
    before = copy.deepcopy(store(resource))

    response = send(resource, action, as_role(role))

    if allowed:
        assert response.status_code == SUCCESS_STATUS[action], response.text
        assert response.json()["success"] is True
    else:
        assert response.status_code == 403, response.text
        assert response.json()["detail"] == FORBIDDEN_DETAIL
        # A forbidden request must have no side effects.
        assert store(resource) == before


@pytest.mark.parametrize(
    ("resource", "action"),
    [(r, a) for r in RULES for a in ("create", "update", "delete")],
)
def test_allowed_writes_really_change_data(as_role, resource, action):
    allowed_role = sorted(RULES[resource][action], key=ALL_ROLES.index)[-1]

    response = send(resource, action, as_role(allowed_role))

    assert response.status_code == SUCCESS_STATUS[action]
    if action == "create":
        assert set(store(resource)) == {1, 2}
    elif action == "update":
        assert store(resource)[1] == response.json()["data"]
    else:
        assert store(resource) == {}


# --------------------------------------------------------------------------- #
# 4. ANALYST is read-only everywhere
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("resource", RULES)
def test_analyst_is_read_only(as_role, resource):
    headers = as_role("ANALYST")
    before = copy.deepcopy(store(resource))

    statuses = {action: send(resource, action, headers).status_code for action in ACTIONS}

    assert statuses == {"list": 200, "get": 200, "create": 403, "update": 403, "delete": 403}
    assert store(resource) == before


# --------------------------------------------------------------------------- #
# 5. Users without a role -> 403
# --------------------------------------------------------------------------- #

NO_ROLE_CASES = [
    pytest.param(resource, action, id=f"{action}-{resource}")
    for resource in RULES
    for action in ACTIONS
]


@pytest.mark.parametrize(("resource", "action"), NO_ROLE_CASES)
def test_user_without_role_gets_403(resource, action):
    before = copy.deepcopy(store(resource))

    response = send(resource, action, token_for(NO_ROLE_USER_ID))

    assert response.status_code == 403
    assert response.json()["detail"] == FORBIDDEN_DETAIL
    assert store(resource) == before


@pytest.mark.parametrize(
    "roles",
    [
        pytest.param([], id="empty-role-list"),
        pytest.param(["SUPERUSER"], id="unknown-role"),
        pytest.param(["admin"], id="lowercase-admin"),
        pytest.param([" ADMIN"], id="padded-admin"),
    ],
)
def test_unrecognised_roles_grant_nothing(monkeypatch, roles):
    monkeypatch.setitem(permissions.USER_ROLES, 300, roles)
    headers = token_for(300)

    for resource in RULES:
        for action in ACTIONS:
            assert send(resource, action, headers).status_code == 403, (resource, action)


# --------------------------------------------------------------------------- #
# 6. Requests without (valid) tokens -> 401
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(("resource", "action"), NO_ROLE_CASES)
def test_request_without_token_gets_401(resource, action):
    before = copy.deepcopy(store(resource))

    response = send(resource, action)

    assert response.status_code == 401
    assert store(resource) == before


@pytest.mark.parametrize(("resource", "action"), NO_ROLE_CASES)
def test_expired_admin_token_gets_401(resource, action):
    expired = jwt.encode(
        {"sub": str(ADMIN_USER_ID), "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = send(resource, action, {"Authorization": f"Bearer {expired}"})

    assert response.status_code == 401
    assert response.json()["detail"] == INVALID_TOKEN_DETAIL


@pytest.mark.parametrize(
    "sub",
    ["abc", "550e8400-e29b-41d4-a716-446655440000", "1.0", ""],
)
def test_validly_signed_token_with_non_numeric_subject_gets_401(sub):
    # Regression test: these used to crash require_role() with HTTP 500.
    headers = {"Authorization": f"Bearer {create_access_token({'sub': sub})}"}

    for resource in RULES:
        response = send(resource, "list", headers)
        assert response.status_code == 401, (resource, response.status_code)
        assert response.json()["detail"] == INVALID_TOKEN_DETAIL


# --------------------------------------------------------------------------- #
# 7. Only ADMIN can delete orders
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("role", ["MANAGER", "SALES", "ANALYST"])
def test_non_admin_cannot_delete_orders(as_role, seeded_stores, role):
    response = send("orders", "delete", as_role(role))

    assert response.status_code == 403
    assert store("orders") == {1: seeded_stores["orders"]}


def test_user_with_every_non_admin_role_cannot_delete_orders(as_role, seeded_stores):
    response = send("orders", "delete", as_role("MANAGER", "SALES", "ANALYST"))

    assert response.status_code == 403
    assert store("orders") == {1: seeded_stores["orders"]}


def test_admin_can_delete_orders(as_role, seeded_stores):
    response = send("orders", "delete", as_role("ADMIN"))

    assert response.status_code == 200
    assert response.json()["data"] == seeded_stores["orders"]
    assert store("orders") == {}


@pytest.mark.parametrize("resource", RULES)
def test_delete_is_admin_only_on_every_resource(resource):
    assert RULES[resource]["delete"] == {"ADMIN"}


# --------------------------------------------------------------------------- #
# Role resolution behaviour
# --------------------------------------------------------------------------- #

def test_multiple_roles_grant_the_union_of_permissions(as_role):
    headers = as_role("ANALYST", "SALES")

    assert send("orders", "create", headers).status_code == 201  # from SALES
    assert send("products", "create", headers).status_code == 403  # neither role allows it
    assert send("customers", "delete", headers).status_code == 403


def test_roles_are_checked_on_every_request_not_baked_into_token(monkeypatch):
    monkeypatch.setitem(permissions.USER_ROLES, 400, ["MANAGER"])
    headers = token_for(400)
    assert send("products", "create", headers).status_code == 201

    # Downgrade the same user; the existing token must lose write access immediately.
    monkeypatch.setitem(permissions.USER_ROLES, 400, ["ANALYST"])
    assert send("products", "update", headers).status_code == 403
    assert send("products", "list", headers).status_code == 200


def test_role_claim_inside_token_is_ignored():
    # Roles come from the server-side mapping, never from the token payload.
    token = create_access_token({"sub": str(NO_ROLE_USER_ID), "roles": ["ADMIN"], "role": "ADMIN"})

    response = send("customers", "delete", {"Authorization": f"Bearer {token}"})

    assert response.status_code == 403


# --------------------------------------------------------------------------- #
# Unit tests for require_role() and check_user_role()
# --------------------------------------------------------------------------- #

def test_require_role_returns_user_when_allowed():
    user = {"sub": str(ADMIN_USER_ID), "email": "admin@example.com"}

    assert require_role("ADMIN")(current_user=user) is user


def test_require_role_raises_403_when_not_allowed():
    with pytest.raises(HTTPException) as exc_info:
        require_role("ADMIN")(current_user={"sub": str(NO_ROLE_USER_ID)})

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == FORBIDDEN_DETAIL


def test_require_role_with_no_allowed_roles_denies_everyone():
    with pytest.raises(HTTPException) as exc_info:
        require_role()(current_user={"sub": str(ADMIN_USER_ID)})

    assert exc_info.value.status_code == 403


def test_require_role_raises_401_for_non_numeric_subject():
    with pytest.raises(HTTPException) as exc_info:
        require_role("ADMIN")(current_user={"sub": "not-a-number"})

    assert exc_info.value.status_code == 401
    assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}


@pytest.mark.parametrize(
    ("user_id", "allowed", "expected"),
    [
        (ADMIN_USER_ID, ["ADMIN"], True),
        (ADMIN_USER_ID, ["MANAGER", "ADMIN"], True),
        (ADMIN_USER_ID, ["MANAGER"], False),
        (ADMIN_USER_ID, [], False),
        (NO_ROLE_USER_ID, ["ADMIN", "MANAGER", "SALES", "ANALYST"], False),
    ],
)
def test_check_user_role(user_id, allowed, expected):
    assert check_user_role(user_id, allowed) is expected


def test_default_role_mapping_only_grants_admin_to_user_1():
    assert permissions.USER_ROLES == {1: ["ADMIN"]}
