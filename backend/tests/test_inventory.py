"""Tests for inventory: stock levels, the movement ledger, reorder levels and
the stock that orders take and give back.

Inventory follows the product access rules (RULES["products"] in test_permissions.py).
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import settings
from app.main import app
from app.models import InventoryTransaction, Order
from tests.test_permissions import ALL_ROLES, RULES

API = settings.API_V1_PREFIX
INV = f"{API}/inventory"
client = TestClient(app)
MISSING_ID = "00000000-0000-4000-8000-000000000999"


def level(product, headers) -> dict:
    response = client.get(f"{INV}/{product.id}", headers=headers)
    assert response.status_code == 200
    return response.json()["data"]


def move(product, headers, transaction_type="PURCHASE", quantity=5, **fields):
    body = {"product_id": str(product.id), "transaction_type": transaction_type, "quantity": quantity, **fields}
    return client.post(f"{INV}/movements", json=body, headers=headers)


def ledger(headers, product=None) -> list[dict]:
    params = {"product_id": str(product.id)} if product else None
    response = client.get(f"{INV}/movements", params=params, headers=headers)
    assert response.status_code == 200
    return response.json()["data"]


def ledger_count(db, product_id) -> int:
    return db.scalar(
        select(func.count()).select_from(InventoryTransaction).where(InventoryTransaction.product_id == uuid.UUID(str(product_id)))
    )


def place_order(customer, lines, headers):
    """lines: [(product, quantity), ...]"""
    return client.post(
        f"{API}/orders",
        json={
            "customer_id": str(customer.id),
            "items": [{"product_id": str(p.id), "quantity": q, "unit_price": "10.00"} for p, q in lines],
            "shipping_address": "1 Market Street",
            "billing_address": "1 Market Street",
        },
        headers=headers,
    )


def update_order(order_id, customer, lines, headers):
    return client.put(
        f"{API}/orders/{order_id}",
        json={
            "customer_id": str(customer.id),
            "items": [{"product_id": str(p.id), "quantity": q, "unit_price": "10.00"} for p, q in lines],
            "shipping_address": "1 Market Street",
            "billing_address": "1 Market Street",
        },
        headers=headers,
    )


# --------------------------------------------------------------------------- #
# Stock levels and reorder levels
# --------------------------------------------------------------------------- #

def test_stock_level_of_a_product(admin_headers, make_product):
    product = make_product("INV-1", quantity=10)

    data = level(product, admin_headers)

    assert data["product_id"] == str(product.id)
    assert data["product_code"] == "INV-1"
    assert data["product_name"] == "Test Product"
    assert data["quantity_on_hand"] == 10
    assert data["quantity_reserved"] == 0
    assert data["quantity_available"] == 10
    assert data["reorder_level"] == 0
    assert data["low_stock"] is False  # a reorder level of 0 is not tracked


def test_stock_levels_are_listed_by_product_code(admin_headers, make_product):
    make_product("INV-B")
    make_product("INV-A")

    response = client.get(INV, headers=admin_headers)

    assert response.status_code == 200
    assert [row["product_code"] for row in response.json()["data"]] == ["INV-A", "INV-B"]


def test_missing_product_returns_404(admin_headers):
    assert client.get(f"{INV}/{MISSING_ID}", headers=admin_headers).json()["detail"] == "Product not found"
    assert client.get(f"{INV}/{MISSING_ID}", headers=admin_headers).status_code == 404
    response = client.put(f"{INV}/{MISSING_ID}/reorder-level", json={"reorder_level": 1}, headers=admin_headers)
    assert response.status_code == 404


def test_reorder_level_drives_low_stock(admin_headers, make_product):
    product = make_product("INV-LOW", quantity=5)

    response = client.put(f"{INV}/{product.id}/reorder-level", json={"reorder_level": 5}, headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["data"]["reorder_level"] == 5
    assert response.json()["data"]["low_stock"] is True  # at the level counts as low

    client.put(f"{INV}/{product.id}/reorder-level", json={"reorder_level": 4}, headers=admin_headers)
    assert level(product, admin_headers)["low_stock"] is False


def test_low_stock_filter(admin_headers, make_product):
    low = make_product("INV-L", quantity=2)
    make_product("INV-OK", quantity=50)
    client.put(f"{INV}/{low.id}/reorder-level", json={"reorder_level": 3}, headers=admin_headers)

    only_low = client.get(INV, params={"low_stock": "true"}, headers=admin_headers).json()["data"]
    not_low = client.get(INV, params={"low_stock": "false"}, headers=admin_headers).json()["data"]

    assert [row["product_code"] for row in only_low] == ["INV-L"]
    assert [row["product_code"] for row in not_low] == ["INV-OK"]


@pytest.mark.parametrize("body", [{"reorder_level": -1}, {"reorder_level": "many"}, {}, {"reorder_level": 2_147_483_648}])
def test_invalid_reorder_level_returns_422(admin_headers, make_product, body):
    product = make_product()
    assert client.put(f"{INV}/{product.id}/reorder-level", json=body, headers=admin_headers).status_code == 422


# --------------------------------------------------------------------------- #
# Stock movements and the ledger
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    ("transaction_type", "quantity", "expected_change"),
    [("PURCHASE", 5, 5), ("RETURN", 2, 2), ("DAMAGE", 3, -3), ("ADJUSTMENT", -4, -4), ("ADJUSTMENT", 4, 4)],
)
def test_stock_movements(admin, admin_headers, make_product, transaction_type, quantity, expected_change):
    product = make_product("INV-MOVE", quantity=10)

    response = move(product, admin_headers, transaction_type, quantity, notes="Delivery 42")

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["stock"]["quantity_on_hand"] == 10 + expected_change
    entry = data["movement"]
    assert entry["transaction_type"] == transaction_type
    assert entry["quantity"] == expected_change
    assert entry["product_code"] == "INV-MOVE"
    assert entry["notes"] == "Delivery 42"
    assert entry["created_by"] == str(admin.id)
    assert entry["created_by_name"]
    assert entry["reference_type"] is None
    assert level(product, admin_headers)["quantity_on_hand"] == 10 + expected_change


def test_stock_out_cannot_exceed_stock(admin_headers, make_product, db):
    product = make_product("INV-SHORT", quantity=3)

    for transaction_type, quantity in (("DAMAGE", 4), ("ADJUSTMENT", -4)):
        response = move(product, admin_headers, transaction_type, quantity)
        assert response.status_code == 409
        assert response.json()["detail"] == "Insufficient stock for INV-SHORT: 3 available, 4 requested"

    assert level(product, admin_headers)["quantity_on_hand"] == 3
    assert ledger_count(db, product.id) == 0


def test_stock_can_go_to_exactly_zero(admin_headers, make_product):
    product = make_product(quantity=3)
    assert move(product, admin_headers, "DAMAGE", 3).status_code == 201
    assert level(product, admin_headers)["quantity_on_hand"] == 0


def test_stock_cannot_exceed_integer_range(admin_headers, make_product):
    product = make_product(quantity=10)
    response = move(product, admin_headers, "PURCHASE", 2_147_483_647)
    assert response.status_code == 422
    assert response.json()["detail"] == "Stock on hand cannot exceed 2147483647 units"
    assert level(product, admin_headers)["quantity_on_hand"] == 10


@pytest.mark.parametrize(
    "overrides",
    [
        {"quantity": 0},
        {"quantity": -5},  # PURCHASE must be positive
        {"transaction_type": "DAMAGE", "quantity": -1},
        {"transaction_type": "SALE"},  # sales come from orders only
        {"transaction_type": "TRANSFER"},
        {"quantity": 1.5},
        {"quantity": 2_147_483_648},
        {"notes": "x" * 501},
        {"product_id": "not-a-uuid"},
    ],
)
def test_invalid_movement_returns_422(admin_headers, make_product, db, overrides):
    product = make_product(quantity=10)
    body = {"product_id": str(product.id), "transaction_type": "PURCHASE", "quantity": 5, **overrides}

    assert client.post(f"{INV}/movements", json=body, headers=admin_headers).status_code == 422
    assert ledger_count(db, product.id) == 0


def test_movement_for_missing_product_returns_404(admin_headers):
    body = {"product_id": MISSING_ID, "transaction_type": "PURCHASE", "quantity": 1}
    response = client.post(f"{INV}/movements", json=body, headers=admin_headers)
    assert response.status_code == 404
    assert response.json()["detail"] == "Product not found"


def test_ledger_is_newest_first_and_filterable(admin_headers, make_product):
    first = make_product("INV-F1")
    second = make_product("INV-F2")
    move(first, admin_headers, "PURCHASE", 1)
    move(second, admin_headers, "PURCHASE", 2)
    move(first, admin_headers, "DAMAGE", 1)

    everything = ledger(admin_headers)
    mine = ledger(admin_headers, first)

    assert [(e["product_code"], e["quantity"]) for e in everything] == [("INV-F1", -1), ("INV-F2", 2), ("INV-F1", 1)]
    assert [e["quantity"] for e in mine] == [-1, 1]
    assert client.get(f"{INV}/movements", params={"product_id": "nope"}, headers=admin_headers).status_code == 422


# --------------------------------------------------------------------------- #
# Product form quantities go through the ledger
# --------------------------------------------------------------------------- #

def product_body(code="INV-API", quantity=12) -> dict:
    return {"product_code": code, "name": "Ledger Item", "unit_price": "5.00", "cost_price": "2.00", "quantity_on_hand": quantity}


def test_new_product_opening_stock_is_recorded(admin_headers):
    created = client.post(f"{API}/products", json=product_body(quantity=12), headers=admin_headers).json()["data"]
    entries = client.get(f"{INV}/movements", params={"product_id": created["id"]}, headers=admin_headers).json()["data"]

    assert [(e["transaction_type"], e["quantity"], e["notes"]) for e in entries] == [("ADJUSTMENT", 12, "Opening stock")]


def test_new_product_without_stock_has_no_entry(admin_headers, db):
    created = client.post(f"{API}/products", json=product_body(quantity=0), headers=admin_headers).json()["data"]
    assert ledger_count(db, created["id"]) == 0


def test_product_form_quantity_change_is_an_adjustment(admin_headers, db):
    created = client.post(f"{API}/products", json=product_body(quantity=12), headers=admin_headers).json()["data"]

    client.put(f"{API}/products/{created['id']}", json=product_body(quantity=7), headers=admin_headers)
    client.put(f"{API}/products/{created['id']}", json=product_body(quantity=7), headers=admin_headers)  # unchanged

    entries = client.get(f"{INV}/movements", params={"product_id": created["id"]}, headers=admin_headers).json()["data"]
    assert [(e["transaction_type"], e["quantity"]) for e in entries] == [("ADJUSTMENT", -5), ("ADJUSTMENT", 12)]
    assert entries[0]["notes"] == "Set from the product form"


def test_deleting_a_product_removes_its_ledger(admin_headers, db):
    created = client.post(f"{API}/products", json=product_body(quantity=12), headers=admin_headers).json()["data"]

    assert client.delete(f"{API}/products/{created['id']}", headers=admin_headers).status_code == 200
    assert ledger_count(db, created["id"]) == 0


# --------------------------------------------------------------------------- #
# Orders take stock and give it back
# --------------------------------------------------------------------------- #

def test_order_deducts_stock_and_records_a_sale(admin_headers, make_customer, make_product):
    customer = make_customer()
    product = make_product("INV-SOLD", quantity=10)

    response = place_order(customer, [(product, 3)], admin_headers)

    assert response.status_code == 201
    order = response.json()["data"]
    assert level(product, admin_headers)["quantity_on_hand"] == 7
    [entry] = ledger(admin_headers, product)
    assert entry["transaction_type"] == "SALE"
    assert entry["quantity"] == -3
    assert entry["reference_type"] == "ORDER"
    assert entry["reference_id"] == order["id"]
    assert entry["notes"] == f"Order {order['order_number']}"


def test_repeated_product_lines_are_combined(admin_headers, make_customer, make_product):
    customer = make_customer()
    product = make_product("INV-TWICE", quantity=5)

    assert place_order(customer, [(product, 2), (product, 3)], admin_headers).status_code == 201
    assert level(product, admin_headers)["quantity_on_hand"] == 0

    response = place_order(customer, [(product, 1), (product, 1)], admin_headers)
    assert response.status_code == 409
    assert response.json()["detail"] == "Insufficient stock for INV-TWICE: 0 available, 2 requested"


def test_order_beyond_stock_is_refused_and_nothing_is_stored(admin_headers, make_customer, make_product, db):
    customer = make_customer()
    plenty = make_product("INV-PLENTY", quantity=100)
    scarce = make_product("INV-SCARCE", quantity=2)

    response = place_order(customer, [(plenty, 5), (scarce, 3)], admin_headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "Insufficient stock for INV-SCARCE: 2 available, 3 requested"
    assert db.scalar(select(func.count()).select_from(Order)) == 0
    assert level(plenty, admin_headers)["quantity_on_hand"] == 100  # the whole order rolled back
    assert ledger_count(db, plenty.id) == 0


def test_order_update_moves_only_the_difference(admin_headers, make_customer, make_product):
    customer = make_customer()
    kept = make_product("INV-KEPT", quantity=10)
    dropped = make_product("INV-DROP", quantity=10)
    added = make_product("INV-ADD", quantity=10)
    order = place_order(customer, [(kept, 2), (dropped, 4)], admin_headers).json()["data"]

    response = update_order(order["id"], customer, [(kept, 5), (added, 1)], admin_headers)

    assert response.status_code == 200
    assert level(kept, admin_headers)["quantity_on_hand"] == 5  # 2 then 3 more
    assert level(dropped, admin_headers)["quantity_on_hand"] == 10  # returned
    assert level(added, admin_headers)["quantity_on_hand"] == 9
    assert [(e["transaction_type"], e["quantity"]) for e in ledger(admin_headers, kept)] == [("SALE", -3), ("SALE", -2)]
    assert [(e["transaction_type"], e["quantity"]) for e in ledger(admin_headers, dropped)] == [("RETURN", 4), ("SALE", -4)]


def test_order_update_with_same_quantities_moves_nothing(admin_headers, make_customer, make_product):
    customer = make_customer()
    product = make_product(quantity=10)
    order = place_order(customer, [(product, 2)], admin_headers).json()["data"]

    assert update_order(order["id"], customer, [(product, 2)], admin_headers).status_code == 200
    assert len(ledger(admin_headers, product)) == 1


def test_order_update_beyond_stock_is_refused(admin_headers, make_customer, make_product):
    customer = make_customer()
    product = make_product("INV-UPD", quantity=5)
    order = place_order(customer, [(product, 2)], admin_headers).json()["data"]

    response = update_order(order["id"], customer, [(product, 6)], admin_headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "Insufficient stock for INV-UPD: 3 available, 4 requested"
    assert level(product, admin_headers)["quantity_on_hand"] == 3
    stored = client.get(f"{API}/orders/{order['id']}", headers=admin_headers).json()["data"]
    assert stored["items"][0]["quantity"] == 2


def test_order_can_use_all_remaining_stock_on_update(admin_headers, make_customer, make_product):
    customer = make_customer()
    product = make_product(quantity=5)
    order = place_order(customer, [(product, 2)], admin_headers).json()["data"]

    assert update_order(order["id"], customer, [(product, 5)], admin_headers).status_code == 200
    assert level(product, admin_headers)["quantity_on_hand"] == 0


def test_deleting_an_order_returns_its_stock(admin_headers, make_customer, make_product):
    customer = make_customer()
    product = make_product(quantity=10)
    order = place_order(customer, [(product, 4)], admin_headers).json()["data"]

    assert client.delete(f"{API}/orders/{order['id']}", headers=admin_headers).status_code == 200

    assert level(product, admin_headers)["quantity_on_hand"] == 10
    entries = ledger(admin_headers, product)
    assert [(e["transaction_type"], e["quantity"]) for e in entries] == [("RETURN", 4), ("SALE", -4)]
    assert entries[0]["reference_id"] == order["id"]


def test_refused_order_delete_keeps_stock(admin_headers, make_customer, make_product):
    customer = make_customer()
    product = make_product(quantity=10)
    order = place_order(customer, [(product, 4)], admin_headers).json()["data"]
    client.post(f"{API}/payments", json={"order_id": order["id"], "payment_method": "CASH", "amount": "5.00"}, headers=admin_headers)

    assert client.delete(f"{API}/orders/{order['id']}", headers=admin_headers).status_code == 409
    assert level(product, admin_headers)["quantity_on_hand"] == 6
    assert len(ledger(admin_headers, product)) == 1


# --------------------------------------------------------------------------- #
# Access rules (same as products)
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("role", ALL_ROLES)
def test_inventory_access_follows_product_rules(headers_for_role, make_product, role):
    headers = headers_for_role(role)
    product = make_product(quantity=10)
    can_read = role in RULES["products"]["list"]
    can_write = role in RULES["products"]["update"]

    assert (client.get(INV, headers=headers).status_code == 200) == can_read
    assert (client.get(f"{INV}/{product.id}", headers=headers).status_code == 200) == can_read
    assert (client.get(f"{INV}/movements", headers=headers).status_code == 200) == can_read
    movement = move(product, headers, "PURCHASE", 1)
    reorder = client.put(f"{INV}/{product.id}/reorder-level", json={"reorder_level": 2}, headers=headers)
    assert movement.status_code == (201 if can_write else 403)
    assert reorder.status_code == (200 if can_write else 403)


def test_inventory_requires_a_role(no_role_headers, make_product):
    product = make_product()
    assert client.get(INV, headers=no_role_headers).status_code == 403
    assert move(product, no_role_headers).status_code == 403


def test_inventory_requires_authentication(make_product):
    product = make_product()
    assert client.get(INV).status_code == 401
    assert client.get(f"{INV}/movements").status_code == 401
    assert move(product, {}).status_code == 401
    assert client.put(f"{INV}/{product.id}/reorder-level", json={"reorder_level": 1}).status_code == 401
