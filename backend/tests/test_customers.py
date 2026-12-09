"""Tests for the Customer API (/api/v1/customers).

Customers are stored in memory, so every test starts from an empty store and
an ID counter of 1. JWTs are generated with the application's own
create_access_token(), so they are signed with the configured secret and
nothing is hardcoded.
"""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.api import customers as customers_module
from app.core import permissions
from app.core.config import settings
from app.core.security import create_access_token
from app.main import app


BASE_URL = f"{settings.API_V1_PREFIX}/customers"

ADMIN_USER_ID = 1  # mapped to ADMIN in permissions.USER_ROLES
NO_ROLE_USER_ID = 999  # not present in permissions.USER_ROLES
ROLE_USER_ID = 500  # given a single role per test via monkeypatch


client = TestClient(app)


# --------------------------------------------------------------------------- #
# Fixtures and helpers
# --------------------------------------------------------------------------- #

@pytest.fixture(autouse=True)
def reset_customer_storage(monkeypatch):
    """Give each test an empty customer store and a fresh ID counter."""
    monkeypatch.setattr(customers_module, "customers", {})
    monkeypatch.setattr(customers_module, "next_customer_id", 1)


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


def customer_payload(**overrides) -> dict:
    payload = {
        "customer_code": "CUST-001",
        "customer_type": "BUSINESS",
        "company_name": "Acme Corporation",
        "first_name": "Jane",
        "last_name": "Doe",
        "email": "jane.doe@acme.example.com",
        "phone": "+1-555-0100",
    }
    payload.update(overrides)
    return payload


def create_customer(headers: dict[str, str], **overrides) -> dict:
    response = client.post(BASE_URL, json=customer_payload(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["data"]


# --------------------------------------------------------------------------- #
# 1. Create
# --------------------------------------------------------------------------- #

def test_create_customer(admin_headers):
    payload = customer_payload()

    response = client.post(BASE_URL, json=payload, headers=admin_headers)

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Customer created successfully"
    assert body["data"] == {"id": 1, **payload, "is_active": True}
    assert customers_module.customers[1] == body["data"]


def test_create_customer_with_only_required_fields(admin_headers):
    response = client.post(
        BASE_URL,
        json={"customer_code": "IND-001", "customer_type": "INDIVIDUAL"},
        headers=admin_headers,
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["customer_type"] == "INDIVIDUAL"
    assert data["company_name"] is None
    assert data["email"] is None
    assert data["is_active"] is True


def test_create_customers_assigns_sequential_ids(admin_headers):
    first = create_customer(admin_headers, customer_code="CUST-001")
    second = create_customer(admin_headers, customer_code="CUST-002")

    assert first["id"] == 1
    assert second["id"] == 2


# --------------------------------------------------------------------------- #
# 2. Retrieve all
# --------------------------------------------------------------------------- #

def test_get_customers_returns_empty_list_initially(admin_headers):
    response = client.get(BASE_URL, headers=admin_headers)

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "Customers retrieved successfully",
        "data": [],
    }


def test_get_customers_returns_all_customers(admin_headers):
    create_customer(admin_headers, customer_code="CUST-001")
    create_customer(admin_headers, customer_code="CUST-002")

    response = client.get(BASE_URL, headers=admin_headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert [c["customer_code"] for c in data] == ["CUST-001", "CUST-002"]


# --------------------------------------------------------------------------- #
# 3. Retrieve by ID
# --------------------------------------------------------------------------- #

def test_get_customer_by_id(admin_headers):
    created = create_customer(admin_headers)

    response = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Customer retrieved successfully"
    assert body["data"] == created


# --------------------------------------------------------------------------- #
# 4. Update
# --------------------------------------------------------------------------- #

def test_update_customer(admin_headers):
    created = create_customer(admin_headers)
    updated_payload = customer_payload(
        company_name="Acme Global Ltd",
        email="accounts@acme.example.com",
        phone="+1-555-0199",
    )

    response = client.put(
        f"{BASE_URL}/{created['id']}", json=updated_payload, headers=admin_headers
    )

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Customer updated successfully"
    assert body["data"] == {"id": created["id"], **updated_payload, "is_active": True}

    # The change is persisted, not just echoed back.
    stored = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers)
    assert stored.json()["data"]["company_name"] == "Acme Global Ltd"


def test_update_customer_can_keep_its_own_code(admin_headers):
    created = create_customer(admin_headers, customer_code="CUST-001")

    response = client.put(
        f"{BASE_URL}/{created['id']}",
        json=customer_payload(customer_code="CUST-001", first_name="Janet"),
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["data"]["first_name"] == "Janet"


# --------------------------------------------------------------------------- #
# 5. Delete
# --------------------------------------------------------------------------- #

def test_delete_customer(admin_headers):
    created = create_customer(admin_headers)

    response = client.delete(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Customer deleted successfully"
    assert body["data"] == created
    assert created["id"] not in customers_module.customers

    follow_up = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers)
    assert follow_up.status_code == 404


# --------------------------------------------------------------------------- #
# 6. Duplicate customer_code -> 409
# --------------------------------------------------------------------------- #

def test_create_customer_with_duplicate_code_returns_409(admin_headers):
    create_customer(admin_headers, customer_code="CUST-001")

    response = client.post(
        BASE_URL,
        json=customer_payload(customer_code="CUST-001", company_name="Other Co"),
        headers=admin_headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Customer code already exists"
    assert len(customers_module.customers) == 1


def test_update_customer_to_existing_code_returns_409(admin_headers):
    create_customer(admin_headers, customer_code="CUST-001")
    second = create_customer(admin_headers, customer_code="CUST-002")

    response = client.put(
        f"{BASE_URL}/{second['id']}",
        json=customer_payload(customer_code="CUST-001"),
        headers=admin_headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Customer code already exists"
    assert customers_module.customers[second["id"]]["customer_code"] == "CUST-002"


# --------------------------------------------------------------------------- #
# 7. Nonexistent customer -> 404
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    ("method", "send_body"),
    [("GET", False), ("PUT", True), ("DELETE", False)],
)
def test_nonexistent_customer_returns_404(admin_headers, method, send_body):
    kwargs = {"headers": admin_headers}
    if send_body:
        kwargs["json"] = customer_payload()

    response = client.request(method, f"{BASE_URL}/9999", **kwargs)

    assert response.status_code == 404
    assert response.json()["detail"] == "Customer not found"


# --------------------------------------------------------------------------- #
# 8. Invalid input -> 422
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"customer_type": "BUSINESS"}, id="missing-customer_code"),
        pytest.param({"customer_code": "CUST-001"}, id="missing-customer_type"),
        pytest.param(customer_payload(customer_code="AB"), id="customer_code-too-short"),
        pytest.param(customer_payload(customer_code="C" * 31), id="customer_code-too-long"),
        pytest.param(customer_payload(customer_type="GOVERNMENT"), id="invalid-customer_type"),
        pytest.param(customer_payload(email="not-an-email"), id="invalid-email"),
        pytest.param(customer_payload(phone="1" * 31), id="phone-too-long"),
    ],
)
def test_create_customer_with_invalid_input_returns_422(admin_headers, payload):
    response = client.post(BASE_URL, json=payload, headers=admin_headers)

    assert response.status_code == 422
    assert customers_module.customers == {}


def test_update_customer_with_invalid_input_returns_422(admin_headers):
    created = create_customer(admin_headers)

    response = client.put(
        f"{BASE_URL}/{created['id']}",
        json=customer_payload(customer_type="UNKNOWN"),
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert customers_module.customers[created["id"]] == created


def test_non_integer_customer_id_returns_422(admin_headers):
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
    kwargs = {"json": customer_payload()} if send_body else {}

    response = client.request(method, f"{BASE_URL}{path}", **kwargs)

    assert response.status_code == 401
    assert customers_module.customers == {}


@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_invalid_token_returns_401(method, path, send_body):
    kwargs = {"headers": {"Authorization": "Bearer not-a-valid-jwt"}}
    if send_body:
        kwargs["json"] = customer_payload()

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
    create_customer(admin_headers)  # so that /1 exists and 404 cannot mask 403
    kwargs = {"headers": no_role_headers}
    if send_body:
        kwargs["json"] = customer_payload(customer_code="CUST-NEW")

    response = client.request(method, f"{BASE_URL}{path}", **kwargs)

    assert response.status_code == 403
    assert response.json()["detail"] == "You do not have permission to access this resource"
    assert list(customers_module.customers) == [1]


# Expected status codes per role, from the require_role() rules in customers.py.
ROLE_MATRIX = {
    "MANAGER": {"list": 200, "get": 200, "create": 201, "update": 200, "delete": 403},
    "SALES": {"list": 200, "get": 200, "create": 201, "update": 200, "delete": 403},
    "ANALYST": {"list": 200, "get": 200, "create": 403, "update": 403, "delete": 403},
}


@pytest.mark.parametrize("role", ROLE_MATRIX)
def test_role_permissions_match_matrix(admin_headers, headers_for_role, role):
    create_customer(admin_headers, customer_code="CUST-001")
    headers = headers_for_role(role)
    expected = ROLE_MATRIX[role]

    actual = {
        "list": client.get(BASE_URL, headers=headers).status_code,
        "get": client.get(f"{BASE_URL}/1", headers=headers).status_code,
        "create": client.post(
            BASE_URL, json=customer_payload(customer_code="CUST-002"), headers=headers
        ).status_code,
        "update": client.put(
            f"{BASE_URL}/1",
            json=customer_payload(customer_code="CUST-001", first_name="Changed"),
            headers=headers,
        ).status_code,
        "delete": client.delete(f"{BASE_URL}/1", headers=headers).status_code,
    }

    assert actual == expected
    assert 1 in customers_module.customers  # forbidden delete did not remove it
