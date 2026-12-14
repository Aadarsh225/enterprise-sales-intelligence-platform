"""Tests for the Order API (/api/v1/orders) backed by PostgreSQL."""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api import orders as orders_module
from app.core.config import settings
from app.main import app
from app.models import Order, OrderItem


BASE_URL = f"{settings.API_V1_PREFIX}/orders"


@pytest.fixture
def refs(make_customer, make_product):
    """One customer and two products to reference from orders."""
    return {
        "customer": make_customer("CUST-001"),
        "customer2": make_customer("CUST-002"),
        "p1": make_product("PRD-001"),
        "p2": make_product("PRD-002"),
    }


def item(product, quantity: int = 2, unit_price=19.99) -> dict:
    return {"product_id": str(product.id), "quantity": quantity, "unit_price": unit_price}


@pytest.fixture
def payload(refs):
    def _payload(**overrides) -> dict:
        data = {
            "customer_id": str(refs["customer"].id),
            "items": [item(refs["p1"], 2, 19.99), item(refs["p2"], 3, 5.5)],
            "shipping_address": "221B Baker Street, London",
            "billing_address": "221B Baker Street, London",
            "notes": "Deliver to reception",
        }
        data.update(overrides)
        return data

    return _payload


@pytest.fixture
def create(client, admin_headers, payload):
    def _create(**overrides) -> dict:
        response = client.post(BASE_URL, json=payload(**overrides), headers=admin_headers)
        assert response.status_code == 201, response.text
        return response.json()["data"]

    return _create


def stored(db, order_id) -> Order | None:
    db.expire_all()
    return db.get(Order, uuid.UUID(str(order_id)))


def counts(db) -> tuple[int, int]:
    db.expire_all()
    return (
        db.scalar(select(func.count()).select_from(Order)),
        db.scalar(select(func.count()).select_from(OrderItem)),
    )


# --------------------------------------------------------------------------- #
# 1. Create
# --------------------------------------------------------------------------- #

def test_create_order(client, admin_headers, payload, refs, db):
    data_in = payload()

    response = client.post(BASE_URL, json=data_in, headers=admin_headers)

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Order created successfully"
    data = body["data"]
    assert data["customer_id"] == str(refs["customer"].id)
    assert data["order_number"] == "ORD-00001"
    assert data["status"] == "PENDING"
    assert [
        (i["product_id"], i["quantity"], i["unit_price"], i["subtotal"]) for i in data["items"]
    ] == [(str(refs["p1"].id), 2, 19.99, 39.98), (str(refs["p2"].id), 3, 5.5, 16.5)]
    assert all(uuid.UUID(i["id"]) for i in data["items"])
    assert data["total_amount"] == 56.48
    assert data["shipping_address"] == data_in["shipping_address"]
    assert data["notes"] == "Deliver to reception"
    order_date = datetime.fromisoformat(data["order_date"])
    assert order_date.tzinfo is not None
    assert abs((datetime.now(timezone.utc) - order_date).total_seconds()) < 300

    order = stored(db, data["id"])
    assert order.total_amount == Decimal("56.48")
    assert order.subtotal == Decimal("56.48")
    assert (order.discount_amount, order.tax_amount) == (Decimal("0.00"), Decimal("0.00"))
    assert [i.line_total for i in order.items] == [Decimal("39.98"), Decimal("16.50")]
    assert order.order_date is not None


def test_create_order_without_notes(client, admin_headers, payload):
    data = payload()
    data.pop("notes")

    response = client.post(BASE_URL, json=data, headers=admin_headers)

    assert response.status_code == 201
    assert response.json()["data"]["notes"] is None


def test_totals_use_exact_decimal_arithmetic(create, refs):
    data = create(items=[item(refs["p1"], 3, 0.1), item(refs["p2"], 1, 0.2)])

    assert [i["subtotal"] for i in data["items"]] == [0.3, 0.2]
    assert data["total_amount"] == 0.5


def test_same_product_can_appear_on_several_lines(create, refs):
    data = create(items=[item(refs["p1"], 1, 10), item(refs["p1"], 2, 9)])

    assert [i["subtotal"] for i in data["items"]] == [10.0, 18.0]
    assert data["total_amount"] == 28.0


def test_order_numbers_are_sequential(create):
    assert create()["order_number"] == "ORD-00001"
    assert create()["order_number"] == "ORD-00002"


def test_order_items_keep_submitted_order(create, refs, client, admin_headers):
    created = create(items=[item(refs["p2"], 1, 1), item(refs["p1"], 1, 2)])

    fetched = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers).json()["data"]

    assert [i["product_id"] for i in fetched["items"]] == [str(refs["p2"].id), str(refs["p1"].id)]


# --------------------------------------------------------------------------- #
# 2. List
# --------------------------------------------------------------------------- #

def test_get_orders_returns_empty_list_initially(client, admin_headers):
    response = client.get(BASE_URL, headers=admin_headers)

    assert response.status_code == 200
    assert response.json() == {"success": True, "message": "Orders retrieved successfully", "data": []}


def test_get_orders_returns_all_orders(client, admin_headers, create, refs):
    create(customer_id=str(refs["customer"].id))
    create(customer_id=str(refs["customer2"].id))

    response = client.get(BASE_URL, headers=admin_headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert [(o["order_number"], o["customer_id"]) for o in data] == [
        ("ORD-00001", str(refs["customer"].id)),
        ("ORD-00002", str(refs["customer2"].id)),
    ]
    assert all(len(o["items"]) == 2 for o in data)


# --------------------------------------------------------------------------- #
# 3. Retrieve by ID
# --------------------------------------------------------------------------- #

def test_get_order_by_id(client, admin_headers, create):
    created = create()

    response = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["message"] == "Order retrieved successfully"
    assert response.json()["data"] == created


# --------------------------------------------------------------------------- #
# 4. Update
# --------------------------------------------------------------------------- #

def test_update_order_recalculates_and_keeps_number_and_status(client, admin_headers, create, payload, refs, db):
    created = create()
    updated = payload(
        customer_id=str(refs["customer2"].id),
        items=[item(refs["p2"], 4, 12.25)],
        shipping_address="10 Downing Street, London",
        notes="Updated delivery window",
    )

    response = client.put(f"{BASE_URL}/{created['id']}", json=updated, headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["message"] == "Order updated successfully"
    data = response.json()["data"]
    assert data["id"] == created["id"]
    assert data["customer_id"] == str(refs["customer2"].id)
    assert [(i["product_id"], i["quantity"], i["subtotal"]) for i in data["items"]] == [(str(refs["p2"].id), 4, 49.0)]
    assert data["total_amount"] == 49.0
    assert data["notes"] == "Updated delivery window"
    assert data["order_number"] == created["order_number"]
    assert data["status"] == "PENDING"

    assert counts(db) == (1, 1)  # old lines replaced, not appended
    assert stored(db, created["id"]).total_amount == Decimal("49.00")
    assert client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers).json()["data"] == data


def test_update_does_not_change_other_orders(client, admin_headers, create, payload, refs, db):
    first = create()
    second = create()

    client.put(f"{BASE_URL}/{second['id']}", json=payload(items=[item(refs["p1"], 1, 1.0)]), headers=admin_headers)

    assert client.get(f"{BASE_URL}/{first['id']}", headers=admin_headers).json()["data"] == first


# --------------------------------------------------------------------------- #
# 5. Delete
# --------------------------------------------------------------------------- #

def test_delete_order_removes_order_and_items(client, admin_headers, create, db):
    created = create()

    response = client.delete(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["message"] == "Order deleted successfully"
    assert response.json()["data"] == created
    assert counts(db) == (0, 0)
    assert client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers).status_code == 404


# --------------------------------------------------------------------------- #
# 6. Nonexistent order -> 404
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(("method", "send_body"), [("GET", False), ("PUT", True), ("DELETE", False)])
def test_nonexistent_order_returns_404(client, admin_headers, payload, method, send_body):
    kwargs = {"headers": admin_headers}
    if send_body:
        kwargs["json"] = payload()

    response = client.request(method, f"{BASE_URL}/{uuid.uuid4()}", **kwargs)

    assert response.status_code == 404
    assert response.json()["detail"] == "Order not found"


def test_deleting_twice_returns_404(client, admin_headers, create):
    created = create()
    client.delete(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert client.delete(f"{BASE_URL}/{created['id']}", headers=admin_headers).status_code == 404


# --------------------------------------------------------------------------- #
# Foreign-key validation and all-or-nothing writes
# --------------------------------------------------------------------------- #

def test_unknown_customer_returns_404_and_creates_nothing(client, admin_headers, payload, db):
    response = client.post(BASE_URL, json=payload(customer_id=str(uuid.uuid4())), headers=admin_headers)

    assert response.status_code == 404
    assert response.json()["detail"] == "Customer not found"
    assert counts(db) == (0, 0)


def test_unknown_product_returns_404_and_creates_nothing(client, admin_headers, payload, refs, db):
    missing = uuid.uuid4()
    data = payload(items=[item(refs["p1"]), {"product_id": str(missing), "quantity": 1, "unit_price": 1}])

    response = client.post(BASE_URL, json=data, headers=admin_headers)

    assert response.status_code == 404
    assert response.json()["detail"] == f"Product not found: {missing}"
    # No partial order: the valid first line was not stored either.
    assert counts(db) == (0, 0)


def test_update_with_unknown_product_changes_nothing(client, admin_headers, create, payload, db):
    created = create()

    response = client.put(
        f"{BASE_URL}/{created['id']}",
        json=payload(items=[{"product_id": str(uuid.uuid4()), "quantity": 1, "unit_price": 1}]),
        headers=admin_headers,
    )

    assert response.status_code == 404
    assert client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers).json()["data"] == created


def test_failure_midway_through_update_rolls_back(admin_headers, create, payload, refs, db, monkeypatch):
    """The old lines are deleted (flushed) before the new totals are applied.
    A failure at that point must roll the whole update back."""
    created = create()

    def explode(order, total):
        raise RuntimeError("simulated failure after old items were deleted")

    monkeypatch.setattr(orders_module, "_apply_totals", explode)
    failing_client = TestClient(app, raise_server_exceptions=False)

    response = failing_client.put(
        f"{BASE_URL}/{created['id']}",
        json=payload(items=[item(refs["p1"], 9, 9)]),
        headers=admin_headers,
    )

    assert response.status_code == 500
    order = stored(db, created["id"])
    assert counts(db) == (1, 2)
    assert order.total_amount == Decimal("56.48")
    assert [i.quantity for i in order.items] == [2, 3]


def test_order_amount_above_numeric_limit_returns_422(client, admin_headers, payload, refs, db):
    response = client.post(
        BASE_URL,
        json=payload(items=[item(refs["p1"], 2_000_000_000, 9999.99)]),
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Order amount exceeds the maximum supported value"
    assert counts(db) == (0, 0)


# --------------------------------------------------------------------------- #
# 7. Invalid input -> 422
# --------------------------------------------------------------------------- #

INVALID_CASES = [
    ("missing-customer_id", lambda p, r: {k: v for k, v in p().items() if k != "customer_id"}),
    ("missing-items", lambda p, r: {k: v for k, v in p().items() if k != "items"}),
    ("missing-shipping_address", lambda p, r: {k: v for k, v in p().items() if k != "shipping_address"}),
    ("missing-billing_address", lambda p, r: {k: v for k, v in p().items() if k != "billing_address"}),
    ("empty-items", lambda p, r: p(items=[])),
    ("customer_id-not-a-uuid", lambda p, r: p(customer_id="abc")),
    ("customer_id-integer", lambda p, r: p(customer_id=1)),
    ("shipping_address-too-short", lambda p, r: p(shipping_address="abc")),
    ("billing_address-too-short", lambda p, r: p(billing_address="ab")),
    ("item-missing-product_id", lambda p, r: p(items=[{"quantity": 1, "unit_price": 1}])),
    ("item-missing-quantity", lambda p, r: p(items=[{"product_id": str(r["p1"].id), "unit_price": 1}])),
    ("item-missing-unit_price", lambda p, r: p(items=[{"product_id": str(r["p1"].id), "quantity": 1}])),
    ("item-product_id-integer", lambda p, r: p(items=[{"product_id": 1, "quantity": 1, "unit_price": 1}])),
    ("item-quantity-zero", lambda p, r: p(items=[item(r["p1"], 0)])),
    ("item-quantity-negative", lambda p, r: p(items=[item(r["p1"], -2)])),
    ("item-quantity-not-an-integer", lambda p, r: p(items=[item(r["p1"], 1.5)])),
    ("item-quantity-above-int-max", lambda p, r: p(items=[item(r["p1"], 2_147_483_648)])),
    ("item-unit_price-zero", lambda p, r: p(items=[item(r["p1"], 1, 0)])),
    ("item-unit_price-negative", lambda p, r: p(items=[item(r["p1"], 1, -5.0)])),
    ("item-unit_price-three-decimals", lambda p, r: p(items=[item(r["p1"], 1, 1.005)])),
    ("one-of-many-items-invalid", lambda p, r: p(items=[item(r["p1"]), item(r["p2"], 0)])),
]


@pytest.mark.parametrize("build", [pytest.param(b, id=name) for name, b in INVALID_CASES])
def test_create_order_with_invalid_input_returns_422(client, admin_headers, payload, refs, db, build):
    response = client.post(BASE_URL, json=build(payload, refs), headers=admin_headers)

    assert response.status_code == 422
    assert counts(db) == (0, 0)


def test_rejected_orders_do_not_consume_order_numbers(client, admin_headers, payload, create):
    client.post(BASE_URL, json=payload(items=[]), headers=admin_headers)
    client.post(BASE_URL, json=payload(customer_id=str(uuid.uuid4())), headers=admin_headers)

    assert create()["order_number"] == "ORD-00001"


def test_update_order_with_invalid_input_returns_422(client, admin_headers, create, payload, db):
    created = create()

    response = client.put(f"{BASE_URL}/{created['id']}", json=payload(items=[]), headers=admin_headers)

    assert response.status_code == 422
    assert counts(db) == (1, 2)


@pytest.mark.parametrize("bad_id", ["abc", "1", "1.5"])
def test_invalid_order_id_returns_422(client, admin_headers, bad_id):
    assert client.get(f"{BASE_URL}/{bad_id}", headers=admin_headers).status_code == 422


# --------------------------------------------------------------------------- #
# 8. Authentication -> 401
# --------------------------------------------------------------------------- #

ALL_ENDPOINTS = [
    pytest.param("GET", "", False, id="list"),
    pytest.param("GET", "/{id}", False, id="get"),
    pytest.param("POST", "", True, id="create"),
    pytest.param("PUT", "/{id}", True, id="update"),
    pytest.param("DELETE", "/{id}", False, id="delete"),
]


@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_missing_token_returns_401(client, payload, db, method, path, send_body):
    kwargs = {"json": payload()} if send_body else {}

    response = client.request(method, BASE_URL + path.format(id=uuid.uuid4()), **kwargs)

    assert response.status_code == 401
    assert counts(db) == (0, 0)


@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_invalid_token_returns_401(client, payload, method, path, send_body):
    kwargs = {"headers": {"Authorization": "Bearer not-a-valid-jwt"}}
    if send_body:
        kwargs["json"] = payload()

    assert client.request(method, BASE_URL + path.format(id=uuid.uuid4()), **kwargs).status_code == 401


# --------------------------------------------------------------------------- #
# 9-11. Authorization
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_user_without_role_gets_403(client, no_role_headers, create, payload, db, method, path, send_body):
    existing = create()
    kwargs = {"headers": no_role_headers}
    if send_body:
        kwargs["json"] = payload()

    response = client.request(method, BASE_URL + path.format(id=existing["id"]), **kwargs)

    assert response.status_code == 403
    assert counts(db) == (1, 2)


@pytest.mark.parametrize("role", ["MANAGER", "SALES", "ANALYST"])
def test_non_admin_roles_cannot_delete_orders(client, create, headers_for_role, db, role):
    existing = create()

    response = client.delete(f"{BASE_URL}/{existing['id']}", headers=headers_for_role(role))

    assert response.status_code == 403
    assert counts(db) == (1, 2)


def test_admin_can_delete_orders(client, admin_headers, create, db):
    existing = create()

    assert client.delete(f"{BASE_URL}/{existing['id']}", headers=admin_headers).status_code == 200
    assert counts(db) == (0, 0)


ROLE_MATRIX = {
    "MANAGER": {"list": 200, "get": 200, "create": 201, "update": 200, "delete": 403},
    "SALES": {"list": 200, "get": 200, "create": 201, "update": 200, "delete": 403},
    "ANALYST": {"list": 200, "get": 200, "create": 403, "update": 403, "delete": 403},
}


@pytest.mark.parametrize("role", ROLE_MATRIX)
def test_role_permissions_match_matrix(client, create, payload, refs, headers_for_role, db, role):
    original = create()
    headers = headers_for_role(role)
    url = f"{BASE_URL}/{original['id']}"
    expected = ROLE_MATRIX[role]

    actual = {
        "list": client.get(BASE_URL, headers=headers).status_code,
        "get": client.get(url, headers=headers).status_code,
        # Catalogue prices, so every role allowed to write passes the pricing rule.
        "create": client.post(BASE_URL, json=payload(items=[item(refs["p1"], 2, 25.0)]), headers=headers).status_code,
        "update": client.put(url, json=payload(items=[item(refs["p1"], 1, 25.0)]), headers=headers).status_code,
        "delete": client.delete(url, headers=headers).status_code,
    }

    assert actual == expected
    assert stored(db, original["id"]) is not None
    if expected["update"] == 403:
        assert stored(db, original["id"]).total_amount == Decimal("56.48")


@pytest.mark.parametrize("role", ["MANAGER", "SALES"])
def test_allowed_roles_create_and_update_correctly(client, payload, refs, headers_for_role, role):
    headers = headers_for_role(role)
    catalogue = [item(refs["p1"], 2, 25.0), item(refs["p2"], 3, 25.0)]

    created = client.post(BASE_URL, json=payload(items=catalogue), headers=headers)
    assert created.status_code == 201, created.text
    assert created.json()["data"]["total_amount"] == 125.0

    updated = client.put(
        f"{BASE_URL}/{created.json()['data']['id']}",
        json=payload(items=[item(refs["p1"], 10, 25.0)]),
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["total_amount"] == 250.0


# --------------------------------------------------------------------------- #
# Server-side pricing (Day 29)
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("role", ["ADMIN", "MANAGER"])
def test_managers_and_admins_can_agree_any_price(client, payload, refs, headers_for_role, role):
    response = client.post(BASE_URL, json=payload(items=[item(refs["p1"], 2, 19.99)]), headers=headers_for_role(role))

    assert response.status_code == 201, response.text
    assert response.json()["data"]["total_amount"] == 39.98


def test_sales_cannot_create_an_order_below_the_catalogue_price(client, payload, refs, headers_for_role, db):
    response = client.post(BASE_URL, json=payload(items=[item(refs["p1"], 2, 0.01)]), headers=headers_for_role("SALES"))

    assert response.status_code == 422
    assert "catalogue price 25.00" in response.json()["detail"]
    assert "PRD-001" in response.json()["detail"]
    assert counts(db) == (0, 0)


def test_sales_cannot_change_a_price_when_updating(client, create, payload, refs, headers_for_role, db):
    existing = create(items=[item(refs["p1"], 2, 25.0)])

    response = client.put(
        f"{BASE_URL}/{existing['id']}", json=payload(items=[item(refs["p1"], 2, 30.0)]), headers=headers_for_role("SALES")
    )

    assert response.status_code == 422
    assert stored(db, existing["id"]).total_amount == Decimal("50.00")


def test_sales_may_keep_a_price_already_agreed_on_the_order(client, create, payload, refs, headers_for_role, db):
    # A manager agreed a discount; the catalogue price is 25.00.
    existing = create(items=[item(refs["p1"], 2, 19.99)])

    response = client.put(
        f"{BASE_URL}/{existing['id']}",
        json=payload(items=[item(refs["p1"], 5, 19.99)], notes="Customer wants more"),
        headers=headers_for_role("SALES"),
    )

    assert response.status_code == 200, response.text
    assert response.json()["data"]["total_amount"] == 99.95


def test_sales_uses_the_new_catalogue_price_after_a_price_change(client, create, payload, refs, headers_for_role, db):
    existing = create(items=[item(refs["p1"], 1, 25.0)])
    refs["p1"].unit_price = Decimal("27.50")
    db.commit()

    # 25.00 is kept from the order, 27.50 is the new catalogue price.
    for price, expected in ((26.0, 422), (25.0, 200), (27.5, 200)):
        response = client.put(
            f"{BASE_URL}/{existing['id']}", json=payload(items=[item(refs["p1"], 1, price)]), headers=headers_for_role("SALES")
        )
        assert response.status_code == expected, (price, response.text)
