"""Tests for the data-quality report (app/services/data_quality.py, GET /data-quality)."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.core.config import settings
from app.main import app
from app.models import Department, Employee, Inventory, Order, OrderItem, Payment, Product
from app.services.data_quality import CHECK_IDS

API = settings.API_V1_PREFIX
client = TestClient(app)


def report(headers, **params):
    response = client.get(f"{API}/data-quality", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def failing(headers) -> dict[str, dict]:
    return {c["id"]: c for c in report(headers)["checks"] if not c["passed"]}


def place_order(headers, customer, product, quantity=1, price="10.00"):
    response = client.post(
        f"{API}/orders",
        json={
            "customer_id": str(customer.id),
            "items": [{"product_id": str(product.id), "quantity": quantity, "unit_price": price}],
            "shipping_address": "1 Market Street",
            "billing_address": "1 Market Street",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def clean_product(headers, category, supplier, code="DQ-P1"):
    response = client.post(
        f"{API}/products",
        json={
            "product_code": code,
            "name": "Clean Product",
            "category_id": str(category.id),
            "supplier_id": str(supplier.id),
            "unit_price": "10.00",
            "cost_price": "4.00",
            "quantity_on_hand": 20,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return Product(id=response.json()["data"]["id"])


def test_empty_database_passes_every_check(admin_headers):
    data = report(admin_headers)
    assert [c["id"] for c in data["checks"]] == list(CHECK_IDS)
    assert data["summary"] == {"checks": len(CHECK_IDS), "passed": len(CHECK_IDS), "failed": 0, "errors": 0, "warnings": 0}


def test_clean_data_made_through_the_api_passes(admin_headers, make_customer, make_category, make_supplier):
    customer = make_customer(email="buyer@example.com")
    product = clean_product(admin_headers, make_category(), make_supplier())
    order = place_order(admin_headers, customer, product, quantity=2)
    client.post(
        f"{API}/payments", json={"order_id": order["id"], "payment_method": "CASH", "amount": "20.00"}, headers=admin_headers
    )
    assert failing(admin_headers) == {}


def test_customer_checks(admin_headers, make_customer):
    make_customer("DQ-B1", company_name=None, email="a@example.com")
    make_customer("DQ-I1", customer_type="INDIVIDUAL", company_name=None, phone="555")
    make_customer("DQ-C1", company_name="No Contact Ltd")
    make_customer("DQ-C2", company_name="Inactive Ltd", is_active=False)
    make_customer("DQ-D1", company_name="Dup One", email="Same@Example.com")
    make_customer("DQ-D2", company_name="Dup Two", email="same@example.com")

    found = failing(admin_headers)
    assert found["customers_business_without_company"]["failing"] == 1
    assert found["customers_business_without_company"]["sample"][0]["label"] == "DQ-B1"
    assert found["customers_individual_without_name"]["failing"] == 1
    # DQ-C1 only: the inactive customer is not counted.
    assert [s["label"] for s in found["customers_without_contact"]["sample"]] == ["DQ-C1 – No Contact Ltd"]
    assert found["customers_without_contact"]["examined"] == 5
    assert found["customers_duplicate_email"]["failing"] == 2


def test_product_and_inventory_checks(admin_headers, db, make_product, make_category, make_supplier):
    # make_product writes stock without a ledger entry: the ledger check flags it.
    legacy = make_product("DQ-LEG", category_id=make_category().id, supplier_id=make_supplier().id)
    make_product("DQ-LOSS", unit_price="5.00", cost_price="9.00")
    make_product("DQ-OFF", is_active=False)

    found = failing(admin_headers)
    assert found["products_price_below_cost"]["sample"][0]["label"] == "DQ-LOSS – Test Product"
    assert found["products_without_category"]["failing"] == 2
    assert found["products_without_supplier"]["failing"] == 2
    assert found["products_inactive_with_stock"]["failing"] == 1
    ledger = found["inventory_ledger_mismatch"]
    assert ledger["severity"] == "error" and ledger["failing"] == 3
    assert str(legacy.id) in {s["id"] for s in ledger["sample"]}


def test_order_checks(admin_headers, db, make_customer, make_category, make_supplier):
    customer = make_customer(email="x@example.com")
    category, supplier = make_category(), make_supplier()
    product = clean_product(admin_headers, category, supplier)
    broken = place_order(admin_headers, customer, product)
    empty = place_order(admin_headers, customer, product)
    delivered = place_order(admin_headers, customer, product)
    overpaid = place_order(admin_headers, customer, product)

    db.execute(update(Order).where(Order.id == broken["id"]).values(tax_amount=Decimal("1.00")))
    db.execute(update(Order).where(Order.id == delivered["id"]).values(order_status="DELIVERED"))
    db.add(Payment(order_id=overpaid["id"], payment_reference="DQ-PAY", payment_method="CASH", payment_status="COMPLETED", amount=Decimal("15.00"), transaction_date=datetime.now(timezone.utc)))
    db.query(OrderItem).filter(OrderItem.order_id == empty["id"]).delete()
    db.commit()

    found = failing(admin_headers)
    mismatch = {s["label"] for s in found["orders_total_mismatch"]["sample"]}
    # The broken order's total no longer adds up; the empty order's subtotal no longer matches its lines.
    assert mismatch == {broken["order_number"], empty["order_number"]}
    assert [s["label"] for s in found["orders_without_items"]["sample"]] == [empty["order_number"]]
    assert [s["label"] for s in found["orders_overpaid"]["sample"]] == [overpaid["order_number"]]
    assert [s["label"] for s in found["orders_delivered_unpaid"]["sample"]] == [delivered["order_number"]]
    summary = report(admin_headers)["summary"]
    # Total mismatch 2, without items 1, overpaid 1. Stock and ledger still agree:
    # removing a line by hand changes neither.
    assert summary["errors"] == 4
    assert summary["warnings"] == 1


def test_employee_check(admin_headers, db):
    department = Department(name="Closed", is_active=False)
    db.add(department)
    db.flush()
    db.add(Employee(employee_code="DQ-E1", department_id=department.id, first_name="Ana", last_name="Lee", email="ana@example.com", hire_date="2024-01-01"))
    db.commit()
    assert failing(admin_headers)["employees_in_inactive_department"]["sample"][0]["label"] == "DQ-E1 – Ana Lee"


def test_samples_are_capped(admin_headers, make_customer):
    for n in range(8):
        make_customer(f"DQ-N{n}", company_name=None)
    check = failing(admin_headers)["customers_business_without_company"]
    assert check["failing"] == 8 and len(check["sample"]) == 5
    assert [s["label"] for s in check["sample"]] == [f"DQ-N{n}" for n in range(5)]


def test_entity_filter(admin_headers):
    data = report(admin_headers, entity="orders")
    assert {c["entity"] for c in data["checks"]} == {"orders"}
    assert client.get(f"{API}/data-quality", params={"entity": "planets"}, headers=admin_headers).status_code == 422


@pytest.mark.parametrize("role, status", [("MANAGER", 200), ("ANALYST", 200), ("SALES", 403)])
def test_access(headers_for_role, role, status):
    assert client.get(f"{API}/data-quality", headers=headers_for_role(role)).status_code == status


def test_report_reads_only(admin_headers, db, make_product):
    product = make_product("DQ-RO")
    report(admin_headers)
    db.expire_all()
    assert db.get(Inventory, db.get(Product, product.id).inventory[0].id).quantity_on_hand == 10
