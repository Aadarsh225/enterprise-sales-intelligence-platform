"""Tests for customer addresses and purchase history (Day 18)."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.config import settings
from app.main import app
from app.models import Order
from app.models.audit import AuditLog
from app.models.customers import CustomerAddress

API = settings.API_V1_PREFIX
client = TestClient(app)
MISSING_ID = "00000000-0000-4000-8000-000000000999"


def address_body(**fields) -> dict:
    return {
        "address_type": "SHIPPING",
        "address_line_1": "1 Market Street",
        "city": "Pune",
        "country": "India",
        **fields,
    }


def add_address(headers, customer_id, **fields):
    response = client.post(f"{API}/customers/{customer_id}/addresses", json=address_body(**fields), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def addresses(headers, customer_id):
    response = client.get(f"{API}/customers/{customer_id}/addresses", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["data"]


# --------------------------------------------------------------------------- #
# Addresses
# --------------------------------------------------------------------------- #

def test_add_and_list_addresses(admin_headers, make_customer):
    customer = make_customer()
    created = add_address(
        admin_headers,
        customer.id,
        address_line_2="  Floor 2 ",
        state_province="Maharashtra",
        postal_code="411001",
        is_default=True,
    )
    assert created["customer_id"] == str(customer.id)
    assert created["address_line_2"] == "Floor 2"
    assert created["is_default"] is True
    add_address(admin_headers, customer.id, address_type="BILLING", address_line_1="9 Bank Road", postal_code="  ")

    listed = addresses(admin_headers, customer.id)
    assert [(a["address_type"], a["address_line_1"]) for a in listed] == [
        ("BILLING", "9 Bank Road"),
        ("SHIPPING", "1 Market Street"),
    ]
    assert listed[0]["postal_code"] is None


def test_one_default_per_type(admin_headers, db, make_customer):
    customer = make_customer()
    first = add_address(admin_headers, customer.id, is_default=True)
    billing = add_address(admin_headers, customer.id, address_type="BILLING", is_default=True)
    second = add_address(admin_headers, customer.id, address_line_1="2 Dock Road", is_default=True)

    defaults = {a["id"]: a["is_default"] for a in addresses(admin_headers, customer.id)}
    assert defaults == {first["id"]: False, second["id"]: True, billing["id"]: True}

    response = client.put(
        f"{API}/customers/{customer.id}/addresses/{first['id']}",
        json=address_body(is_default=True),
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    defaults = {a["id"]: a["is_default"] for a in addresses(admin_headers, customer.id)}
    assert defaults == {first["id"]: True, second["id"]: False, billing["id"]: True}

    # Each address that lost its flag is recorded in the audit log.
    db.expire_all()
    cleared = db.scalars(
        select(AuditLog).where(AuditLog.resource_type == "customer_addresses", AuditLog.action == "UPDATE")
    ).all()
    assert {str(e.resource_id) for e in cleared} == {first["id"], second["id"]}


def test_defaults_are_per_customer(admin_headers, make_customer):
    one, two = make_customer(), make_customer()
    a = add_address(admin_headers, one.id, is_default=True)
    add_address(admin_headers, two.id, is_default=True)
    assert addresses(admin_headers, one.id)[0]["id"] == a["id"]
    assert addresses(admin_headers, one.id)[0]["is_default"] is True


def test_update_and_delete_address(admin_headers, make_customer):
    customer = make_customer()
    created = add_address(admin_headers, customer.id)
    response = client.put(
        f"{API}/customers/{customer.id}/addresses/{created['id']}",
        json=address_body(address_type="OFFICE", city="Mumbai"),
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    assert (response.json()["data"]["address_type"], response.json()["data"]["city"]) == ("OFFICE", "Mumbai")

    response = client.delete(f"{API}/customers/{customer.id}/addresses/{created['id']}", headers=admin_headers)
    assert response.status_code == 200, response.text
    assert response.json()["data"]["id"] == created["id"]
    assert addresses(admin_headers, customer.id) == []


def test_address_of_another_customer_is_not_found(admin_headers, make_customer):
    owner, other = make_customer(), make_customer()
    created = add_address(admin_headers, owner.id)
    for method in ("put", "delete"):
        response = client.request(
            method,
            f"{API}/customers/{other.id}/addresses/{created['id']}",
            json=address_body() if method == "put" else None,
            headers=admin_headers,
        )
        assert response.status_code == 404
        assert response.json()["detail"] == "Address not found"


def test_missing_customer_returns_404(admin_headers):
    assert client.get(f"{API}/customers/{MISSING_ID}/addresses", headers=admin_headers).status_code == 404
    response = client.post(f"{API}/customers/{MISSING_ID}/addresses", json=address_body(), headers=admin_headers)
    assert response.status_code == 404
    assert response.json()["detail"] == "Customer not found"


@pytest.mark.parametrize(
    "fields",
    [
        {"address_type": "MOON"},
        {"address_line_1": "   "},
        {"city": ""},
        {"country": "I"},
        {"postal_code": "x" * 21},
        {"address_line_1": "x" * 256},
    ],
)
def test_invalid_address_returns_422(admin_headers, make_customer, fields):
    customer = make_customer()
    response = client.post(f"{API}/customers/{customer.id}/addresses", json=address_body(**fields), headers=admin_headers)
    assert response.status_code == 422, response.text


@pytest.mark.parametrize("role, can_write", [("MANAGER", True), ("SALES", True), ("ANALYST", False)])
def test_address_access_follows_customer_rules(headers_for_role, admin_headers, make_customer, role, can_write):
    customer = make_customer()
    existing = add_address(admin_headers, customer.id)
    headers = headers_for_role(role)
    assert client.get(f"{API}/customers/{customer.id}/addresses", headers=headers).status_code == 200

    expected = 201 if can_write else 403
    response = client.post(f"{API}/customers/{customer.id}/addresses", json=address_body(), headers=headers)
    assert response.status_code == expected
    expected = 200 if can_write else 403
    response = client.delete(f"{API}/customers/{customer.id}/addresses/{existing['id']}", headers=headers)
    assert response.status_code == expected


def test_no_role_cannot_read_addresses(no_role_headers, make_customer):
    customer = make_customer()
    assert client.get(f"{API}/customers/{customer.id}/addresses", headers=no_role_headers).status_code == 403


def test_deleting_a_customer_removes_its_addresses(admin_headers, db, make_customer):
    customer = make_customer()
    add_address(admin_headers, customer.id)
    assert client.delete(f"{API}/customers/{customer.id}", headers=admin_headers).status_code == 200
    db.expire_all()
    assert db.scalars(select(CustomerAddress)).all() == []


# --------------------------------------------------------------------------- #
# Purchase history
# --------------------------------------------------------------------------- #

def place_order(headers, customer, lines):
    response = client.post(
        f"{API}/orders",
        json={
            "customer_id": str(customer.id),
            "items": [{"product_id": str(p.id), "quantity": q, "unit_price": price} for p, q, price in lines],
            "shipping_address": "1 Market Street",
            "billing_address": "1 Market Street",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def history(headers, customer_id):
    response = client.get(f"{API}/customers/{customer_id}/purchase-history", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_empty_history(admin_headers, make_customer):
    customer = make_customer()
    data = history(admin_headers, customer.id)
    assert data["summary"] == {
        "order_count": 0,
        "cancelled_count": 0,
        "total_spent": 0.0,
        "average_order_value": 0.0,
        "amount_paid": 0.0,
        "balance_due": 0.0,
        "first_order_date": None,
        "last_order_date": None,
    }
    assert data["orders"] == [] and data["top_products"] == []


def test_history_totals_orders_and_top_products(admin_headers, db, make_customer, make_product):
    customer = make_customer()
    other = make_customer()
    laptop = make_product("LAP-1", name="Laptop", quantity=20)
    mouse = make_product("MOU-1", name="Mouse", quantity=20)

    first = place_order(admin_headers, customer, [(laptop, 1, "100.00"), (mouse, 2, "5.00")])
    second = place_order(admin_headers, customer, [(mouse, 3, "5.00")])
    cancelled = place_order(admin_headers, customer, [(laptop, 5, "100.00")])
    place_order(admin_headers, other, [(laptop, 9, "100.00")])
    db.execute(update(Order).where(Order.id == first["id"]).values(order_date=datetime(2026, 1, 5, tzinfo=timezone.utc)))
    db.execute(update(Order).where(Order.id == second["id"]).values(order_date=datetime(2026, 3, 9, tzinfo=timezone.utc)))
    db.execute(update(Order).where(Order.id == cancelled["id"]).values(order_status="CANCELLED"))
    db.commit()
    payment = client.post(
        f"{API}/payments",
        json={"order_id": first["id"], "payment_method": "CASH", "amount": "60.00"},
        headers=admin_headers,
    )
    assert payment.status_code == 201, payment.text

    data = history(admin_headers, customer.id)
    summary = data["summary"]
    assert summary["order_count"] == 2
    assert summary["cancelled_count"] == 1
    assert summary["total_spent"] == 125.0  # 110 + 15
    assert summary["average_order_value"] == 62.5
    assert summary["amount_paid"] == 60.0
    assert summary["balance_due"] == 65.0
    assert summary["first_order_date"].startswith("2026-01-05")
    assert summary["last_order_date"].startswith("2026-03-09")

    by_number = {o["order_number"]: o for o in data["orders"]}
    assert set(by_number) == {first["order_number"], second["order_number"], cancelled["order_number"]}
    assert by_number[first["order_number"]]["payment_status"] == "PARTIALLY_PAID"
    assert by_number[first["order_number"]]["item_count"] == 3
    assert by_number[cancelled["order_number"]]["status"] == "CANCELLED"

    assert [(p["product_code"], p["quantity"], p["amount"]) for p in data["top_products"]] == [
        ("LAP-1", 1, 100.0),
        ("MOU-1", 5, 25.0),
    ]


def test_history_orders_newest_first(admin_headers, db, make_customer, make_product):
    customer = make_customer()
    product = make_product(quantity=10)
    old = place_order(admin_headers, customer, [(product, 1, "10.00")])
    new = place_order(admin_headers, customer, [(product, 1, "10.00")])
    db.execute(update(Order).where(Order.id == old["id"]).values(order_date=datetime(2025, 1, 1, tzinfo=timezone.utc)))
    db.commit()
    assert [o["id"] for o in history(admin_headers, customer.id)["orders"]] == [new["id"], old["id"]]


def test_history_access(headers_for_role, no_role_headers, admin_headers, make_customer):
    customer = make_customer()
    for role in ("MANAGER", "SALES", "ANALYST"):
        assert client.get(f"{API}/customers/{customer.id}/purchase-history", headers=headers_for_role(role)).status_code == 200
    assert client.get(f"{API}/customers/{customer.id}/purchase-history", headers=no_role_headers).status_code == 403
    assert client.get(f"{API}/customers/{MISSING_ID}/purchase-history", headers=admin_headers).status_code == 404
