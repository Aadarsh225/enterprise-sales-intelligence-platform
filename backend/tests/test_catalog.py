"""Tests for the product catalogue's category and supplier APIs.

Categories and suppliers follow the product access rules (see RULES["products"]
in test_permissions.py): every role reads, ADMIN and MANAGER write, only ADMIN
deletes. Records are created per test in the isolated test database.
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.main import app
from app.models import Category, Product, Supplier
from tests.test_permissions import ALL_ROLES, RULES

API = settings.API_V1_PREFIX
FORBIDDEN_DETAIL = "You do not have permission to access this resource"
client = TestClient(app)

RESOURCES = ["categories", "suppliers"]


def category_body(name: str = "Label Printers", **extra) -> dict:
    return {"name": name, "description": "Desktop and industrial printers", **extra}


def supplier_body(code: str = "SUP-100", **extra) -> dict:
    return {
        "supplier_code": code,
        "name": "Acme Components",
        "email": "orders@acme.example.com",
        "phone": "+1 555 0100",
        "city": "Springfield",
        "country": "USA",
        **extra,
    }


BODY = {"categories": category_body, "suppliers": supplier_body}


def create(resource: str, headers: dict, *args, **kwargs):
    return client.post(f"{API}/{resource}", json=BODY[resource](*args, **kwargs), headers=headers)


# --------------------------------------------------------------------------- #
# Create, read, update, delete
# --------------------------------------------------------------------------- #

def test_category_crud(admin_headers, db):
    created = create("categories", admin_headers, "  Label Printers  ")
    assert created.status_code == 201
    category = created.json()["data"]
    assert category["name"] == "Label Printers"  # surrounding whitespace is stripped
    assert category["is_active"] is True and category["product_count"] == 0

    listed = client.get(f"{API}/categories", headers=admin_headers).json()["data"]
    assert [c["id"] for c in listed] == [category["id"]]

    fetched = client.get(f"{API}/categories/{category['id']}", headers=admin_headers)
    assert fetched.status_code == 200 and fetched.json()["data"]["name"] == "Label Printers"

    updated = client.put(
        f"{API}/categories/{category['id']}",
        json=category_body("Thermal Printers", is_active=False),
        headers=admin_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["name"] == "Thermal Printers"
    db.expire_all()
    stored = db.get(Category, uuid.UUID(category["id"]))
    assert stored.name == "Thermal Printers" and stored.is_active is False

    deleted = client.delete(f"{API}/categories/{category['id']}", headers=admin_headers)
    assert deleted.status_code == 200
    db.expire_all()
    assert db.get(Category, uuid.UUID(category["id"])) is None


def test_supplier_crud(admin_headers, db):
    created = create("suppliers", admin_headers)
    assert created.status_code == 201
    supplier = created.json()["data"]
    assert supplier["supplier_code"] == "SUP-100"
    assert supplier["email"] == "orders@acme.example.com"
    assert supplier["address"] is None

    updated = client.put(
        f"{API}/suppliers/{supplier['id']}",
        json=supplier_body("SUP-100", name="Acme Parts", address="1 Dock Road"),
        headers=admin_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["name"] == "Acme Parts"
    assert updated.json()["data"]["address"] == "1 Dock Road"

    assert client.delete(f"{API}/suppliers/{supplier['id']}", headers=admin_headers).status_code == 200
    db.expire_all()
    assert db.get(Supplier, uuid.UUID(supplier["id"])) is None


def test_lists_are_sorted(admin_headers):
    for name in ("monitors", "Cables", "adapters"):
        create("categories", admin_headers, name)
    for code in ("SUP-300", "SUP-100", "SUP-200"):
        create("suppliers", admin_headers, code)

    categories = [c["name"] for c in client.get(f"{API}/categories", headers=admin_headers).json()["data"]]
    suppliers = [s["supplier_code"] for s in client.get(f"{API}/suppliers", headers=admin_headers).json()["data"]]

    assert categories == ["adapters", "Cables", "monitors"]  # case-insensitive
    assert suppliers == ["SUP-100", "SUP-200", "SUP-300"]


# --------------------------------------------------------------------------- #
# Validation, duplicates and missing records
# --------------------------------------------------------------------------- #

def test_category_names_are_unique_ignoring_case(admin_headers):
    assert create("categories", admin_headers, "Monitors").status_code == 201

    response = create("categories", admin_headers, "MONITORS")

    assert response.status_code == 409
    assert response.json()["detail"] == "Category name already exists"


def test_category_rename_to_existing_name_conflicts(admin_headers):
    create("categories", admin_headers, "Monitors")
    other = create("categories", admin_headers, "Cables").json()["data"]

    response = client.put(f"{API}/categories/{other['id']}", json=category_body("monitors"), headers=admin_headers)

    assert response.status_code == 409


def test_category_keeps_its_own_name_on_update(admin_headers):
    category = create("categories", admin_headers, "Monitors").json()["data"]

    response = client.put(f"{API}/categories/{category['id']}", json=category_body("Monitors"), headers=admin_headers)

    assert response.status_code == 200


def test_supplier_codes_are_unique(admin_headers):
    assert create("suppliers", admin_headers, "SUP-100").status_code == 201
    other = create("suppliers", admin_headers, "SUP-200").json()["data"]

    assert create("suppliers", admin_headers, "SUP-100").status_code == 409
    renamed = client.put(f"{API}/suppliers/{other['id']}", json=supplier_body("SUP-100"), headers=admin_headers)
    assert renamed.status_code == 409
    assert renamed.json()["detail"] == "Supplier code already exists"


@pytest.mark.parametrize(
    ("resource", "body"),
    [
        ("categories", {"name": "A"}),
        ("categories", {"name": "x" * 101}),
        ("categories", {"name": "   "}),
        ("categories", {"name": "Valid", "description": "x" * 256}),
        ("suppliers", {"supplier_code": "S1", "name": "Acme"}),
        ("suppliers", {"supplier_code": "SUP-1", "name": "Acme", "email": "not-an-email"}),
        ("suppliers", {"supplier_code": "SUP-1", "name": "Acme", "phone": "1" * 31}),
        ("suppliers", {"name": "Acme"}),
    ],
    ids=[
        "category-name-too-short",
        "category-name-too-long",
        "category-name-blank",
        "category-description-too-long",
        "supplier-code-too-short",
        "supplier-bad-email",
        "supplier-phone-too-long",
        "supplier-code-missing",
    ],
)
def test_invalid_bodies_are_rejected(admin_headers, db, resource, body):
    response = client.post(f"{API}/{resource}", json=body, headers=admin_headers)

    assert response.status_code == 422
    model = Category if resource == "categories" else Supplier
    assert db.scalars(select(model)).first() is None


@pytest.mark.parametrize("resource", RESOURCES)
@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_unknown_record_returns_404(admin_headers, resource, method):
    url = f"{API}/{resource}/{uuid.uuid4()}"
    kwargs = {"json": BODY[resource]()} if method == "put" else {}

    response = client.request(method.upper(), url, headers=admin_headers, **kwargs)

    assert response.status_code == 404
    assert response.json()["detail"] == ("Category not found" if resource == "categories" else "Supplier not found")


@pytest.mark.parametrize("resource", RESOURCES)
def test_malformed_id_returns_422(admin_headers, resource):
    assert client.get(f"{API}/{resource}/not-a-uuid", headers=admin_headers).status_code == 422


# --------------------------------------------------------------------------- #
# Products reference categories and suppliers
# --------------------------------------------------------------------------- #

def test_product_can_use_category_and_supplier(admin_headers, db):
    category = create("categories", admin_headers, "Printers").json()["data"]
    supplier = create("suppliers", admin_headers, "SUP-100").json()["data"]

    product = client.post(
        f"{API}/products",
        json={
            "product_code": "PRD-100",
            "name": "Label Printer",
            "category_id": category["id"],
            "supplier_id": supplier["id"],
            "unit_price": 129.99,
            "cost_price": 80.0,
            "quantity_on_hand": 4,
        },
        headers=admin_headers,
    )

    assert product.status_code == 201
    assert product.json()["data"]["category_id"] == category["id"]
    assert client.get(f"{API}/categories/{category['id']}", headers=admin_headers).json()["data"]["product_count"] == 1
    listed = client.get(f"{API}/suppliers", headers=admin_headers).json()["data"]
    assert listed[0]["product_count"] == 1


@pytest.mark.parametrize("resource", RESOURCES)
def test_cannot_delete_record_used_by_a_product(admin_headers, db, make_product, resource):
    record = create(resource, admin_headers).json()["data"]
    field = "category_id" if resource == "categories" else "supplier_id"
    make_product("PRD-200", **{field: uuid.UUID(record["id"])})

    response = client.delete(f"{API}/{resource}/{record['id']}", headers=admin_headers)

    assert response.status_code == 409
    assert "assigned to products and cannot be deleted" in response.json()["detail"]
    db.expire_all()
    model = Category if resource == "categories" else Supplier
    assert db.get(model, uuid.UUID(record["id"])) is not None
    assert db.scalars(select(Product)).one().product_code == "PRD-200"


# --------------------------------------------------------------------------- #
# Role-based access: identical to the product rules
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("resource", RESOURCES)
@pytest.mark.parametrize("role", ALL_ROLES)
def test_access_follows_product_rules(admin_headers, headers_for_role, resource, role):
    rules = RULES["products"]
    record = create(resource, admin_headers, *(("Existing",) if resource == "categories" else ("SUP-001",))).json()["data"]
    headers = headers_for_role(role)
    base, item = f"{API}/{resource}", f"{API}/{resource}/{record['id']}"
    new_body = BODY[resource](*(("New One",) if resource == "categories" else ("SUP-002",)))
    same_body = BODY[resource](*(("Existing",) if resource == "categories" else ("SUP-001",)))

    outcomes = {
        "list": client.get(base, headers=headers).status_code,
        "get": client.get(item, headers=headers).status_code,
        "create": client.post(base, json=new_body, headers=headers).status_code,
        "update": client.put(item, json=same_body, headers=headers).status_code,
        "delete": client.delete(item, headers=headers).status_code,
    }

    for action, status_code in outcomes.items():
        allowed = role in rules[action]
        expected = {"create": 201}.get(action, 200) if allowed else 403
        assert status_code == expected, (action, status_code)


@pytest.mark.parametrize("resource", RESOURCES)
def test_user_without_role_is_refused_everything(no_role_headers, resource):
    for method, url in (("GET", f"{API}/{resource}"), ("GET", f"{API}/{resource}/{uuid.uuid4()}")):
        response = client.request(method, url, headers=no_role_headers)
        assert response.status_code == 403
        assert response.json()["detail"] == FORBIDDEN_DETAIL
    assert client.post(f"{API}/{resource}", json=BODY[resource](), headers=no_role_headers).status_code == 403


@pytest.mark.parametrize("resource", RESOURCES)
def test_unauthenticated_requests_are_refused(resource):
    assert client.get(f"{API}/{resource}").status_code == 401
    assert client.post(f"{API}/{resource}", json=BODY[resource]()).status_code == 401
