"""Tests for opt-in paging, search and filters on list endpoints (Day 18)."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.core.config import settings
from app.main import app
from app.models import Order

API = settings.API_V1_PREFIX
client = TestClient(app)


def get(path, headers, **params):
    response = client.get(f"{API}{path}", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def make_order(headers, customer, product, **extra):
    body = {
        "customer_id": str(customer.id),
        "items": [{"product_id": str(product.id), "quantity": 1, "unit_price": "10.00"}],
        "shipping_address": "1 Market Street",
        "billing_address": "1 Market Street",
        **extra,
    }
    response = client.post(f"{API}/orders", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["data"]


# --------------------------------------------------------------------------- #
# Paging contract
# --------------------------------------------------------------------------- #

def test_without_limit_the_list_is_unchanged(admin_headers, make_customer):
    for code in ("C-001", "C-002", "C-003"):
        make_customer(code)
    data = get("/customers", admin_headers)
    assert isinstance(data, list)
    assert [c["customer_code"] for c in data] == ["C-001", "C-002", "C-003"]


def test_limit_returns_a_page_with_total(admin_headers, make_customer):
    for n in range(5):
        make_customer(f"C-00{n}")
    first = get("/customers", admin_headers, limit=2)
    second = get("/customers", admin_headers, limit=2, offset=2)
    last = get("/customers", admin_headers, limit=2, offset=4)
    beyond = get("/customers", admin_headers, limit=2, offset=10)

    assert (first["total"], first["limit"], first["offset"]) == (5, 2, 0)
    assert [c["customer_code"] for c in first["items"]] == ["C-000", "C-001"]
    assert [c["customer_code"] for c in second["items"]] == ["C-002", "C-003"]
    assert [c["customer_code"] for c in last["items"]] == ["C-004"]
    assert beyond == {"items": [], "total": 5, "limit": 2, "offset": 10}


def test_customers_newest_first(admin_headers, make_customer):
    for code in ("C-001", "C-002", "C-003"):
        make_customer(code)
    page = get("/customers", admin_headers, sort="newest", limit=2)
    assert [c["customer_code"] for c in page["items"]] == ["C-003", "C-002"]
    response = client.get(f"{API}/customers", params={"sort": "sideways"}, headers=admin_headers)
    assert response.status_code == 422


@pytest.mark.parametrize("path", ["/customers", "/products", "/orders", "/payments", "/employees"])
@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 501}, {"limit": 5, "offset": -1}, {"offset": 5}, {"search": "x" * 101}],
)
def test_invalid_paging_returns_422(admin_headers, path, params):
    if path == "/payments" and "search" in params:
        pytest.skip("payments have no text search")
    response = client.get(f"{API}{path}", params=params, headers=admin_headers)
    assert response.status_code == 422, response.text


# --------------------------------------------------------------------------- #
# Customers
# --------------------------------------------------------------------------- #

def test_customer_search_matches_code_name_and_email(admin_headers, make_customer):
    make_customer("ACME-1", company_name="Acme Traders")
    make_customer("C-002", customer_type="INDIVIDUAL", company_name=None, first_name="Ravi", last_name="Kumar")
    make_customer("C-003", company_name="Other Ltd", email="buyer@acme.example")

    assert {c["customer_code"] for c in get("/customers", admin_headers, search="acme")} == {"ACME-1", "C-003"}
    assert [c["customer_code"] for c in get("/customers", admin_headers, search="  ravi ")] == ["C-002"]
    assert get("/customers", admin_headers, search="nothing-matches") == []


def test_search_treats_wildcards_literally(admin_headers, make_customer):
    make_customer("C-100", company_name="100% Cotton")
    make_customer("C-101", company_name="Plain Cotton")
    assert [c["customer_code"] for c in get("/customers", admin_headers, search="100%")] == ["C-100"]
    assert get("/customers", admin_headers, search="_") == []


def test_customer_type_and_active_filters(admin_headers, make_customer):
    make_customer("B-1")
    make_customer("I-1", customer_type="INDIVIDUAL", company_name=None, first_name="Ana")
    make_customer("B-2", is_active=False)

    assert [c["customer_code"] for c in get("/customers", admin_headers, customer_type="INDIVIDUAL")] == ["I-1"]
    assert [c["customer_code"] for c in get("/customers", admin_headers, is_active="false")] == ["B-2"]
    page = get("/customers", admin_headers, customer_type="BUSINESS", is_active="true", limit=10)
    assert page["total"] == 1 and page["items"][0]["customer_code"] == "B-1"
    response = client.get(f"{API}/customers", params={"customer_type": "ROBOT"}, headers=admin_headers)
    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# Products
# --------------------------------------------------------------------------- #

def test_product_filters(admin_headers, make_product, make_category, make_supplier):
    category = make_category("Laptops")
    supplier = make_supplier("SUP-1")
    make_product("LAP-1", name="Laptop Pro", category_id=category.id, supplier_id=supplier.id)
    make_product("MOU-1", name="Mouse", category_id=category.id)
    make_product("OLD-1", name="Old Laptop", is_active=False)

    assert {p["product_code"] for p in get("/products", admin_headers, search="laptop")} == {"LAP-1", "OLD-1"}
    assert {p["product_code"] for p in get("/products", admin_headers, category_id=str(category.id))} == {"LAP-1", "MOU-1"}
    assert [p["product_code"] for p in get("/products", admin_headers, supplier_id=str(supplier.id))] == ["LAP-1"]
    assert [p["product_code"] for p in get("/products", admin_headers, is_active="false")] == ["OLD-1"]
    page = get("/products", admin_headers, limit=1, offset=1)
    assert page["total"] == 3 and len(page["items"]) == 1
    assert "quantity_on_hand" in page["items"][0]


# --------------------------------------------------------------------------- #
# Orders
# --------------------------------------------------------------------------- #

def test_order_filters_and_sort(admin_headers, db, make_customer, make_product):
    alice = make_customer("C-A")
    bob = make_customer("C-B")
    product = make_product(quantity=50)
    first = make_order(admin_headers, alice, product)
    second = make_order(admin_headers, bob, product)
    third = make_order(admin_headers, alice, product)
    db.execute(update(Order).where(Order.id == first["id"]).values(order_date=datetime(2026, 1, 15, 10, tzinfo=timezone.utc)))
    db.execute(update(Order).where(Order.id == second["id"]).values(order_date=datetime(2026, 2, 1, 0, 30, tzinfo=timezone.utc)))
    db.execute(update(Order).where(Order.id == third["id"]).values(order_date=datetime(2026, 2, 28, 23, 59, tzinfo=timezone.utc)))
    db.commit()
    numbers = lambda data: [o["order_number"] for o in data]  # noqa: E731
    assert numbers(get("/orders", admin_headers)) == [first["order_number"], second["order_number"], third["order_number"]]
    assert numbers(get("/orders", admin_headers, sort="newest")) == [third["order_number"], second["order_number"], first["order_number"]]
    assert numbers(get("/orders", admin_headers, customer_id=str(alice.id))) == [first["order_number"], third["order_number"]]
    assert numbers(get("/orders", admin_headers, date_from="2026-02-01", date_to="2026-02-28")) == [
        second["order_number"],
        third["order_number"],
    ]
    assert numbers(get("/orders", admin_headers, date_to="2026-01-31")) == [first["order_number"]]
    assert numbers(get("/orders", admin_headers, search=third["order_number"].lower())) == [third["order_number"]]
    page = get("/orders", admin_headers, sort="newest", limit=1)
    assert page["total"] == 3 and numbers(page["items"]) == [third["order_number"]]


def test_order_status_filter(admin_headers, db, make_customer, make_product):
    customer = make_customer()
    product = make_product(quantity=5)
    shipped = make_order(admin_headers, customer, product)
    pending = make_order(admin_headers, customer, product)
    db.execute(update(Order).where(Order.id == shipped["id"]).values(order_status="SHIPPED"))
    db.commit()
    assert [o["id"] for o in get("/orders", admin_headers, status="SHIPPED")] == [shipped["id"]]
    assert [o["id"] for o in get("/orders", admin_headers, status="PENDING")] == [pending["id"]]
    assert get("/orders", admin_headers, status="DELIVERED") == []


@pytest.mark.parametrize(
    "params",
    [{"status": "LOST"}, {"sort": "random"}, {"date_from": "2026-02-02", "date_to": "2026-02-01"}, {"date_from": "yesterday"}],
)
def test_invalid_order_filters_return_422(admin_headers, params):
    assert client.get(f"{API}/orders", params=params, headers=admin_headers).status_code == 422


def test_order_salesperson_filter(admin_headers, make_customer, make_product):
    department = client.post(f"{API}/departments", json={"name": "Field"}, headers=admin_headers).json()["data"]
    employee = client.post(
        f"{API}/employees",
        json={
            "employee_code": "EMP-001",
            "department_id": department["id"],
            "first_name": "Dana",
            "last_name": "Seller",
            "email": "dana@example.com",
            "hire_date": "2024-01-15",
        },
        headers=admin_headers,
    ).json()["data"]
    customer = make_customer()
    product = make_product(quantity=5)
    credited = make_order(admin_headers, customer, product, salesperson_id=employee["id"])
    make_order(admin_headers, customer, product)
    assert [o["id"] for o in get("/orders", admin_headers, salesperson_id=employee["id"])] == [credited["id"]]


# --------------------------------------------------------------------------- #
# Payments and employees
# --------------------------------------------------------------------------- #

def test_payment_filters(admin_headers, make_customer, make_product):
    order = make_order(admin_headers, make_customer(), make_product(quantity=5))
    for method, status in (("CASH", "COMPLETED"), ("CARD", "PENDING")):
        response = client.post(
            f"{API}/payments",
            json={"order_id": order["id"], "payment_method": method, "payment_status": status, "amount": "1.00"},
            headers=admin_headers,
        )
        assert response.status_code == 201, response.text

    assert [p["payment_method"] for p in get("/payments", admin_headers, payment_status="PENDING")] == ["CARD"]
    assert [p["payment_status"] for p in get("/payments", admin_headers, payment_method="CASH")] == ["COMPLETED"]
    page = get("/payments", admin_headers, limit=1)
    assert page["total"] == 2 and len(page["items"]) == 1
    assert client.get(f"{API}/payments", params={"payment_method": "GOLD"}, headers=admin_headers).status_code == 422


def test_employee_search_and_paging(admin_headers):
    department = client.post(f"{API}/departments", json={"name": "Field"}, headers=admin_headers).json()["data"]
    for code, first, title in (("EMP-001", "Dana", "Account Executive"), ("EMP-002", "Ravi", "Manager")):
        response = client.post(
            f"{API}/employees",
            json={
                "employee_code": code,
                "department_id": department["id"],
                "first_name": first,
                "last_name": "Person",
                "email": f"{first.lower()}@example.com",
                "job_title": title,
                "hire_date": "2024-01-15",
            },
            headers=admin_headers,
        )
        assert response.status_code == 201, response.text

    assert [e["employee_code"] for e in get("/employees", admin_headers, search="executive")] == ["EMP-001"]
    assert [e["employee_code"] for e in get("/employees", admin_headers, search="RAVI")] == ["EMP-002"]
    page = get("/employees", admin_headers, limit=1, offset=1)
    assert page["total"] == 2 and page["items"][0]["employee_code"] == "EMP-002"
