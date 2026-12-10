"""Tests for the Product API (/api/v1/products) backed by PostgreSQL."""
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.models import DEFAULT_LOCATION_CODE, Inventory, InventoryTransaction, Product


BASE_URL = f"{settings.API_V1_PREFIX}/products"


def product_payload(**overrides) -> dict:
    payload = {
        "product_code": "PRD-001",
        "name": "Wireless Barcode Scanner",
        "description": "Bluetooth 2D barcode scanner for retail counters",
        "category_id": None,
        "supplier_id": None,
        "sku": None,
        "unit_price": 149.99,
        "cost_price": 92.5,
        "quantity_on_hand": 40,
        "is_active": True,
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def create(client, admin_headers):
    def _create(**overrides) -> dict:
        response = client.post(BASE_URL, json=product_payload(**overrides), headers=admin_headers)
        assert response.status_code == 201, response.text
        return response.json()["data"]

    return _create


def stored(db, product_id) -> Product | None:
    db.expire_all()
    return db.get(Product, uuid.UUID(str(product_id)))


def stock(db, product_id) -> int | None:
    db.expire_all()
    return db.scalar(
        select(Inventory.quantity_on_hand).where(
            Inventory.product_id == uuid.UUID(str(product_id)),
            Inventory.location_code == DEFAULT_LOCATION_CODE,
        )
    )


def count(db) -> int:
    return db.scalar(select(func.count()).select_from(Product))


# --------------------------------------------------------------------------- #
# 1. Create
# --------------------------------------------------------------------------- #

def test_create_product(client, admin_headers, db):
    payload = product_payload()

    response = client.post(BASE_URL, json=payload, headers=admin_headers)

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Product created successfully"
    data = body["data"]
    assert data == {"id": data["id"], **payload}

    row = stored(db, data["id"])
    assert row.unit_price == Decimal("149.99")
    assert row.cost_price == Decimal("92.50")
    assert stock(db, data["id"]) == 40


def test_create_product_with_category_supplier_and_sku(client, admin_headers, make_category, make_supplier, db):
    category, supplier = make_category("Electronics"), make_supplier("SUP-001")

    response = client.post(
        BASE_URL,
        json=product_payload(category_id=str(category.id), supplier_id=str(supplier.id), sku="SKU-123"),
        headers=admin_headers,
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["category_id"] == str(category.id)
    assert data["supplier_id"] == str(supplier.id)
    assert data["sku"] == "SKU-123"
    row = stored(db, data["id"])
    assert (row.category_id, row.supplier_id) == (category.id, supplier.id)


def test_create_product_with_only_required_fields_applies_defaults(client, admin_headers):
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
    assert data["sku"] is None
    assert data["quantity_on_hand"] == 0
    assert data["is_active"] is True


def test_create_inactive_product(create):
    assert create(is_active=False)["is_active"] is False


# --------------------------------------------------------------------------- #
# 2. List
# --------------------------------------------------------------------------- #

def test_get_products_returns_empty_list_initially(client, admin_headers):
    response = client.get(BASE_URL, headers=admin_headers)

    assert response.status_code == 200
    assert response.json() == {"success": True, "message": "Products retrieved successfully", "data": []}


def test_get_products_returns_all_products(client, admin_headers, create):
    create(product_code="PRD-001", quantity_on_hand=5)
    create(product_code="PRD-002", quantity_on_hand=7)

    response = client.get(BASE_URL, headers=admin_headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert [(p["product_code"], p["quantity_on_hand"]) for p in data] == [("PRD-001", 5), ("PRD-002", 7)]


# --------------------------------------------------------------------------- #
# 3. Retrieve by ID
# --------------------------------------------------------------------------- #

def test_get_product_by_id(client, admin_headers, create):
    created = create()

    response = client.get(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["message"] == "Product retrieved successfully"
    assert response.json()["data"] == created


# --------------------------------------------------------------------------- #
# 4. Update
# --------------------------------------------------------------------------- #

def test_update_product(client, admin_headers, create, db):
    created = create()
    updated_payload = product_payload(
        name="Wireless Barcode Scanner Pro", unit_price=179.0, quantity_on_hand=25, is_active=False
    )

    response = client.put(f"{BASE_URL}/{created['id']}", json=updated_payload, headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["message"] == "Product updated successfully"
    assert response.json()["data"] == {"id": created["id"], **updated_payload}

    row = stored(db, created["id"])
    assert row.unit_price == Decimal("179.00")
    assert row.is_active is False
    assert stock(db, created["id"]) == 25
    # Still exactly one stock record for the default location.
    assert db.scalar(select(func.count()).select_from(Inventory)) == 1


def test_update_product_can_keep_its_own_code_and_sku(client, admin_headers, create):
    created = create(product_code="PRD-001", sku="SKU-1")

    response = client.put(
        f"{BASE_URL}/{created['id']}",
        json=product_payload(product_code="PRD-001", sku="SKU-1", name="Renamed Scanner"),
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["data"]["name"] == "Renamed Scanner"


def test_update_product_links_and_unlinks_category(client, admin_headers, create, make_category, db):
    created = create()
    category = make_category()
    url = f"{BASE_URL}/{created['id']}"

    linked = client.put(url, json=product_payload(category_id=str(category.id)), headers=admin_headers)
    assert linked.json()["data"]["category_id"] == str(category.id)

    unlinked = client.put(url, json=product_payload(category_id=None), headers=admin_headers)
    assert unlinked.json()["data"]["category_id"] is None
    assert stored(db, created["id"]).category_id is None


# --------------------------------------------------------------------------- #
# 5. Delete
# --------------------------------------------------------------------------- #

def test_delete_product_also_removes_its_stock_record(client, admin_headers, create, db):
    created = create()

    response = client.delete(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["message"] == "Product deleted successfully"
    assert response.json()["data"] == created
    assert stored(db, created["id"]) is None
    assert db.scalar(select(func.count()).select_from(Inventory)) == 0


def test_delete_product_used_in_an_order_returns_409(client, admin_headers, create, make_customer, db):
    created = create()
    customer = make_customer()
    order = client.post(
        f"{settings.API_V1_PREFIX}/orders",
        json={
            "customer_id": str(customer.id),
            "items": [{"product_id": created["id"], "quantity": 1, "unit_price": 10}],
            "shipping_address": "1 Market Street",
            "billing_address": "1 Market Street",
        },
        headers=admin_headers,
    )
    assert order.status_code == 201

    response = client.delete(f"{BASE_URL}/{created['id']}", headers=admin_headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "Product is used in existing orders and cannot be deleted"
    assert stored(db, created["id"]) is not None
    # The stock record was not deleted either (40 less the unit the order took),
    # and the rollback kept the product's ledger (opening stock and the sale).
    assert stock(db, created["id"]) == 39
    assert db.scalar(
        select(func.count()).select_from(InventoryTransaction).where(InventoryTransaction.product_id == uuid.UUID(created["id"]))
    ) == 2


# --------------------------------------------------------------------------- #
# 6. Duplicates -> 409
# --------------------------------------------------------------------------- #

def test_create_product_with_duplicate_code_returns_409(client, admin_headers, create, db):
    create(product_code="PRD-001")

    response = client.post(BASE_URL, json=product_payload(product_code="PRD-001", name="Other"), headers=admin_headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "Product code already exists"
    assert count(db) == 1


def test_update_product_to_existing_code_returns_409(client, admin_headers, create, db):
    create(product_code="PRD-001")
    second = create(product_code="PRD-002")

    response = client.put(
        f"{BASE_URL}/{second['id']}", json=product_payload(product_code="PRD-001"), headers=admin_headers
    )

    assert response.status_code == 409
    assert stored(db, second["id"]).product_code == "PRD-002"


def test_duplicate_sku_returns_409(client, admin_headers, create, db):
    create(product_code="PRD-001", sku="SKU-1")

    response = client.post(
        BASE_URL, json=product_payload(product_code="PRD-002", sku="SKU-1"), headers=admin_headers
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "SKU already exists"
    assert count(db) == 1


def test_products_without_sku_do_not_conflict(create):
    create(product_code="PRD-001", sku=None)
    create(product_code="PRD-002", sku=None)


# --------------------------------------------------------------------------- #
# 7. Nonexistent product / foreign keys -> 404
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(("method", "send_body"), [("GET", False), ("PUT", True), ("DELETE", False)])
def test_nonexistent_product_returns_404(client, admin_headers, method, send_body):
    kwargs = {"headers": admin_headers}
    if send_body:
        kwargs["json"] = product_payload()

    response = client.request(method, f"{BASE_URL}/{uuid.uuid4()}", **kwargs)

    assert response.status_code == 404
    assert response.json()["detail"] == "Product not found"


@pytest.mark.parametrize(
    ("field", "detail"),
    [("category_id", "Category not found"), ("supplier_id", "Supplier not found")],
)
def test_unknown_category_or_supplier_returns_404(client, admin_headers, db, field, detail):
    response = client.post(BASE_URL, json=product_payload(**{field: str(uuid.uuid4())}), headers=admin_headers)

    assert response.status_code == 404
    assert response.json()["detail"] == detail
    assert count(db) == 0


def test_update_with_unknown_category_returns_404_and_changes_nothing(client, admin_headers, create, db):
    created = create()

    response = client.put(
        f"{BASE_URL}/{created['id']}",
        json=product_payload(name="Changed", category_id=str(uuid.uuid4())),
        headers=admin_headers,
    )

    assert response.status_code == 404
    assert stored(db, created["id"]).name == "Wireless Barcode Scanner"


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
        pytest.param(product_payload(sku=""), id="sku-empty"),
        pytest.param(product_payload(sku="S" * 101), id="sku-too-long"),
        pytest.param(product_payload(unit_price=0), id="unit_price-zero"),
        pytest.param(product_payload(unit_price=-10.0), id="unit_price-negative"),
        pytest.param(product_payload(unit_price=19.999), id="unit_price-three-decimals"),
        pytest.param(product_payload(unit_price=12345678901.0), id="unit_price-too-large"),
        pytest.param(product_payload(cost_price=0), id="cost_price-zero"),
        pytest.param(product_payload(quantity_on_hand=-1), id="quantity-negative"),
        pytest.param(product_payload(quantity_on_hand=2_147_483_648), id="quantity-above-int-max"),
        pytest.param(product_payload(unit_price="cheap"), id="unit_price-not-a-number"),
        pytest.param(product_payload(quantity_on_hand=2.5), id="quantity-not-an-integer"),
        pytest.param(product_payload(category_id="books"), id="category_id-not-a-uuid"),
        pytest.param(product_payload(category_id=10), id="category_id-integer"),
    ],
)
def test_create_product_with_invalid_input_returns_422(client, admin_headers, payload, db):
    response = client.post(BASE_URL, json=payload, headers=admin_headers)

    assert response.status_code == 422
    assert count(db) == 0


def test_update_product_with_invalid_input_returns_422(client, admin_headers, create, db):
    created = create()

    response = client.put(f"{BASE_URL}/{created['id']}", json=product_payload(unit_price=-1), headers=admin_headers)

    assert response.status_code == 422
    assert stored(db, created["id"]).unit_price == Decimal("149.99")


@pytest.mark.parametrize("bad_id", ["abc", "1", "1.5"])
def test_invalid_product_id_returns_422(client, admin_headers, bad_id):
    assert client.get(f"{BASE_URL}/{bad_id}", headers=admin_headers).status_code == 422


# --------------------------------------------------------------------------- #
# 9. Authentication -> 401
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
    kwargs = {"json": product_payload()} if send_body else {}

    response = client.request(method, BASE_URL + path.format(id=uuid.uuid4()), **kwargs)

    assert response.status_code == 401
    assert count(db) == 0


@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_invalid_token_returns_401(client, method, path, send_body):
    kwargs = {"headers": {"Authorization": "Bearer not-a-valid-jwt"}}
    if send_body:
        kwargs["json"] = product_payload()

    response = client.request(method, BASE_URL + path.format(id=uuid.uuid4()), **kwargs)

    assert response.status_code == 401


# --------------------------------------------------------------------------- #
# 10. Authorization -> 403
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(("method", "path", "send_body"), ALL_ENDPOINTS)
def test_user_without_role_gets_403(client, no_role_headers, create, db, method, path, send_body):
    existing = create()
    kwargs = {"headers": no_role_headers}
    if send_body:
        kwargs["json"] = product_payload(product_code="PRD-NEW")

    response = client.request(method, BASE_URL + path.format(id=existing["id"]), **kwargs)

    assert response.status_code == 403
    assert count(db) == 1


ROLE_MATRIX = {
    "MANAGER": {"list": 200, "get": 200, "create": 201, "update": 200, "delete": 403},
    "SALES": {"list": 200, "get": 200, "create": 403, "update": 403, "delete": 403},
    "ANALYST": {"list": 200, "get": 200, "create": 403, "update": 403, "delete": 403},
}


@pytest.mark.parametrize("role", ROLE_MATRIX)
def test_role_permissions_match_matrix(client, create, headers_for_role, db, role):
    original = create(product_code="PRD-001")
    headers = headers_for_role(role)
    item_url = f"{BASE_URL}/{original['id']}"
    expected = ROLE_MATRIX[role]

    actual = {
        "list": client.get(BASE_URL, headers=headers).status_code,
        "get": client.get(item_url, headers=headers).status_code,
        "create": client.post(BASE_URL, json=product_payload(product_code="PRD-002"), headers=headers).status_code,
        "update": client.put(item_url, json=product_payload(unit_price=1.0), headers=headers).status_code,
        "delete": client.delete(item_url, headers=headers).status_code,
    }

    assert actual == expected
    assert stored(db, original["id"]) is not None
    if expected["update"] == 403:
        assert stored(db, original["id"]).unit_price == Decimal("149.99")
    if expected["create"] == 403:
        assert count(db) == 1
