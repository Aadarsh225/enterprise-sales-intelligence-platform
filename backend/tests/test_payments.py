"""Tests for payments recorded against orders, and the order payment summary.

Payments follow the order access rules (RULES["orders"] in test_permissions.py).
Each test creates its own order of 100.00 through the API.
"""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.main import app
from app.models import Order, Payment
from tests.test_permissions import ALL_ROLES, RULES

API = settings.API_V1_PREFIX
client = TestClient(app)


@pytest.fixture
def order(admin_headers, make_customer, make_product) -> dict:
    """An order totalling 100.00 (4 x 25.00)."""
    customer = make_customer("PAY-CUST")
    product = make_product("PAY-PRD", unit_price="25.00")
    response = client.post(
        f"{API}/orders",
        json={
            "customer_id": str(customer.id),
            "items": [{"product_id": str(product.id), "quantity": 4, "unit_price": "25.00"}],
            "shipping_address": "1 Market Street, Springfield",
            "billing_address": "1 Market Street, Springfield",
        },
        headers=admin_headers,
    )
    assert response.status_code == 201
    return response.json()["data"]


def pay(order: dict, headers: dict, amount="40.00", **fields):
    body = {"order_id": order["id"], "payment_method": "CARD", "amount": amount, **fields}
    return client.post(f"{API}/payments", json=body, headers=headers)


def get_order(order: dict, headers: dict) -> dict:
    return client.get(f"{API}/orders/{order['id']}", headers=headers).json()["data"]


# --------------------------------------------------------------------------- #
# Recording payments and the order summary
# --------------------------------------------------------------------------- #

def test_new_order_is_unpaid(order):
    assert order["amount_paid"] == 0
    assert order["amount_pending"] == 0
    assert order["balance_due"] == 100.0
    assert order["payment_status"] == "UNPAID"


def test_record_payment(order, admin_headers, db):
    response = pay(order, admin_headers, "40.00", payment_reference="TXN-0001")

    assert response.status_code == 201
    payment = response.json()["data"]
    assert payment["order_id"] == order["id"]
    assert payment["order_number"] == order["order_number"]
    assert payment["payment_reference"] == "TXN-0001"
    assert payment["payment_method"] == "CARD"
    assert payment["payment_status"] == "COMPLETED"  # default
    assert payment["amount"] == 40.0
    assert datetime.fromisoformat(payment["transaction_date"]).tzinfo is not None

    stored = db.scalars(select(Payment)).one()
    assert stored.amount == Decimal("40.00")

    summary = get_order(order, admin_headers)
    assert (summary["amount_paid"], summary["balance_due"], summary["payment_status"]) == (40.0, 60.0, "PARTIALLY_PAID")


def test_reference_is_generated_when_omitted(order, admin_headers):
    reference = pay(order, admin_headers).json()["data"]["payment_reference"]

    assert reference.startswith("PAY-") and len(reference) == len("PAY-20261210-3F9A1C2B")


def test_full_payment_marks_order_paid(order, admin_headers):
    pay(order, admin_headers, "60.00")
    pay(order, admin_headers, "40.00", payment_method="CASH")

    summary = get_order(order, admin_headers)
    assert (summary["amount_paid"], summary["balance_due"], summary["payment_status"]) == (100.0, 0.0, "PAID")
    listed = client.get(f"{API}/orders", headers=admin_headers).json()["data"]
    assert listed[0]["payment_status"] == "PAID"


def test_pending_payment_counts_as_pending_not_paid(order, admin_headers):
    pay(order, admin_headers, "30.00", payment_status="PENDING")

    summary = get_order(order, admin_headers)
    assert (summary["amount_paid"], summary["amount_pending"], summary["payment_status"]) == (0.0, 30.0, "UNPAID")


def test_decimal_amounts_are_exact(order, admin_headers):
    for _ in range(3):
        pay(order, admin_headers, "33.33")
    pay(order, admin_headers, "0.01")

    summary = get_order(order, admin_headers)
    assert summary["amount_paid"] == 100.0 and summary["payment_status"] == "PAID"


# --------------------------------------------------------------------------- #
# Balance rules
# --------------------------------------------------------------------------- #

def test_overpayment_is_rejected(order, admin_headers, db):
    pay(order, admin_headers, "90.00")

    response = pay(order, admin_headers, "10.01")

    assert response.status_code == 422
    assert response.json()["detail"] == "Payment exceeds the order's outstanding balance"
    assert len(db.scalars(select(Payment)).all()) == 1


def test_pending_payments_reserve_the_balance(order, admin_headers):
    pay(order, admin_headers, "80.00", payment_status="PENDING")

    assert pay(order, admin_headers, "30.00").status_code == 422
    assert pay(order, admin_headers, "20.00").status_code == 201


@pytest.mark.parametrize("status", ["FAILED", "CANCELLED"])
def test_failed_and_cancelled_payments_do_not_count(order, admin_headers, status):
    pay(order, admin_headers, "100.00", payment_status=status)

    assert pay(order, admin_headers, "100.00").status_code == 201


def test_cancelled_order_cannot_take_payments(order, admin_headers, db):
    db.get(Order, uuid.UUID(order["id"])).order_status = "CANCELLED"
    db.commit()

    response = pay(order, admin_headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "Cannot record a payment for a cancelled order"


def test_order_total_cannot_drop_below_amount_paid(order, admin_headers, make_product):
    pay(order, admin_headers, "60.00")
    product_id = order["items"][0]["product_id"]
    body = {
        "customer_id": order["customer_id"],
        "items": [{"product_id": product_id, "quantity": 2, "unit_price": "25.00"}],  # 50.00
        "shipping_address": order["shipping_address"],
        "billing_address": order["billing_address"],
    }

    response = client.put(f"{API}/orders/{order['id']}", json=body, headers=admin_headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "Order total cannot be less than the amount already paid or pending"
    assert get_order(order, admin_headers)["total_amount"] == 100.0

    body["items"][0]["quantity"] = 3  # 75.00 still covers the 60.00 paid
    assert client.put(f"{API}/orders/{order['id']}", json=body, headers=admin_headers).status_code == 200


def test_order_with_payments_cannot_be_deleted(order, admin_headers, db):
    pay(order, admin_headers)

    response = client.delete(f"{API}/orders/{order['id']}", headers=admin_headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "Order has payments and cannot be deleted"
    db.expire_all()
    assert db.get(Order, uuid.UUID(order["id"])) is not None


# --------------------------------------------------------------------------- #
# Updating, refunding and deleting
# --------------------------------------------------------------------------- #

def test_pending_payment_can_be_edited_and_completed(order, admin_headers):
    payment = pay(order, admin_headers, "30.00", payment_status="PENDING").json()["data"]
    url = f"{API}/payments/{payment['id']}"

    edited = client.put(url, json={"payment_method": "BANK_TRANSFER", "payment_status": "PENDING", "amount": "35.00"}, headers=admin_headers)
    assert edited.status_code == 200
    assert edited.json()["data"]["amount"] == 35.0
    assert edited.json()["data"]["payment_reference"] == payment["payment_reference"]  # kept

    completed = client.put(url, json={"payment_method": "BANK_TRANSFER", "payment_status": "COMPLETED", "amount": "35.00"}, headers=admin_headers)
    assert completed.status_code == 200
    assert get_order(order, admin_headers)["amount_paid"] == 35.0


def test_completed_payment_can_only_be_refunded(order, admin_headers):
    payment = pay(order, admin_headers, "40.00").json()["data"]
    url = f"{API}/payments/{payment['id']}"

    changed = client.put(url, json={"payment_method": "CARD", "payment_status": "COMPLETED", "amount": "45.00"}, headers=admin_headers)
    assert changed.status_code == 409
    assert changed.json()["detail"] == "Only pending payments can be edited; a completed payment can only be refunded"

    back_to_pending = client.put(url, json={"payment_method": "CARD", "payment_status": "PENDING", "amount": "40.00"}, headers=admin_headers)
    assert back_to_pending.status_code == 409

    refunded = client.put(url, json={"payment_method": "CARD", "payment_status": "REFUNDED", "amount": "40.00"}, headers=admin_headers)
    assert refunded.status_code == 200
    summary = get_order(order, admin_headers)
    assert (summary["amount_paid"], summary["payment_status"]) == (0.0, "UNPAID")

    again = client.put(url, json={"payment_method": "CARD", "payment_status": "COMPLETED", "amount": "40.00"}, headers=admin_headers)
    assert again.status_code == 409


def test_completing_a_pending_payment_respects_the_balance(order, admin_headers):
    pending = pay(order, admin_headers, "50.00", payment_status="PENDING").json()["data"]
    pay(order, admin_headers, "50.00")
    url = f"{API}/payments/{pending['id']}"

    grow = client.put(url, json={"payment_method": "CARD", "payment_status": "COMPLETED", "amount": "50.01"}, headers=admin_headers)
    assert grow.status_code == 422
    ok = client.put(url, json={"payment_method": "CARD", "payment_status": "COMPLETED", "amount": "50.00"}, headers=admin_headers)
    assert ok.status_code == 200


@pytest.mark.parametrize("status", ["PENDING", "FAILED", "CANCELLED"])
def test_non_final_payments_can_be_deleted(order, admin_headers, db, status):
    payment = pay(order, admin_headers, payment_status=status).json()["data"]

    response = client.delete(f"{API}/payments/{payment['id']}", headers=admin_headers)

    assert response.status_code == 200
    assert db.scalars(select(Payment)).first() is None


@pytest.mark.parametrize("final_status", ["COMPLETED", "REFUNDED"])
def test_completed_and_refunded_payments_cannot_be_deleted(order, admin_headers, db, final_status):
    payment = pay(order, admin_headers).json()["data"]
    if final_status == "REFUNDED":
        client.put(f"{API}/payments/{payment['id']}", json={"payment_method": "CARD", "payment_status": "REFUNDED", "amount": "40.00"}, headers=admin_headers)

    response = client.delete(f"{API}/payments/{payment['id']}", headers=admin_headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "Completed or refunded payments are financial records and cannot be deleted"
    assert db.scalars(select(Payment)).one() is not None


# --------------------------------------------------------------------------- #
# Listing, validation, references and missing records
# --------------------------------------------------------------------------- #

def test_list_and_filter_by_order(order, admin_headers, make_customer, make_product):
    pay(order, admin_headers, "10.00", transaction_date=(datetime.now(timezone.utc) - timedelta(days=2)).isoformat())
    pay(order, admin_headers, "20.00")
    customer = make_customer("PAY-CUST-2")
    product = make_product("PAY-PRD-2", unit_price="10.00")
    other = client.post(
        f"{API}/orders",
        json={
            "customer_id": str(customer.id),
            "items": [{"product_id": str(product.id), "quantity": 1, "unit_price": "10.00"}],
            "shipping_address": "2 Other Road",
            "billing_address": "2 Other Road",
        },
        headers=admin_headers,
    ).json()["data"]
    pay(other, admin_headers, "5.00")

    everything = client.get(f"{API}/payments", headers=admin_headers).json()["data"]
    mine = client.get(f"{API}/payments", params={"order_id": order["id"]}, headers=admin_headers).json()["data"]

    assert len(everything) == 3
    assert [p["amount"] for p in mine] == [20.0, 10.0]  # newest first
    assert client.get(f"{API}/payments", params={"order_id": "nope"}, headers=admin_headers).status_code == 422


def test_duplicate_reference_is_rejected(order, admin_headers):
    pay(order, admin_headers, "10.00", payment_reference="TXN-DUP")

    response = pay(order, admin_headers, "10.00", payment_reference="TXN-DUP")

    assert response.status_code == 409
    assert response.json()["detail"] == "Payment reference already exists"


def test_future_transaction_date_is_rejected(order, admin_headers):
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()

    response = pay(order, admin_headers, transaction_date=future)

    assert response.status_code == 422
    assert response.json()["detail"] == "Transaction date cannot be in the future"


@pytest.mark.parametrize(
    "fields",
    [
        {"amount": "0"},
        {"amount": "-5.00"},
        {"amount": "1.005"},
        {"amount": "12345678901.00"},
        {"payment_method": "CHEQUE"},
        {"payment_status": "DONE"},
        {"payment_reference": "ab"},
        {"transaction_date": "2026-01-01T10:00:00"},  # no time zone
    ],
    ids=["zero", "negative", "three-decimals", "too-large", "bad-method", "bad-status", "short-reference", "naive-date"],
)
def test_invalid_payment_bodies_are_rejected(order, admin_headers, db, fields):
    response = pay(order, admin_headers, **{"amount": "10.00", **fields})

    assert response.status_code == 422
    assert db.scalars(select(Payment)).first() is None


def test_unknown_order_returns_404(admin_headers):
    response = client.post(
        f"{API}/payments",
        json={"order_id": str(uuid.uuid4()), "payment_method": "CARD", "amount": "10.00"},
        headers=admin_headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Order not found"


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
def test_unknown_payment_returns_404(admin_headers, method):
    kwargs = {"json": {"payment_method": "CARD", "amount": "10.00"}} if method == "PUT" else {}

    response = client.request(method, f"{API}/payments/{uuid.uuid4()}", headers=admin_headers, **kwargs)

    assert response.status_code == 404
    assert response.json()["detail"] == "Payment not found"


# --------------------------------------------------------------------------- #
# Role-based access: identical to the order rules
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("role", ALL_ROLES)
def test_access_follows_order_rules(order, admin_headers, headers_for_role, role):
    rules = RULES["orders"]
    existing = pay(order, admin_headers, "10.00", payment_status="PENDING").json()["data"]
    headers = headers_for_role(role)
    item = f"{API}/payments/{existing['id']}"

    outcomes = {
        "list": client.get(f"{API}/payments", headers=headers).status_code,
        "get": client.get(item, headers=headers).status_code,
        "create": pay(order, headers, "10.00").status_code,
        "update": client.put(item, json={"payment_method": "CASH", "payment_status": "PENDING", "amount": "10.00"}, headers=headers).status_code,
        "delete": client.delete(item, headers=headers).status_code,
    }

    for action, status_code in outcomes.items():
        allowed = role in rules[action]
        expected = {"create": 201}.get(action, 200) if allowed else 403
        assert status_code == expected, (action, status_code)


def test_no_role_and_anonymous_are_refused(order, no_role_headers):
    assert client.get(f"{API}/payments", headers=no_role_headers).status_code == 403
    assert pay(order, no_role_headers).status_code == 403
    assert client.get(f"{API}/payments").status_code == 401
