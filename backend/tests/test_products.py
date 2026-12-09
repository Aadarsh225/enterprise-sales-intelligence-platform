"""Tests for the Product API (/api/v1/products).

Products are stored in memory, so every test starts from an empty store and
an ID counter of 1. JWTs are generated with the application's own
create_access_token(), so they are signed with the configured secret and
nothing is hardcoded.
"""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.api import products as products_module
from app.core import permissions
from app.core.config import settings
from app.core.security import create_access_token
from app.main import app


BASE_URL = f"{settings.API_V1_PREFIX}/products"

ADMIN_USER_ID = 1  # mapped to ADMIN in permissions.USER_ROLES
NO_ROLE_USER_ID = 999  # not present in permissions.USER_ROLES
ROLE_USER_ID = 500  # given a single role per test via monkeypatch


client = TestClient(app)


# --------------------------------------------------------------------------- #
# Fixtures and helpers
# --------------------------------------------------------------------------- #

@pytest.fixture(autouse=True)
def reset_product_storage(monkeypatch):
    """Give each test an empty product store and a fresh ID counter."""
    monkeypatch.setattr(products_module, "products", {})
    monkeypatch.setattr(products_module, "next_product_id", 1)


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


def product_payload(**overrides) -> dict:
    payload = {
        "product_code": "PRD-001",
        "name": "Wireless Barcode Scanner",
        "description": "Bluetooth 2D barcode scanner for retail counters",
        "category_id": 10,
        "supplier_id": 20,
        "unit_price": 149.99,
        "cost_price": 92.5,
        "quantity_on_hand": 40,
        "is_active": True,
    }
    payload.update(overrides)
    return payload


def create_product(headers: dict[str, str], **overrides) -> dict:
    response = client.post(BASE_URL, json=product_payload(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["data"]


# --------------------------------------------------------------------------- #
# 1. Create
# --------------------------------------------------------------------------- #

def test_create_product(admin_headers):
    payload = product_payload()

    response = client.post(BASE_URL, json=payload, headers=admin_headers)

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Product created successfully"
    assert body["data"] == {"id": 1, **payload}
    assert products_module.products[1] == body["data"]


def test_create_product_with_only_required_fields_applies_defaults(admin_headers):
    response = client.post(
        BASE_URL,
        json={
            "product_code": "PRD-MIN",
            "name": "Receipt Paper Roll",
            "unit_price": 3.5,
            "cost_price": 1.2,
            "quantity_on_hand": 0,
        },
        headers=admin_headers,
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["description"] is None
    assert data["category_id"] is None
    assert data["supplier_id"] is None
    assert data["quantity_on_hand"] == 0
    assert data["is_active"] is True


def test_create_inactive_product(admin_headers):
    data = create_product(admin_headers, is_active=False)

    assert data["is_active"] is False


def test_create_products_assigns_sequential_ids(admin_headers):
    first = create_product(admin_headers, product_code="PRD-001")
    second = create_product(admin_headers, product_code="PRD-002")

    assert first["id"] == 1
    assert second["id"] == 2


# --------------------------------------------------------------------------- #
# 2. List
# --------------------------------------------------------------------------- #

def test_get_products_returns_empty_list_initially(admin_headers):
    response = client.get(BASE_URL, headers=admin_headers)

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "Products retrieved successfully",
        "data": [],
    }


def test_get_products_returns_all_products(admin_headers):
    create_product(admin_headers, product_code="PRD-001")
    create_product(admin_headers, product_code="PRD-002")

    response = client.get(BASE_URL, headers=admin_headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert [p["product_code"] for p in data] == ["PRD-001", "PRD-002"]


# --------------------------------------------------------------------------- #
# 3. Retrieve by ID
# --------------------------------------------------------------------------- #

def test_get_product_by_id(admin_headers):
    created = create_product(admin_headers)

    response = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Product retrieved successfully"
    assert body["data"] == created


# --------------------------------------------------------------------------- #
# 4. Update
# --------------------------------------------------------------------------- #

def test_update_product(admin_headers):
    created = create_product(admin_headers)
    updated_payload = product_payload(
        name="Wireless Barcode Scanner Pro",
        unit_price=179.0,
        quantity_on_hand=25,
        is_active=False,
    )

    response = client.put(
        f"{BASE_URL}/{created['id']}", json=updated_payload, headers=admin_headers
    )

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Product updated successfully"
    assert body["data"] == {"id": created["id"], **updated_payload}

    # The change is persisted, not just echoed back.
    stored = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers)
    assert stored.json()["data"]["unit_price"] == 179.0
    assert stored.json()["data"]["quantity_on_hand"] == 25


def test_update_product_can_keep_its_own_code(admin_headers):
    created = create_product(admin_headers, product_code="PRD-001")

    response = client.put(
        f"{BASE_URL}/{created['id']}",
        json=product_payload(product_code="PRD-001", name="Renamed Scanner"),
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["data"]["name"] == "Renamed Scanner"


# --------------------------------------------------------------------------- #
# 5. Delete
# --------------------------------------------------------------------------- #

def test_delete_product(admin_headers):
    created = create_product(admin_headers)

    response = client.delete(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Product deleted successfully"
    assert body["data"] == created
    assert created["id"] not in products_module.products

    follow_up = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers)
    assert follow_up.status_code == 404


# --------------------------------------------------------------------------- #
# 6. Duplicate product_code -> 409
# --------------------------------------------------------------------------- #

def test_create_product_with_duplicate_code_returns_409(admin_headers):
    create_product(admin_headers, product_code="PRD-001")

    response = client.post(
        BASE_URL,
        json=product_payload(product_code="PRD-001", name="Different Product"),
        headers=admin_headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Product code already exists"
    assert len(products_module.products) == 1


def test_update_product_to_existing_code_returns_409(admin_headers):
    create_product(admin_headers, product_code="PRD-001")
    second = create_product(admin_headers, product_code="PRD-002")

    response = client.put(
        f"{BASE_URL}/{second['id']}",
        json=product_payload(product_code="PRD-001"),
        headers=admin_headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Product code already exists"
    assert products_module.products[second["id"]]["product_code"] == "PRD-002"


# --------------------------------------------------------------------------- #
# 7. Nonexistent product -> 404
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    ("method", "send_body"),
    [("GET", False), ("PUT", True), ("DELETE", False)],
)
def test_nonexistent_product_returns_404(admin_headers, method, send_body):
    kwargs = {"headers": admin_headers}
    if send_body:
        kwargs["json"] = product_payload()

    response = client.request(method, f"{BASE_URL}/9999", **kwargs)

    assert response.status_code == 404
    assert response.json()["detail"] == "Product not found"


# --------------------------------------------------------------------------- #
# 8. Invalid input -> 422
# --------------------------------------------------------------------------- #

def _without(field: str) -> dict:
    payload = product_payload()
    payload.pop(field)
    return payload


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(_without("product_code"), id="missing-product_code"),
        pytest.param(_without("name"), id="missing-name"),
        pytest.param(_without("unit_price"), id="missing-unit_price"),
        pytest.param(_without("cost_price"), id="missing-cost_price"),
        pytest.param(_without("quantity_on_hand"), id="missing-quantity_on_hand"),
        pytest.param(product_payload(product_code="AB"), id="product_code-too-short"),
        pytest.param(product_payload(product_code="P" * 31), id="product_code-too-long"),
        pytest.param(product_payload(name="X"), id="name-too-short"),
        pytest.param(product_payload(name="N" * 201), id="name-too-long"),
        pytest.param(product_payload(unit_price=0), id="unit_price-zero"),
        pytest.param(product_payload(unit_price=-10.0), id="unit_price-negative"),
        pytest.param(product_payload(cost_price=0), id="cost_price-zero"),
        pytest.param(product_payload(quantity_on_hand=-1), id="quantity-negative"),
        pytest.param(product_payload(unit_price="cheap"), id="unit_price-not-a-number"),
        pytest.param(product_payload(quantity_on_hand=2.5), id="quantity-not-an-integer"),
        pytest.param(product_payload(category_id="books"), id="category_id-not-an-integer"),
    ],
)
def test_create_product_with_invalid_input_returns_422(admin_headers, payload):
    response = client.post(BASE_URL, json=payload, headers=admin_headers)

    assert response.status_code == 422
    assert products_module.products == {}


def test_update_product_with_invalid_input_returns_422(admin_headers):
    created = create_product(admin_headers)

    response = client.put(
        f"{BASE_URL}/{created['id']}",
        json=product_payload(unit_price=-1),
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert products_module.products[created["id"]] == created


def test_non_integer_product_id_returns_422(admin_headers):
    response = client.get(f"{BASE_URL}/abc", headers=admin_headers)

    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# 9. Missing / invalid authentication -> 401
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
    kwargs = {"json": product_payload()} if send_body else {}

    response = client.request(method, f"{BASE_URL}{path}", **kwargs)

    assert response.status_code == 401
    assert products_module.products == {}


@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_invalid_token_returns_401(method, path, send_body):
    kwargs = {"headers": {"Authorization": "Bearer not-a-valid-jwt"}}
    if send_body:
        kwargs["json"] = product_payload()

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
# 10. Insufficient permissions -> 403
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_user_without_role_gets_403(no_role_headers, admin_headers, method, path, send_body):
    create_product(admin_headers)  # so that /1 exists and 404 cannot mask 403
    kwargs = {"headers": no_role_headers}
    if send_body:
        kwargs["json"] = product_payload(product_code="PRD-NEW")

    response = client.request(method, f"{BASE_URL}{path}", **kwargs)

    assert response.status_code == 403
    assert response.json()["detail"] == "You do not have permission to access this resource"
    assert list(products_module.products) == [1]


# Expected status codes per role, from the require_role() rules in products.py.
ROLE_MATRIX = {
    "MANAGER": {"list": 200, "get": 200, "create": 201, "update": 200, "delete": 403},
    "SALES": {"list": 200, "get": 200, "create": 403, "update": 403, "delete": 403},
    "ANALYST": {"list": 200, "get": 200, "create": 403, "update": 403, "delete": 403},
}


@pytest.mark.parametrize("role", ROLE_MATRIX)
def test_role_permissions_match_matrix(admin_headers, headers_for_role, role):
    original = create_product(admin_headers, product_code="PRD-001")
    headers = headers_for_role(role)
    expected = ROLE_MATRIX[role]

    actual = {
        "list": client.get(BASE_URL, headers=headers).status_code,
        "get": client.get(f"{BASE_URL}/1", headers=headers).status_code,
        "create": client.post(
            BASE_URL, json=product_payload(product_code="PRD-002"), headers=headers
        ).status_code,
        "update": client.put(
            f"{BASE_URL}/1",
            json=product_payload(product_code="PRD-001", unit_price=1.0),
            headers=headers,
        ).status_code,
        "delete": client.delete(f"{BASE_URL}/1", headers=headers).status_code,
    }

    assert actual == expected
    assert 1 in products_module.products  # forbidden delete did not remove it
    if expected["update"] == 403:
        assert products_module.products[1] == original  # forbidden update changed nothing
    if expected["create"] == 403:
        assert list(products_module.products) == [1]  # forbidden create added nothing
