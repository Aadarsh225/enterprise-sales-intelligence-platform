"""Tests for the Order API (/api/v1/orders).

Orders are stored in memory, so every test starts from an empty store and
an ID counter of 1. JWTs are generated with the application's own
create_access_token(), so they are signed with the configured secret and
nothing is hardcoded.
"""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.api import orders as orders_module
from app.core import permissions
from app.core.config import settings
from app.core.security import create_access_token
from app.main import app


BASE_URL = f"{settings.API_V1_PREFIX}/orders"

ADMIN_USER_ID = 1  # mapped to ADMIN in permissions.USER_ROLES
NO_ROLE_USER_ID = 999  # not present in permissions.USER_ROLES
ROLE_USER_ID = 500  # given a single role per test via monkeypatch


client = TestClient(app)


# --------------------------------------------------------------------------- #
# Fixtures and helpers
# --------------------------------------------------------------------------- #

@pytest.fixture(autouse=True)
def reset_order_storage(monkeypatch):
    """Give each test an empty order store and a fresh ID counter."""
    monkeypatch.setattr(orders_module, "orders", {})
    monkeypatch.setattr(orders_module, "next_order_id", 1)


def auth_headers(user_id: int) -> dict[str, str]:
    token = create_access_token(
        {"sub": str(user_id), "email": f"user{user_id}@example.com"}
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers() -> dict[str, str]:
    return auth_headers(ADMIN_USER_ID)


@pytest.fixture
def no_role_headers() -> dict[str, str]:
    return auth_headers(NO_ROLE_USER_ID)


@pytest.fixture
def headers_for_role(monkeypatch):
    """Return auth headers for a user who holds exactly one given role."""

    def _headers(role: str) -> dict[str, str]:
        monkeypatch.setitem(permissions.USER_ROLES, ROLE_USER_ID, [role])
        return auth_headers(ROLE_USER_ID)

    return _headers


def item(product_id: int = 1, quantity: int = 2, unit_price: float = 19.99) -> dict:
    return {"product_id": product_id, "quantity": quantity, "unit_price": unit_price}


def order_payload(**overrides) -> dict:
    payload = {
        "customer_id": 1,
        "items": [
            item(product_id=1, quantity=2, unit_price=19.99),
            item(product_id=2, quantity=3, unit_price=5.5),
        ],
        "shipping_address": "221B Baker Street, London",
        "billing_address": "221B Baker Street, London",
        "notes": "Deliver to reception",
    }
    payload.update(overrides)
    return payload


def create_order(headers: dict[str, str], **overrides) -> dict:
    response = client.post(BASE_URL, json=order_payload(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["data"]


# --------------------------------------------------------------------------- #
# 1. Create
# --------------------------------------------------------------------------- #

def test_create_order(admin_headers):
    payload = order_payload()

    response = client.post(BASE_URL, json=payload, headers=admin_headers)

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Order created successfully"
    assert body["data"] == {
        "id": 1,
        "customer_id": 1,
        "order_number": "ORD-00001",
        "status": "PENDING",
        "items": [
            {"id": 1, "product_id": 1, "quantity": 2, "unit_price": 19.99, "subtotal": 39.98},
            {"id": 2, "product_id": 2, "quantity": 3, "unit_price": 5.5, "subtotal": 16.5},
        ],
        "total_amount": 56.48,
        "shipping_address": payload["shipping_address"],
        "billing_address": payload["billing_address"],
        "notes": "Deliver to reception",
    }
    assert orders_module.orders[1] == body["data"]


def test_create_order_without_notes(admin_headers):
    payload = order_payload()
    payload.pop("notes")

    response = client.post(BASE_URL, json=payload, headers=admin_headers)

    assert response.status_code == 201
    assert response.json()["data"]["notes"] is None


def test_create_order_rounds_float_totals(admin_headers):
    data = create_order(
        admin_headers,
        items=[item(quantity=3, unit_price=0.1), item(product_id=2, quantity=1, unit_price=0.2)],
    )

    assert [i["subtotal"] for i in data["items"]] == [0.3, 0.2]
    assert data["total_amount"] == 0.5


def test_create_orders_assigns_sequential_ids_and_order_numbers(admin_headers):
    first = create_order(admin_headers)
    second = create_order(admin_headers)

    assert (first["id"], first["order_number"]) == (1, "ORD-00001")
    assert (second["id"], second["order_number"]) == (2, "ORD-00002")


# --------------------------------------------------------------------------- #
# 2. Retrieve all
# --------------------------------------------------------------------------- #

def test_get_orders_returns_empty_list_initially(admin_headers):
    response = client.get(BASE_URL, headers=admin_headers)

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "Orders retrieved successfully",
        "data": [],
    }


def test_get_orders_returns_all_orders(admin_headers):
    create_order(admin_headers, customer_id=1)
    create_order(admin_headers, customer_id=2)

    response = client.get(BASE_URL, headers=admin_headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert [(o["id"], o["customer_id"]) for o in data] == [(1, 1), (2, 2)]


# --------------------------------------------------------------------------- #
# 3. Retrieve by ID
# --------------------------------------------------------------------------- #

def test_get_order_by_id(admin_headers):
    created = create_order(admin_headers)

    response = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Order retrieved successfully"
    assert body["data"] == created


# --------------------------------------------------------------------------- #
# 4. Update
# --------------------------------------------------------------------------- #

def test_update_order_recalculates_and_keeps_number_and_status(admin_headers):
    created = create_order(admin_headers)
    updated_payload = order_payload(
        customer_id=7,
        items=[item(product_id=5, quantity=4, unit_price=12.25)],
        shipping_address="10 Downing Street, London",
        notes="Updated delivery window",
    )

    response = client.put(
        f"{BASE_URL}/{created['id']}", json=updated_payload, headers=admin_headers
    )

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Order updated successfully"
    data = body["data"]
    assert data["id"] == created["id"]
    assert data["customer_id"] == 7
    assert data["items"] == [
        {"id": 1, "product_id": 5, "quantity": 4, "unit_price": 12.25, "subtotal": 49.0}
    ]
    assert data["total_amount"] == 49.0
    assert data["shipping_address"] == "10 Downing Street, London"
    assert data["notes"] == "Updated delivery window"
    # Server-managed fields are preserved, not taken from the request.
    assert data["order_number"] == created["order_number"]
    assert data["status"] == "PENDING"

    # The change is persisted, not just echoed back.
    stored = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers)
    assert stored.json()["data"] == data


def test_update_does_not_change_other_orders(admin_headers):
    first = create_order(admin_headers)
    second = create_order(admin_headers)

    client.put(
        f"{BASE_URL}/{second['id']}",
        json=order_payload(items=[item(quantity=1, unit_price=1.0)]),
        headers=admin_headers,
    )

    assert orders_module.orders[first["id"]] == first


# --------------------------------------------------------------------------- #
# 5. Delete
# --------------------------------------------------------------------------- #

def test_delete_order(admin_headers):
    created = create_order(admin_headers)

    response = client.delete(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Order deleted successfully"
    assert body["data"] == created
    assert created["id"] not in orders_module.orders

    follow_up = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers)
    assert follow_up.status_code == 404


# --------------------------------------------------------------------------- #
# 6. Nonexistent order -> 404
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    ("method", "send_body"),
    [("GET", False), ("PUT", True), ("DELETE", False)],
)
def test_nonexistent_order_returns_404(admin_headers, method, send_body):
    kwargs = {"headers": admin_headers}
    if send_body:
        kwargs["json"] = order_payload()

    response = client.request(method, f"{BASE_URL}/9999", **kwargs)

    assert response.status_code == 404
    assert response.json()["detail"] == "Order not found"


def test_deleting_twice_returns_404(admin_headers):
    created = create_order(admin_headers)
    client.delete(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    response = client.delete(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 404


# --------------------------------------------------------------------------- #
# 7. Invalid input -> 422
# --------------------------------------------------------------------------- #

def _without(field: str) -> dict:
    payload = order_payload()
    payload.pop(field)
    return payload


def _item_without(field: str) -> dict:
    bad_item = item()
    bad_item.pop(field)
    return order_payload(items=[bad_item])


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(_without("customer_id"), id="missing-customer_id"),
        pytest.param(_without("items"), id="missing-items"),
        pytest.param(_without("shipping_address"), id="missing-shipping_address"),
        pytest.param(_without("billing_address"), id="missing-billing_address"),
        pytest.param(order_payload(items=[]), id="empty-items"),
        pytest.param(order_payload(customer_id="abc"), id="customer_id-not-an-integer"),
        pytest.param(order_payload(shipping_address="abc"), id="shipping_address-too-short"),
        pytest.param(order_payload(billing_address="ab"), id="billing_address-too-short"),
        pytest.param(_item_without("product_id"), id="item-missing-product_id"),
        pytest.param(_item_without("quantity"), id="item-missing-quantity"),
        pytest.param(_item_without("unit_price"), id="item-missing-unit_price"),
        pytest.param(order_payload(items=[item(quantity=0)]), id="item-quantity-zero"),
        pytest.param(order_payload(items=[item(quantity=-2)]), id="item-quantity-negative"),
        pytest.param(order_payload(items=[item(quantity=1.5)]), id="item-quantity-not-an-integer"),
        pytest.param(order_payload(items=[item(unit_price=0)]), id="item-unit_price-zero"),
        pytest.param(order_payload(items=[item(unit_price=-5.0)]), id="item-unit_price-negative"),
        pytest.param(order_payload(items=[item(), item(quantity=0)]), id="one-of-many-items-invalid"),
    ],
)
def test_create_order_with_invalid_input_returns_422(admin_headers, payload):
    response = client.post(BASE_URL, json=payload, headers=admin_headers)

    assert response.status_code == 422
    assert orders_module.orders == {}
    assert orders_module.next_order_id == 1  # counter not consumed


def test_update_order_with_invalid_input_returns_422(admin_headers):
    created = create_order(admin_headers)

    response = client.put(
        f"{BASE_URL}/{created['id']}",
        json=order_payload(items=[]),
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert orders_module.orders[created["id"]] == created


def test_non_integer_order_id_returns_422(admin_headers):
    response = client.get(f"{BASE_URL}/abc", headers=admin_headers)

    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# 8. Missing / invalid authentication -> 401
# --------------------------------------------------------------------------- #

ALL_ENDPOINTS = [
    pytest.param("GET", "", False, id="list"),
    pytest.param("GET", "/1", False, id="get"),
    pytest.param("POST", "", True, id="create"),
    pytest.param("PUT", "/1", True, id="update"),
    pytest.param("DELETE", "/1", False, id="delete"),
]


@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_missing_token_returns_401(method, path, send_body):
    kwargs = {"json": order_payload()} if send_body else {}

    response = client.request(method, f"{BASE_URL}{path}", **kwargs)

    assert response.status_code == 401
    assert orders_module.orders == {}


@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_invalid_token_returns_401(method, path, send_body):
    kwargs = {"headers": {"Authorization": "Bearer not-a-valid-jwt"}}
    if send_body:
        kwargs["json"] = order_payload()

    response = client.request(method, f"{BASE_URL}{path}", **kwargs)

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired authentication token"


def test_expired_token_returns_401():
    expired_token = jwt.encode(
        {
            "sub": str(ADMIN_USER_ID),
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = client.get(
        BASE_URL, headers={"Authorization": f"Bearer {expired_token}"}
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired authentication token"


# --------------------------------------------------------------------------- #
# 9. Insufficient permissions -> 403
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_user_without_role_gets_403(no_role_headers, admin_headers, method, path, send_body):
    original = create_order(admin_headers)  # so that /1 exists and 404 cannot mask 403
    kwargs = {"headers": no_role_headers}
    if send_body:
        kwargs["json"] = order_payload(customer_id=42)

    response = client.request(method, f"{BASE_URL}{path}", **kwargs)

    assert response.status_code == 403
    assert response.json()["detail"] == "You do not have permission to access this resource"
    assert orders_module.orders == {1: original}


# --------------------------------------------------------------------------- #
# 10. Only ADMIN can delete orders
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("role", ["MANAGER", "SALES", "ANALYST"])
def test_non_admin_roles_cannot_delete_orders(admin_headers, headers_for_role, role):
    original = create_order(admin_headers)

    response = client.delete(f"{BASE_URL}/1", headers=headers_for_role(role))

    assert response.status_code == 403
    assert orders_module.orders == {1: original}


def test_admin_can_delete_orders(admin_headers):
    create_order(admin_headers)

    response = client.delete(f"{BASE_URL}/1", headers=admin_headers)

    assert response.status_code == 200
    assert orders_module.orders == {}


# --------------------------------------------------------------------------- #
# 11. Read / create / update permissions match require_role() in orders.py
# --------------------------------------------------------------------------- #

ROLE_MATRIX = {
    "MANAGER": {"list": 200, "get": 200, "create": 201, "update": 200, "delete": 403},
    "SALES": {"list": 200, "get": 200, "create": 201, "update": 200, "delete": 403},
    "ANALYST": {"list": 200, "get": 200, "create": 403, "update": 403, "delete": 403},
}


@pytest.mark.parametrize("role", ROLE_MATRIX)
def test_role_permissions_match_matrix(admin_headers, headers_for_role, role):
    original = create_order(admin_headers)
    headers = headers_for_role(role)
    expected = ROLE_MATRIX[role]

    actual = {
        "list": client.get(BASE_URL, headers=headers).status_code,
        "get": client.get(f"{BASE_URL}/1", headers=headers).status_code,
        "create": client.post(BASE_URL, json=order_payload(customer_id=2), headers=headers).status_code,
        "update": client.put(
            f"{BASE_URL}/1",
            json=order_payload(items=[item(quantity=1, unit_price=1.0)]),
            headers=headers,
        ).status_code,
        "delete": client.delete(f"{BASE_URL}/1", headers=headers).status_code,
    }

    assert actual == expected
    assert 1 in orders_module.orders  # forbidden delete did not remove it
    if expected["update"] == 403:
        assert orders_module.orders[1] == original  # forbidden update changed nothing
    if expected["create"] == 403:
        assert list(orders_module.orders) == [1]  # forbidden create added nothing


@pytest.mark.parametrize("role", ["MANAGER", "SALES"])
def test_allowed_roles_create_and_update_correctly(headers_for_role, role):
    headers = headers_for_role(role)

    created = client.post(BASE_URL, json=order_payload(), headers=headers)
    assert created.status_code == 201
    assert created.json()["data"]["total_amount"] == 56.48

    updated = client.put(
        f"{BASE_URL}/1",
        json=order_payload(items=[item(quantity=10, unit_price=2.5)]),
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["total_amount"] == 25.0
    assert orders_module.orders[1]["total_amount"] == 25.0
