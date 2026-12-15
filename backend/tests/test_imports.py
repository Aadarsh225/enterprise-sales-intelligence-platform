"""Tests for CSV and Excel imports (app/services/ingest.py and /imports)."""
import base64

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.main import app
from app.models import Customer, ImportBatch, InventoryTransaction, Product
from app.models.audit import AuditLog
from tests import xlsx_factory

API = settings.API_V1_PREFIX
client = TestClient(app)

CUSTOMERS = (
    "customer_code,customer_type,company_name,first_name,last_name,email,phone,is_active\n"
    "IMP-001,business,Acme Traders,,,buyer@acme.example,555-0100,yes\n"
    "IMP-002,INDIVIDUAL,,Ravi,Kumar,,,\n"
)


def run(headers, resource, content, **options):
    return client.post(
        f"{API}/imports/{resource}",
        json={"file_name": f"{resource}.csv", "content": content, **options},
        headers=headers,
    )


def ok(response):
    assert response.status_code == 201, response.text
    return response.json()["data"]


def codes(db, model, column):
    db.expire_all()
    return sorted(db.scalars(select(column)))


# --------------------------------------------------------------------------- #
# Customers
# --------------------------------------------------------------------------- #

def test_dry_run_validates_without_writing(admin_headers, db):
    data = ok(run(admin_headers, "customers", CUSTOMERS))
    assert data["status"] == "VALIDATED"
    assert data["dry_run"] is True
    assert (data["total_rows"], data["valid_rows"], data["imported_rows"], data["rejected_rows"]) == (2, 2, 0, 0)
    assert data["errors"] == []
    assert codes(db, Customer, Customer.customer_code) == []


def test_import_writes_customers_and_records_the_batch(admin, db):
    data = ok(run(admin.headers, "customers", CUSTOMERS, dry_run=False))
    assert data["status"] == "IMPORTED"
    assert data["imported_rows"] == 2
    assert data["created_by_email"] == admin.email

    db.expire_all()
    acme = db.scalar(select(Customer).where(Customer.customer_code == "IMP-001"))
    ravi = db.scalar(select(Customer).where(Customer.customer_code == "IMP-002"))
    assert (acme.customer_type, acme.company_name, acme.email, acme.is_active) == ("BUSINESS", "Acme Traders", "buyer@acme.example", True)
    assert (ravi.first_name, ravi.company_name, ravi.email, ravi.is_active) == ("Ravi", None, None, True)

    batch = db.get(ImportBatch, data["id"])
    assert batch.created_by == admin.id and batch.status == "IMPORTED"
    # Each created customer is in the audit log, attributed to the importer.
    created = db.scalars(select(AuditLog).where(AuditLog.resource_type == "customers", AuditLog.action == "CREATE")).all()
    assert len(created) == 2 and all(e.user_id == admin.id for e in created)


def test_row_errors_reject_the_whole_file(admin_headers, db, make_customer):
    make_customer("IMP-EXISTS")
    content = (
        "customer_code,customer_type,email,is_active\n"
        "IMP-010,BUSINESS,ok@example.com,true\n"
        "IMP-EXISTS,BUSINESS,,\n"
        "IMP-010,BUSINESS,,\n"
        "IM,ROBOT,not-an-email,maybe\n"
    )
    data = ok(run(admin_headers, "customers", content, dry_run=False))
    assert data["status"] == "REJECTED"
    assert (data["total_rows"], data["valid_rows"], data["imported_rows"], data["rejected_rows"]) == (4, 1, 0, 3)
    by_row = {}
    for error in data["errors"]:
        by_row.setdefault(error["row"], []).append((error["field"], error["message"]))
    assert by_row[3] == [("customer_code", "Customer code already exists")]
    assert by_row[4] == [("customer_code", "Duplicate of row 2 in this file")]
    fields = {field for field, _ in by_row[5]}
    assert {"customer_code", "customer_type", "email", "is_active"} <= fields
    assert codes(db, Customer, Customer.customer_code) == ["IMP-EXISTS"]


def test_skip_invalid_imports_the_valid_rows(admin_headers, db):
    content = "customer_code,customer_type\nIMP-020,BUSINESS\nX,BUSINESS\nIMP-021,INDIVIDUAL\n"
    data = ok(run(admin_headers, "customers", content, dry_run=False, skip_invalid=True))
    assert data["status"] == "IMPORTED"
    assert (data["imported_rows"], data["rejected_rows"]) == (2, 1)
    assert data["errors"][0]["row"] == 3
    assert codes(db, Customer, Customer.customer_code) == ["IMP-020", "IMP-021"]


def test_header_is_case_and_space_insensitive_and_blank_lines_are_skipped(admin_headers, db):
    content = "﻿ Customer_Code , CUSTOMER_TYPE\r\n\r\nIMP-030,BUSINESS\r\n,\r\n"
    data = ok(run(admin_headers, "customers", content, dry_run=False))
    assert (data["total_rows"], data["imported_rows"]) == (1, 1)


def test_quoted_values_with_commas(admin_headers, db):
    content = 'customer_code,customer_type,company_name\nIMP-040,BUSINESS,"Smith, Jones & Co"\n'
    ok(run(admin_headers, "customers", content, dry_run=False))
    db.expire_all()
    assert db.scalar(select(Customer.company_name).where(Customer.customer_code == "IMP-040")) == "Smith, Jones & Co"


def test_extra_cells_are_a_row_error(admin_headers):
    data = ok(run(admin_headers, "customers", "customer_code,customer_type\nIMP-050,BUSINESS,surprise\n"))
    assert data["errors"] == [{"row": 2, "field": None, "message": "Row has more cells than the header"}]


@pytest.mark.parametrize(
    "content, message",
    [
        ("   ", "The file is empty"),
        ("customer_code,customer_type\n", "The file has a header but no data rows"),
        ("customer_code\nIMP-1\n", "Missing required column(s): customer_type"),
        ("customer_code,customer_type,shoe_size\nIMP-1,BUSINESS,9\n", "Unknown column(s): shoe_size"),
        ("customer_code,customer_type,customer_code\nA,B,C\n", "Duplicate column(s): customer_code"),
    ],
)
def test_unusable_files_return_422_and_record_nothing(admin_headers, db, content, message):
    response = run(admin_headers, "customers", content)
    assert response.status_code == 422
    assert response.json()["detail"].startswith(message)
    db.expire_all()
    assert db.scalars(select(ImportBatch)).all() == []


def test_row_limit(admin_headers, monkeypatch):
    from app.services import ingest

    monkeypatch.setattr(ingest, "MAX_ROWS", 2)
    content = "customer_code,customer_type\n" + "".join(f"IMP-{n:03},BUSINESS\n" for n in range(3))
    response = run(admin_headers, "customers", content)
    assert response.status_code == 422
    assert "more than 2 rows" in response.json()["detail"]


# --------------------------------------------------------------------------- #
# Products
# --------------------------------------------------------------------------- #

def test_product_import_resolves_references_and_records_opening_stock(admin, db, make_category, make_supplier):
    category = make_category("Laptops")
    supplier = make_supplier("SUP-ACME")
    content = (
        "product_code,name,unit_price,cost_price,category,supplier,sku,quantity_on_hand,is_active\n"
        "IMP-P1,Laptop Pro,999.99,700,laptops,sup-acme,SKU-1,5,true\n"
        "IMP-P2,Cable,4.50,1.20,,,,,false\n"
    )
    data = ok(run(admin.headers, "products", content, dry_run=False))
    assert data["imported_rows"] == 2

    db.expire_all()
    laptop = db.scalar(select(Product).where(Product.product_code == "IMP-P1"))
    cable = db.scalar(select(Product).where(Product.product_code == "IMP-P2"))
    assert (laptop.category_id, laptop.supplier_id, laptop.sku, str(laptop.unit_price)) == (category.id, supplier.id, "SKU-1", "999.99")
    assert laptop.inventory[0].quantity_on_hand == 5
    assert (cable.is_active, cable.inventory[0].quantity_on_hand) == (False, 0)
    [opening] = db.scalars(select(InventoryTransaction)).all()
    assert (opening.product_id, opening.quantity, opening.created_by) == (laptop.id, 5, admin.id)
    assert opening.notes == "Opening stock (CSV import)"


def test_product_row_errors(admin_headers, db, make_product):
    make_product("IMP-TAKEN", sku="SKU-TAKEN")
    content = (
        "product_code,name,unit_price,cost_price,category,supplier,sku,quantity_on_hand\n"
        "IMP-TAKEN,Dup,1,1,,,,\n"
        "IMP-P3,Bad,-1,abc,Nowhere,NOPE,SKU-TAKEN,-2\n"
        "IMP-P4,Ok,1,1,,,SKU-A,\n"
        "IMP-P5,Ok too,1,1,,,SKU-A,\n"
    )
    data = ok(run(admin_headers, "products", content))
    messages = {(e["row"], e["field"]): e["message"] for e in data["errors"]}
    assert messages[(2, "product_code")] == "Product code already exists"
    assert messages[(3, "category")] == "Category not found: Nowhere"
    assert messages[(3, "supplier")] == "Supplier not found: NOPE"
    assert messages[(3, "sku")] == "SKU already exists"
    assert {(3, "unit_price"), (3, "cost_price"), (3, "quantity_on_hand")} <= set(messages)
    assert messages[(5, "sku")] == "Duplicate of row 4 in this file"
    assert (data["valid_rows"], data["rejected_rows"]) == (1, 3)


# --------------------------------------------------------------------------- #
# Excel workbooks (Day 32)
# --------------------------------------------------------------------------- #

def run_xlsx(headers, resource, workbook: bytes, **options):
    return client.post(
        f"{API}/imports/{resource}",
        json={"file_name": f"{resource}.xlsx", "file_type": "xlsx", "content": base64.b64encode(workbook).decode(), **options},
        headers=headers,
    )


def test_xlsx_import_writes_the_same_records_as_csv(admin, db):
    workbook = xlsx_factory.build(
        [
            ["Product_Code ", "name", "unit_price", "cost_price", "quantity_on_hand", "is_active"],
            ["XL-1", "Monitor", 199.99, 120, 3, True],
            [],
            ["XL-2", "Mouse", 0.1 + 0.2, 0.15, None, False],
        ]
    )
    data = ok(run_xlsx(admin.headers, "products", workbook, dry_run=False))
    assert (data["status"], data["imported_rows"], data["file_name"]) == ("IMPORTED", 2, "products.xlsx"), data["errors"]

    db.expire_all()
    monitor = db.scalar(select(Product).where(Product.product_code == "XL-1"))
    mouse = db.scalar(select(Product).where(Product.product_code == "XL-2"))
    assert (str(monitor.unit_price), str(monitor.cost_price), monitor.inventory[0].quantity_on_hand) == ("199.99", "120.00", 3)
    assert (str(mouse.unit_price), mouse.is_active) == ("0.30", False)


def test_xlsx_row_errors_use_spreadsheet_row_numbers(admin_headers):
    workbook = xlsx_factory.build(
        [["customer_code", "customer_type"], ["XL-C1", "BUSINESS"], ["XL-C2", "SHOP"]], first_row=3
    )
    data = ok(run_xlsx(admin_headers, "customers", workbook))
    assert data["total_rows"] == 2
    assert [e["row"] for e in data["errors"]] == [5]


@pytest.mark.parametrize(
    "content, message",
    [
        (base64.b64encode(b"customer_code,customer_type\nX,BUSINESS\n").decode(), "This is not an Excel .xlsx workbook"),
        ("not base64!", "An .xlsx file must be sent base64-encoded"),
        (base64.b64encode(xlsx_factory.build([])).decode(), "The file is empty"),
        (base64.b64encode(xlsx_factory.build([["customer_code", "customer_type"]])).decode(), "The file has a header but no data rows"),
        (base64.b64encode(xlsx_factory.build([["customer_code"], ["X"]])).decode(), "Missing required column(s): customer_type"),
    ],
)
def test_unusable_workbooks_return_422_and_record_nothing(admin_headers, db, content, message):
    response = client.post(
        f"{API}/imports/customers",
        json={"file_name": "c.xlsx", "file_type": "xlsx", "content": content},
        headers=admin_headers,
    )
    assert response.status_code == 422
    assert response.json()["detail"].startswith(message)
    db.expire_all()
    assert db.scalars(select(ImportBatch)).all() == []


def test_unknown_file_type_is_refused(admin_headers):
    response = run(admin_headers, "customers", CUSTOMERS, file_type="ods")
    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# History, templates and access
# --------------------------------------------------------------------------- #

def test_history_lists_runs_newest_first_with_error_counts(admin_headers):
    ok(run(admin_headers, "customers", CUSTOMERS))
    ok(run(admin_headers, "customers", "customer_code,customer_type\nX,BUSINESS\n", dry_run=False))
    response = client.get(f"{API}/imports", headers=admin_headers)
    assert response.status_code == 200
    items = response.json()["data"]
    assert [i["status"] for i in items] == ["REJECTED", "VALIDATED"]
    assert [i["error_count"] for i in items] == [1, 0]
    assert "errors" not in items[0]

    detail = client.get(f"{API}/imports/{items[0]['id']}", headers=admin_headers).json()["data"]
    assert detail["errors"][0]["field"] == "customer_code"
    page = client.get(f"{API}/imports", params={"resource_type": "products", "limit": 5}, headers=admin_headers).json()["data"]
    assert page["total"] == 0


def test_template(admin_headers):
    data = client.get(f"{API}/imports/templates/products", headers=admin_headers).json()["data"]
    assert data["required"] == ["product_code", "name", "unit_price", "cost_price"]
    assert data["header"].startswith("product_code,name,unit_price,cost_price,")


@pytest.mark.parametrize("role, allowed", [("MANAGER", True), ("SALES", False), ("ANALYST", False)])
def test_import_access(headers_for_role, role, allowed):
    headers = headers_for_role(role)
    expected = 201 if allowed else 403
    assert run(headers, "customers", CUSTOMERS).status_code == expected
    assert client.get(f"{API}/imports", headers=headers).status_code == (200 if allowed else 403)


def test_unknown_resource_and_import(admin_headers):
    assert run(admin_headers, "orders", CUSTOMERS).status_code == 422
    assert client.get(f"{API}/imports/00000000-0000-4000-8000-000000000999", headers=admin_headers).status_code == 404
    response = client.post(
        f"{API}/imports/customers", json={"file_name": "", "content": CUSTOMERS}, headers=admin_headers
    )
    assert response.status_code == 422
