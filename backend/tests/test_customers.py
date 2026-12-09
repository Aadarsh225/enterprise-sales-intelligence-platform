"""Tests for the Customer API (/api/v1/customers) backed by PostgreSQL.

Each test starts with empty tables (see conftest.py). Users and their roles
are real database rows; JWTs come from the application's create_access_token().
"""
import uuid

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.models import Customer


BASE_URL = f"{settings.API_V1_PREFIX}/customers"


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


@pytest.fixture
def create(client, admin_headers):
    def _create(**overrides) -> dict:
        response = client.post(BASE_URL, json=customer_payload(**overrides), headers=admin_headers)
        assert response.status_code == 201, response.text
        return response.json()["data"]

    return _create


def stored(db, customer_id) -> Customer | None:
    db.expire_all()
    return db.get(Customer, uuid.UUID(str(customer_id)))


def count(db) -> int:
    return db.scalar(select(func.count()).select_from(Customer))


# --------------------------------------------------------------------------- #
# 1. Create
# --------------------------------------------------------------------------- #

def test_create_customer(client, admin_headers, db):
    payload = customer_payload()

    response = client.post(BASE_URL, json=payload, headers=admin_headers)

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Customer created successfully"
    data = body["data"]
    assert uuid.UUID(data["id"])
    assert data == {"id": data["id"], **payload, "is_active": True}

    row = stored(db, data["id"])
    assert row.customer_code == "CUST-001"
    assert row.company_name == "Acme Corporation"
    assert row.created_at is not None and row.updated_at is not None


def test_create_customer_with_only_required_fields(client, admin_headers):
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


def test_created_customers_get_distinct_uuid_ids(create):
    first = create(customer_code="CUST-001")
    second = create(customer_code="CUST-002")

    assert first["id"] != second["id"]
    assert uuid.UUID(first["id"]).version == 4


# --------------------------------------------------------------------------- #
# 2. List
# --------------------------------------------------------------------------- #

def test_get_customers_returns_empty_list_initially(client, admin_headers):
    response = client.get(BASE_URL, headers=admin_headers)

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "Customers retrieved successfully",
        "data": [],
    }


def test_get_customers_returns_all_customers_in_creation_order(client, admin_headers, create):
    create(customer_code="CUST-002")
    create(customer_code="CUST-001")

    response = client.get(BASE_URL, headers=admin_headers)

    assert response.status_code == 200
    assert [c["customer_code"] for c in response.json()["data"]] == ["CUST-002", "CUST-001"]


# --------------------------------------------------------------------------- #
# 3. Retrieve by ID
# --------------------------------------------------------------------------- #

def test_get_customer_by_id(client, admin_headers, create):
    created = create()

    response = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Customer retrieved successfully"
    assert body["data"] == created


# --------------------------------------------------------------------------- #
# 4. Update
# --------------------------------------------------------------------------- #

def test_update_customer(client, admin_headers, create, db):
    created = create()
    updated_payload = customer_payload(
        company_name="Acme Global Ltd",
        email="accounts@acme.example.com",
        phone="+1-555-0199",
    )

    response = client.put(f"{BASE_URL}/{created['id']}", json=updated_payload, headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Customer updated successfully"
    assert body["data"] == {"id": created["id"], **updated_payload, "is_active": True}

    row = stored(db, created["id"])
    assert row.company_name == "Acme Global Ltd"
    assert row.email == "accounts@acme.example.com"


def test_update_customer_can_keep_its_own_code(client, admin_headers, create):
    created = create(customer_code="CUST-001")

    response = client.put(
        f"{BASE_URL}/{created['id']}",
        json=customer_payload(customer_code="CUST-001", first_name="Janet"),
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["data"]["first_name"] == "Janet"


def test_update_preserves_is_active(client, admin_headers, create, db):
    created = create()
    row = stored(db, created["id"])
    row.is_active = False
    db.commit()

    response = client.put(f"{BASE_URL}/{created['id']}", json=customer_payload(), headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["data"]["is_active"] is False


# --------------------------------------------------------------------------- #
# 5. Delete
# --------------------------------------------------------------------------- #

def test_delete_customer(client, admin_headers, create, db):
    created = create()

    response = client.delete(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Customer deleted successfully"
    assert body["data"] == created
    assert stored(db, created["id"]) is None
    assert client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers).status_code == 404


def test_delete_customer_with_orders_returns_409_and_keeps_customer(
    client, admin_headers, create, make_product, db
):
    created = create()
    product = make_product()
    order = client.post(
        f"{settings.API_V1_PREFIX}/orders",
        json={
            "customer_id": created["id"],
            "items": [{"product_id": str(product.id), "quantity": 1, "unit_price": 5}],
            "shipping_address": "1 Market Street",
            "billing_address": "1 Market Street",
        },
        headers=admin_headers,
    )
    assert order.status_code == 201

    response = client.delete(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "Customer has existing orders and cannot be deleted"
    assert stored(db, created["id"]) is not None


# --------------------------------------------------------------------------- #
# 6. Duplicate customer_code -> 409
# --------------------------------------------------------------------------- #

def test_create_customer_with_duplicate_code_returns_409(client, admin_headers, create, db):
    create(customer_code="CUST-001")

    response = client.post(
        BASE_URL,
        json=customer_payload(customer_code="CUST-001", company_name="Other Co"),
        headers=admin_headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Customer code already exists"
    assert count(db) == 1


def test_update_customer_to_existing_code_returns_409(client, admin_headers, create, db):
    create(customer_code="CUST-001")
    second = create(customer_code="CUST-002")

    response = client.put(
        f"{BASE_URL}/{second['id']}",
        json=customer_payload(customer_code="CUST-001"),
        headers=admin_headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Customer code already exists"
    assert stored(db, second["id"]).customer_code == "CUST-002"


def test_database_unique_constraint_enforces_customer_code(db, make_customer):
    from sqlalchemy.exc import IntegrityError

    make_customer("CUST-UNIQUE")
    db.add(Customer(customer_code="CUST-UNIQUE", customer_type="BUSINESS"))

    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


# --------------------------------------------------------------------------- #
# 7. Nonexistent customer -> 404
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(("method", "send_body"), [("GET", False), ("PUT", True), ("DELETE", False)])
def test_nonexistent_customer_returns_404(client, admin_headers, method, send_body):
    kwargs = {"headers": admin_headers}
    if send_body:
        kwargs["json"] = customer_payload()

    response = client.request(method, f"{BASE_URL}/{uuid.uuid4()}", **kwargs)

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
        pytest.param(customer_payload(company_name="X" * 201), id="company_name-too-long"),
        pytest.param(customer_payload(first_name="F" * 101), id="first_name-too-long"),
        pytest.param(customer_payload(last_name="L" * 101), id="last_name-too-long"),
    ],
)
def test_create_customer_with_invalid_input_returns_422(client, admin_headers, payload, db):
    response = client.post(BASE_URL, json=payload, headers=admin_headers)

    assert response.status_code == 422
    assert count(db) == 0


def test_update_customer_with_invalid_input_returns_422(client, admin_headers, create, db):
    created = create()

    response = client.put(
        f"{BASE_URL}/{created['id']}",
        json=customer_payload(customer_type="UNKNOWN"),
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert stored(db, created["id"]).customer_type == "BUSINESS"


@pytest.mark.parametrize("bad_id", ["abc", "1", "1.5", "not-a-uuid-at-all"])
def test_invalid_customer_id_returns_422(client, admin_headers, bad_id):
    response = client.get(f"{BASE_URL}/{bad_id}", headers=admin_headers)

    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# 9. Missing / invalid authentication -> 401
# --------------------------------------------------------------------------- #

ALL_ENDPOINTS = [
    pytest.param("GET", "", False, id="list"),
    pytest.param("GET", "/{id}", False, id="get"),
    pytest.param("POST", "", True, id="create"),
    pytest.param("PUT", "/{id}", True, id="update"),
    pytest.param("DELETE", "/{id}", False, id="delete"),
]


@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_missing_token_returns_401(client, db, method, path, send_body):
    kwargs = {"json": customer_payload()} if send_body else {}

    response = client.request(method, BASE_URL + path.format(id=uuid.uuid4()), **kwargs)

    assert response.status_code == 401
    assert count(db) == 0


@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_invalid_token_returns_401(client, method, path, send_body):
    kwargs = {"headers": {"Authorization": "Bearer not-a-valid-jwt"}}
    if send_body:
        kwargs["json"] = customer_payload()

    response = client.request(method, BASE_URL + path.format(id=uuid.uuid4()), **kwargs)

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired authentication token"


# --------------------------------------------------------------------------- #
# 10. Insufficient permissions -> 403
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_user_without_role_gets_403(client, no_role_headers, create, db, method, path, send_body):
    existing = create()  # so that a 404 can never mask the 403
    kwargs = {"headers": no_role_headers}
    if send_body:
        kwargs["json"] = customer_payload(customer_code="CUST-NEW")

    response = client.request(method, BASE_URL + path.format(id=existing["id"]), **kwargs)

    assert response.status_code == 403
    assert response.json()["detail"] == "You do not have permission to access this resource"
    assert count(db) == 1
    assert stored(db, existing["id"]).company_name == "Acme Corporation"


ROLE_MATRIX = {
    "MANAGER": {"list": 200, "get": 200, "create": 201, "update": 200, "delete": 403},
    "SALES": {"list": 200, "get": 200, "create": 201, "update": 200, "delete": 403},
    "ANALYST": {"list": 200, "get": 200, "create": 403, "update": 403, "delete": 403},
}


@pytest.mark.parametrize("role", ROLE_MATRIX)
def test_role_permissions_match_matrix(client, create, headers_for_role, db, role):
    existing = create(customer_code="CUST-001")
    headers = headers_for_role(role)
    item_url = f"{BASE_URL}/{existing['id']}"

    actual = {
        "list": client.get(BASE_URL, headers=headers).status_code,
        "get": client.get(item_url, headers=headers).status_code,
        "create": client.post(BASE_URL, json=customer_payload(customer_code="CUST-002"), headers=headers).status_code,
        "update": client.put(
            item_url, json=customer_payload(customer_code="CUST-001", first_name="Changed"), headers=headers
        ).status_code,
        "delete": client.delete(item_url, headers=headers).status_code,
    }

    assert actual == ROLE_MATRIX[role]
    assert stored(db, existing["id"]) is not None  # forbidden delete did not remove it
