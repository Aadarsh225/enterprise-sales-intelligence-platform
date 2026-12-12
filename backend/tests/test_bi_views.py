"""Tests for the bi reporting views (Day 22).

The views must agree with the API: each test arranges data, then compares a
view with what the corresponding endpoint or rule reports.
"""
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import settings
from app.main import app
from app.models import CustomerAddress, Department, Employee, Inventory, SalesTarget
from tests.test_analytics import add_order, add_payment  # noqa: F401  (fixtures)

API = settings.API_V1_PREFIX
client = TestClient(app)

VIEWS = {
    "dim_date",
    "dim_customer",
    "dim_product",
    "dim_department",
    "dim_employee",
    "fact_orders",
    "fact_order_lines",
    "fact_payments",
    "fact_inventory_movements",
    "fact_stock",
    "fact_sales_targets",
    "customer_summary",
}


def rows(db, sql: str, **params) -> list[dict]:
    db.rollback()  # see data committed by the API in its own session
    return [dict(r._mapping) for r in db.execute(text(sql), params)]


def one(db, sql: str, **params) -> dict:
    found = rows(db, sql, **params)
    assert len(found) == 1, found
    return found[0]


def test_bi_schema_has_exactly_the_documented_views(db):
    names = {r["table_name"] for r in rows(db, "SELECT table_name FROM information_schema.views WHERE table_schema = 'bi'")}
    assert names == VIEWS
    tables = rows(db, "SELECT table_name FROM information_schema.tables WHERE table_schema = 'bi' AND table_type = 'BASE TABLE'")
    assert tables == []


def test_every_view_reads_on_an_empty_database(db):
    for name in VIEWS:
        rows(db, f"SELECT * FROM bi.{name} LIMIT 1")


def test_dim_date_covers_whole_years_without_gaps(db, add_order, make_customer):  # noqa: F811
    add_order(make_customer(), "2024-06-15T10:00:00", "10.00")
    span = one(db, "SELECT MIN(date) AS first, MAX(date) AS last, COUNT(*) AS days, COUNT(DISTINCT date_key) AS keys FROM bi.dim_date")
    today = datetime.now(timezone.utc).date()
    assert span["first"] == date(2024, 1, 1)
    assert span["last"] == date(today.year + 1, 12, 31)
    assert span["days"] == (span["last"] - span["first"]).days + 1 == span["keys"]
    monday = one(db, "SELECT * FROM bi.dim_date WHERE date = '2026-03-02'")
    assert monday == {
        "date_key": 20260302,
        "date": date(2026, 3, 2),
        "year": 2026,
        "quarter": 1,
        "quarter_label": "Q1",
        "month": 3,
        "month_name": "March",
        "month_short": "Mar",
        "year_month": "2026-03",
        "month_start": date(2026, 3, 1),
        "week_start": date(2026, 3, 2),
        "iso_week": 10,
        "day_of_month": 2,
        "day_of_week": 1,
        "day_name": "Monday",
        "is_weekend": False,
    }
    assert one(db, "SELECT is_weekend FROM bi.dim_date WHERE date = '2026-03-01'")["is_weekend"] is True


def test_dim_customer_names_and_billing_location(db, make_customer):
    business = make_customer("C-B", company_name="Acme Ltd")
    person = make_customer("C-P", customer_type="INDIVIDUAL", company_name=None, first_name="Ada", last_name="Lovelace")
    bare = make_customer("C-X", company_name=None)
    db.add_all(
        [
            CustomerAddress(customer_id=business.id, address_type="SHIPPING", address_line_1="1 Dock", city="Leeds", country="UK", is_default=True),
            CustomerAddress(customer_id=business.id, address_type="BILLING", address_line_1="2 Bank", city="York", country="UK"),
        ]
    )
    db.commit()
    found = {r["customer_code"]: r for r in rows(db, "SELECT * FROM bi.dim_customer")}
    assert found["C-B"]["customer_name"] == "Acme Ltd" and found["C-B"]["city"] == "York"
    assert found["C-P"]["customer_name"] == "Ada Lovelace" and found["C-P"]["city"] is None
    assert found["C-X"]["customer_name"] == "C-X"
    assert "email" not in found["C-B"] and "phone" not in found["C-B"]  # no contact details in reporting


def test_dim_product_and_stock(admin_headers, db, make_product, make_category):
    tools = make_category("Tools")
    hammer = make_product("P-H", unit_price="25.00", quantity=10, category_id=tools.id)
    loose = make_product("P-L", quantity=0)
    stock = db.query(Inventory).filter_by(product_id=hammer.id).one()
    stock.reorder_level, stock.quantity_reserved = 8, 3
    db.commit()

    products = {r["product_code"]: r for r in rows(db, "SELECT * FROM bi.dim_product")}
    assert products["P-H"]["category_name"] == "Tools" and products["P-H"]["unit_margin"] == Decimal("15.00")
    assert products["P-L"]["category_name"] == "Uncategorized" and products["P-L"]["supplier_name"] == "No supplier"

    stock_rows = {str(r["product_id"]): r for r in rows(db, "SELECT * FROM bi.fact_stock")}
    h = stock_rows[str(hammer.id)]
    assert (h["quantity_available"], h["is_low_stock"], h["stock_status"], h["stock_value_at_cost"]) == (7, True, "Low stock", Decimal("100.00"))
    assert stock_rows[str(loose.id)]["stock_status"] == "Out of stock"
    # Same rule as the Inventory page.
    levels = {s["product_code"]: s for s in client.get(f"{API}/inventory", headers=admin_headers).json()["data"]}
    assert levels["P-H"]["low_stock"] is True and levels["P-H"]["quantity_available"] == 7


def test_orders_lines_and_payments(admin_headers, db, add_order, add_payment, make_customer, make_product):  # noqa: F811
    customer = make_customer()
    product = make_product("P-1", cost_price="4.00")
    order = add_order(customer, "2026-03-10T01:00:00+05:30", "50.00", items=[(product, 5, "50.00")])
    add_payment(order, "30.00", "2026-03-11T10:00:00")
    add_payment(order, "15.00", "2026-03-12T10:00:00", status="PENDING")
    add_payment(order, "99.00", "2026-03-12T11:00:00", status="FAILED")
    cancelled = add_order(customer, "2026-03-15T10:00:00", "20.00", status="CANCELLED")

    o = one(db, "SELECT * FROM bi.fact_orders WHERE order_id = :id", id=order.id)
    assert o["order_day"] == date(2026, 3, 9) and o["order_date_key"] == 20260309  # UTC day
    assert (o["amount_paid"], o["amount_pending"], o["balance_due"], o["payment_status"]) == (
        Decimal("30.00"), Decimal("15.00"), Decimal("20.00"), "PARTIALLY_PAID",
    )
    assert (o["line_count"], o["units"], o["is_cancelled"]) == (1, 5, False)
    # Same figures as the order details.
    api = client.get(f"{API}/orders/{order.id}", headers=admin_headers).json()["data"]
    assert api["amount_paid"] == 30.0 and api["balance_due"] == 20.0 and api["payment_status"] == "PARTIALLY_PAID"
    assert one(db, "SELECT is_cancelled FROM bi.fact_orders WHERE order_id = :id", id=cancelled.id)["is_cancelled"] is True

    line = one(db, "SELECT * FROM bi.fact_order_lines WHERE order_id = :id", id=order.id)
    assert (line["estimated_cost"], line["estimated_margin"], line["line_number"]) == (Decimal("20.00"), Decimal("30.00"), 1)

    payments = rows(db, "SELECT * FROM bi.fact_payments WHERE order_id = :id ORDER BY transaction_date", id=order.id)
    assert [(p["payment_status"], p["transaction_date_key"]) for p in payments] == [
        ("COMPLETED", 20260311), ("PENDING", 20260312), ("FAILED", 20260312),
    ]
    assert all(p["customer_id"] == customer.id for p in payments)


def test_order_value_agrees_with_analytics(admin_headers, db, add_order, make_customer):  # noqa: F811
    customer = make_customer()
    for day, total, status in [("2026-03-01", "10.00", "DELIVERED"), ("2026-03-20", "32.50", "PENDING"), ("2026-03-21", "99.00", "CANCELLED")]:
        add_order(customer, f"{day}T12:00:00", total, status=status)
    bi = one(
        db,
        "SELECT SUM(total_amount) AS value, COUNT(*) AS orders FROM bi.fact_orders "
        "WHERE NOT is_cancelled AND order_day BETWEEN '2026-03-01' AND '2026-03-31'",
    )
    summary = client.get(f"{API}/analytics/summary", params={"date_from": "2026-03-01", "date_to": "2026-03-31"}, headers=admin_headers)
    current = summary.json()["data"]["current"]
    assert float(bi["value"]) == current["order_value"] == 42.5 and bi["orders"] == current["orders"] == 2


def test_inventory_movements(admin_headers, db, make_product):
    product = make_product()
    response = client.post(
        f"{API}/inventory/movements",
        json={"product_id": str(product.id), "transaction_type": "PURCHASE", "quantity": 4},
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    movement = one(db, "SELECT * FROM bi.fact_inventory_movements WHERE product_id = :id", id=product.id)
    assert movement["transaction_type"] == "PURCHASE" and movement["quantity"] == 4
    assert movement["movement_date_key"] == int(datetime.now(timezone.utc).strftime("%Y%m%d"))


def test_sales_targets_match_the_targets_api(admin_headers, db, add_order, make_customer):  # noqa: F811
    department = Department(name="Field Sales")
    db.add(department)
    db.flush()
    rep = Employee(employee_code="E-1", department_id=department.id, first_name="Sam", last_name="Seller", email="sam@example.com", hire_date=date(2025, 1, 1))
    db.add(rep)
    db.flush()
    personal = SalesTarget(employee_id=rep.id, target_period=date(2026, 3, 1), target_amount=Decimal("200.00"))
    team = SalesTarget(department_id=department.id, target_period=date(2026, 3, 1), target_amount=Decimal("450.00"))
    db.add_all([personal, team])
    db.commit()
    customer = make_customer()
    add_order(customer, "2026-03-31T23:30:00", "150.00", salesperson=rep)
    add_order(customer, "2026-04-01T00:30:00", "70.00", salesperson=rep)  # next month
    add_order(customer, "2026-03-05T10:00:00", "60.00", status="CANCELLED", salesperson=rep)

    found = {r["owner_type"]: r for r in rows(db, "SELECT * FROM bi.fact_sales_targets")}
    p, t = found["Employee"], found["Department"]
    assert (p["achieved_amount"], p["achieved_orders"], p["achievement_percent"], p["period_date_key"]) == (
        Decimal("150.00"), 1, Decimal("75.0"), 20260301,
    )
    assert p["department_id"] == department.id
    assert t["achieved_amount"] == Decimal("150.00") and t["achievement_percent"] == Decimal("33.3")
    api = client.get(f"{API}/sales-targets/{personal.id}", headers=admin_headers).json()["data"]
    assert api["achieved_amount"] == float(p["achieved_amount"]) and api["order_count"] == p["achieved_orders"]
    assert api["progress_percent"] == float(p["achievement_percent"])
    team_api = client.get(f"{API}/sales-targets/{team.id}", headers=admin_headers).json()["data"]
    assert team_api["progress_percent"] == float(t["achievement_percent"])

    employee = one(db, "SELECT * FROM bi.dim_employee")
    assert employee["employee_name"] == "Sam Seller" and employee["department_name"] == "Field Sales"


def test_customer_summary(db, add_order, make_customer):  # noqa: F811
    buyer = make_customer("C-1")
    idle = make_customer("C-2")
    add_order(buyer, "2026-01-10T10:00:00", "100.00")
    add_order(buyer, "2026-02-10T10:00:00", "50.00")
    add_order(buyer, "2026-03-10T10:00:00", "500.00", status="CANCELLED")

    found = {r["customer_id"]: r for r in rows(db, "SELECT * FROM bi.customer_summary")}
    b = found[buyer.id]
    assert (b["first_order_day"], b["last_order_day"], b["orders"], b["lifetime_value"], b["average_order_value"]) == (
        date(2026, 1, 10), date(2026, 2, 10), 2, Decimal("150.00"), Decimal("75.00"),
    )
    assert b["days_since_last_order"] == (datetime.now(timezone.utc).date() - date(2026, 2, 10)).days
    i = found[idle.id]
    assert (i["orders"], i["lifetime_value"], i["last_order_day"], i["days_since_last_order"]) == (0, Decimal("0"), None, None)
