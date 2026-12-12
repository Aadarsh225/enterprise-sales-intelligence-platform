"""Tests for sales analytics and RFM segmentation (Day 20).

Orders are written directly with exact timestamps so that period boundaries,
time zones and bucketing can be checked precisely. Every request names its
period explicitly, so the results do not depend on today's date.
"""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.models import Department, Employee, Order, OrderItem, Payment
from app.services import rfm
from app.services.analytics import MAX_DAYS

API = settings.API_V1_PREFIX
client = TestClient(app)
UTC = timezone.utc


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(UTC) if "+" in text else datetime.fromisoformat(text).replace(tzinfo=UTC)


@pytest.fixture
def add_order(db):
    def _add(customer, when: str, total: str, status: str = "DELIVERED", items=(), salesperson=None) -> Order:
        order = Order(
            order_number=f"T-{uuid.uuid4().hex[:10]}",
            customer_id=customer.id,
            order_status=status,
            order_date=at(when),
            subtotal=Decimal(total),
            total_amount=Decimal(total),
            salesperson_id=salesperson.id if salesperson else None,
        )
        for position, (product, quantity, line_total) in enumerate(items, start=1):
            order.items.append(
                OrderItem(
                    product_id=product.id,
                    position=position,
                    quantity=quantity,
                    unit_price=Decimal(line_total) / quantity,
                    line_total=Decimal(line_total),
                )
            )
        db.add(order)
        db.commit()
        return order

    return _add


@pytest.fixture
def add_payment(db):
    def _add(order, amount: str, when: str, status: str = "COMPLETED") -> Payment:
        payment = Payment(
            order_id=order.id,
            payment_reference=f"PAY-{uuid.uuid4().hex[:10]}",
            payment_method="CASH",
            payment_status=status,
            amount=Decimal(amount),
            transaction_date=at(when),
        )
        db.add(payment)
        db.commit()
        return payment

    return _add


def get(path: str, headers, status: int = 200, **params):
    response = client.get(f"{API}/analytics/{path}", params=params, headers=headers)
    assert response.status_code == status, response.text
    return response.json().get("data") if status == 200 else response.json()


MARCH = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


# --------------------------------------------------------------------------- #
# Access and validation
# --------------------------------------------------------------------------- #

ENDPOINTS = ("summary", "trend", "status", "top-products", "top-customers", "categories", "salespeople", "rfm", "rfm/segments")


@pytest.mark.parametrize("role", ["ADMIN", "MANAGER", "SALES", "ANALYST"])
def test_every_role_can_read_analytics(role, headers_for_role):
    headers = headers_for_role(role)
    for path in ENDPOINTS:
        get(path, headers)


def test_analytics_requires_a_role_and_a_token(no_role_headers):
    for path in ENDPOINTS:
        assert client.get(f"{API}/analytics/{path}", headers=no_role_headers).status_code == 403
        assert client.get(f"{API}/analytics/{path}").status_code == 401


def test_period_validation(admin_headers):
    get("summary", admin_headers, 422, date_from="2026-03-02", date_to="2026-03-01")
    start = date(2020, 1, 1)
    get("summary", admin_headers, 422, date_from=start.isoformat(), date_to=(start + timedelta(days=MAX_DAYS)).isoformat())
    get("summary", admin_headers, date_from=start.isoformat(), date_to=(start + timedelta(days=MAX_DAYS - 1)).isoformat())
    get("summary", admin_headers, 422, date_from="not-a-date")
    get("trend", admin_headers, 422, granularity="year")
    get("top-products", admin_headers, 422, limit=0)
    get("top-products", admin_headers, 422, limit=101)
    # Five years of days is more than the chart can show.
    get("trend", admin_headers, 422, granularity="day", date_from="2022-01-01", date_to="2026-01-01")
    get("trend", admin_headers, granularity="month", date_from="2022-01-01", date_to="2026-01-01")


def test_default_period_is_the_last_30_days(admin_headers):
    data = get("summary", admin_headers)
    period = data["period"]
    assert period["days"] == 30
    assert date.fromisoformat(period["date_to"]) == datetime.now(UTC).date()
    assert len(get("trend", admin_headers)["points"]) == 30


# --------------------------------------------------------------------------- #
# Summary
# --------------------------------------------------------------------------- #

def test_empty_database_reports_zeros(admin_headers):
    data = get("summary", admin_headers, **MARCH)
    assert data["current"] == {
        "orders": 0,
        "order_value": 0.0,
        "average_order_value": 0.0,
        "customers": 0,
        "units": 0,
        "cancelled_orders": 0,
        "payments_received": 0.0,
    }
    assert all(change is None for change in data["change_percent"].values())
    assert data["previous_period"] == {"date_from": "2026-01-29", "date_to": "2026-02-28", "days": 31}


def test_summary_counts_the_period_and_compares_with_the_previous_one(
    admin_headers, add_order, add_payment, make_customer, make_product
):
    a, b = make_customer(), make_customer()
    product = make_product()
    first = add_order(a, "2026-03-01T00:00:00", "100.00", items=[(product, 2, "100.00")])
    add_order(a, "2026-03-31T23:59:59", "50.00", status="PENDING", items=[(product, 1, "50.00")])
    add_order(b, "2026-03-15T12:00:00", "30.00", status="CANCELLED", items=[(product, 5, "30.00")])
    add_order(b, "2026-04-01T00:00:00", "999.00")  # the day after the period
    add_order(b, "2026-02-10T10:00:00", "75.00")  # previous period
    add_payment(first, "60.00", "2026-03-02T09:00:00")
    add_payment(first, "40.00", "2026-03-03T09:00:00", status="FAILED")
    add_payment(first, "10.00", "2026-04-02T09:00:00")

    data = get("summary", admin_headers, **MARCH)
    assert data["current"] == {
        "orders": 2,
        "order_value": 150.0,
        "average_order_value": 75.0,
        "customers": 1,
        "units": 3,
        "cancelled_orders": 1,
        "payments_received": 60.0,
    }
    assert data["previous"]["orders"] == 1 and data["previous"]["order_value"] == 75.0
    assert data["change_percent"]["orders"] == 100.0
    assert data["change_percent"]["order_value"] == 100.0
    assert data["change_percent"]["payments_received"] is None


def test_days_are_utc_days(admin_headers, add_order, make_customer):
    customer = make_customer()
    # 01:00 on 10 March in India is still 9 March in UTC.
    add_order(customer, "2026-03-10T01:00:00+05:30", "10.00")
    one_day = get("summary", admin_headers, date_from="2026-03-09", date_to="2026-03-09")
    assert one_day["current"]["orders"] == 1
    assert get("summary", admin_headers, date_from="2026-03-10", date_to="2026-03-10")["current"]["orders"] == 0


# --------------------------------------------------------------------------- #
# Trend
# --------------------------------------------------------------------------- #

def test_daily_trend_fills_gaps(admin_headers, add_order, make_customer):
    customer = make_customer()
    add_order(customer, "2026-03-02T08:00:00", "10.00")
    add_order(customer, "2026-03-02T20:00:00", "15.50")
    add_order(customer, "2026-03-04T08:00:00", "5.00")
    add_order(customer, "2026-03-04T09:00:00", "99.00", status="CANCELLED")

    data = get("trend", admin_headers, date_from="2026-03-01", date_to="2026-03-05")
    assert data["granularity"] == "day"
    assert data["points"] == [
        {"period_start": "2026-03-01", "orders": 0, "order_value": 0.0},
        {"period_start": "2026-03-02", "orders": 2, "order_value": 25.5},
        {"period_start": "2026-03-03", "orders": 0, "order_value": 0.0},
        {"period_start": "2026-03-04", "orders": 1, "order_value": 5.0},
        {"period_start": "2026-03-05", "orders": 0, "order_value": 0.0},
    ]


def test_weekly_and_monthly_trend(admin_headers, add_order, make_customer):
    customer = make_customer()
    add_order(customer, "2026-03-01T08:00:00", "1.00")  # Sunday: week of Mon 23 Feb
    add_order(customer, "2026-03-02T08:00:00", "2.00")  # Monday
    add_order(customer, "2026-03-08T23:00:00", "4.00")  # Sunday, same week
    add_order(customer, "2026-04-20T08:00:00", "8.00")

    weeks = get("trend", admin_headers, granularity="week", date_from="2026-03-01", date_to="2026-03-15")["points"]
    assert [(p["period_start"], p["orders"], p["order_value"]) for p in weeks] == [
        ("2026-02-23", 1, 1.0),
        ("2026-03-02", 2, 6.0),
        ("2026-03-09", 0, 0.0),
    ]
    months = get("trend", admin_headers, granularity="month", date_from="2026-01-15", date_to="2026-04-30")["points"]
    assert [(p["period_start"], p["order_value"]) for p in months] == [
        ("2026-01-01", 0.0),
        ("2026-02-01", 0.0),
        ("2026-03-01", 7.0),
        ("2026-04-01", 8.0),
    ]


# --------------------------------------------------------------------------- #
# Breakdowns
# --------------------------------------------------------------------------- #

def test_status_breakdown_includes_every_status(admin_headers, add_order, make_customer):
    customer = make_customer()
    add_order(customer, "2026-03-05T08:00:00", "10.00", status="PENDING")
    add_order(customer, "2026-03-06T08:00:00", "20.00", status="PENDING")
    add_order(customer, "2026-03-07T08:00:00", "30.00", status="DELIVERED")
    add_order(customer, "2026-03-08T08:00:00", "40.00", status="CANCELLED")

    data = get("status", admin_headers, **MARCH)
    assert data["total_orders"] == 4
    by_status = {s["status"]: s for s in data["statuses"]}
    assert list(by_status) == ["PENDING", "CONFIRMED", "PROCESSING", "SHIPPED", "DELIVERED", "CANCELLED"]
    assert by_status["PENDING"] == {"status": "PENDING", "orders": 2, "share_percent": 50.0, "order_value": 30.0}
    assert by_status["CANCELLED"]["orders"] == 1 and by_status["CANCELLED"]["order_value"] == 40.0
    assert by_status["SHIPPED"]["orders"] == 0


def test_top_products_and_customers(admin_headers, add_order, make_customer, make_product):
    big = make_customer("C-BIG", company_name="Big Buyer Ltd")
    person = make_customer("C-IND", customer_type="INDIVIDUAL", company_name=None, first_name="Ada", last_name="Lovelace")
    widget, gadget, gizmo = make_product("P-W", name="Widget"), make_product("P-G", name="Gadget"), make_product("P-Z", name="Gizmo")
    add_order(big, "2026-03-03T08:00:00", "300.00", items=[(widget, 3, "200.00"), (gadget, 1, "100.00")])
    add_order(big, "2026-03-04T08:00:00", "50.00", items=[(gadget, 1, "50.00")])
    add_order(person, "2026-03-05T08:00:00", "120.00", items=[(widget, 1, "120.00")])
    add_order(person, "2026-03-06T08:00:00", "900.00", status="CANCELLED", items=[(gizmo, 9, "900.00")])

    products = get("top-products", admin_headers, **MARCH)["products"]
    assert [(p["product_code"], p["units"], p["order_value"], p["orders"]) for p in products] == [
        ("P-W", 4, 320.0, 2),
        ("P-G", 2, 150.0, 2),
    ]
    assert len(get("top-products", admin_headers, limit=1, **MARCH)["products"]) == 1

    customers = get("top-customers", admin_headers, **MARCH)["customers"]
    assert [(c["customer_code"], c["name"], c["orders"], c["order_value"]) for c in customers] == [
        ("C-BIG", "Big Buyer Ltd", 2, 350.0),
        ("C-IND", "Ada Lovelace", 1, 120.0),
    ]
    assert customers[0]["last_order_date"].startswith("2026-03-04T08:00:00")


def test_categories_and_salespeople(admin_headers, db, add_order, make_customer, make_product, make_category):
    customer = make_customer()
    tools = make_category("Tools")
    hammer = make_product(category_id=tools.id)
    loose = make_product()
    department = Department(name="Sales")
    db.add(department)
    db.flush()
    rep = Employee(
        employee_code="E-1", department_id=department.id, first_name="Sam", last_name="Seller",
        email="sam@example.com", hire_date=date(2025, 1, 1),
    )
    db.add(rep)
    db.commit()
    add_order(customer, "2026-03-03T08:00:00", "75.00", items=[(hammer, 3, "75.00")], salesperson=rep)
    add_order(customer, "2026-03-04T08:00:00", "25.00", items=[(loose, 1, "25.00")])

    categories = get("categories", admin_headers, **MARCH)["categories"]
    assert [(c["name"], c["units"], c["order_value"], c["share_percent"]) for c in categories] == [
        ("Tools", 3, 75.0, 75.0),
        ("Uncategorized", 1, 25.0, 25.0),
    ]
    assert categories[1]["category_id"] is None

    people = get("salespeople", admin_headers, **MARCH)["salespeople"]
    assert [(p["employee_code"], p["name"], p["orders"], p["order_value"], p["share_percent"]) for p in people] == [
        ("E-1", "Sam Seller", 1, 75.0, 75.0),
        (None, "Unassigned", 1, 25.0, 25.0),
    ]


# --------------------------------------------------------------------------- #
# RFM
# --------------------------------------------------------------------------- #

def test_quintile_scores_reward_better_values_and_share_ties():
    assert rfm._scores([1, 2, 3, 4, 5], higher_is_better=True) == [1, 2, 3, 4, 5]
    assert rfm._scores([1, 2, 3, 4, 5], higher_is_better=False) == [5, 4, 3, 2, 1]
    assert rfm._scores([7, 7, 7], higher_is_better=True) == [1, 1, 1]
    assert rfm._scores([7, 7, 7], higher_is_better=False) == [1, 1, 1]
    assert rfm._scores([1, 1, 9, 9], higher_is_better=True) == [1, 1, 3, 3]
    scores = rfm._scores(list(range(10)), higher_is_better=True)
    assert scores == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]


@pytest.mark.parametrize(
    "r, f, segment",
    [
        (5, 5, "Champions"), (5, 4, "Champions"), (4, 5, "Loyal customers"), (3, 4, "Loyal customers"),
        (5, 3, "Potential loyalists"), (4, 2, "Potential loyalists"), (5, 1, "New customers"), (4, 1, "Promising"),
        (3, 3, "Need attention"), (3, 1, "About to sleep"), (3, 2, "About to sleep"), (2, 5, "Can't lose"),
        (1, 5, "Can't lose"), (2, 4, "At risk"), (1, 3, "At risk"), (2, 2, "Hibernating"), (1, 1, "Hibernating"),
    ],
)
def test_segment_grid(r, f, segment):
    assert rfm.segment_for(r, f) == segment


def test_every_score_pair_has_a_known_segment():
    assert {rfm.segment_for(r, f) for r in range(1, 6) for f in range(1, 6)} == set(rfm.SEGMENTS)


def test_rfm_scores_customers(admin_headers, add_order, make_customer):
    champion = make_customer("C-1", company_name="Champion Co")
    regular = make_customer("C-2", company_name="Regular Co")
    lapsed = make_customer("C-3", company_name="Lapsed Co")
    make_customer("C-4", company_name="Never Ordered Co")
    cancelled_only = make_customer("C-5", company_name="Cancelled Co")
    for day in (20, 25, 30):
        add_order(champion, f"2026-03-{day}T10:00:00", "500.00")
    add_order(regular, "2026-03-10T10:00:00", "100.00")
    add_order(regular, "2026-03-12T10:00:00", "100.00")
    add_order(lapsed, "2025-06-01T10:00:00", "50.00")
    add_order(cancelled_only, "2026-03-30T10:00:00", "5000.00", status="CANCELLED")
    add_order(lapsed, "2026-04-15T10:00:00", "9999.00")  # after the reference day

    data = get("rfm", admin_headers, as_of="2026-03-31")
    assert [c["customer_code"] for c in data] == ["C-1", "C-2", "C-3"]  # highest spend first
    champ, reg, gone = data
    assert (champ["recency_days"], champ["frequency"], champ["monetary"]) == (1, 3, 1500.0)
    assert (reg["recency_days"], reg["frequency"], reg["monetary"]) == (19, 2, 200.0)
    assert (gone["recency_days"], gone["frequency"], gone["monetary"]) == (303, 1, 50.0)
    assert champ["rfm_score"] == "444" and champ["segment"] == "Loyal customers"
    assert reg["rfm_score"] == "222" and reg["segment"] == "Hibernating"
    assert gone["rfm_score"] == "111" and gone["segment"] == "Hibernating"
    assert champ["name"] == "Champion Co" and champ["last_order_date"].startswith("2026-03-30")


def test_rfm_filters_and_pages(admin_headers, add_order, make_customer):
    for n in range(6):
        customer = make_customer(f"C-{n}")
        for k in range(n + 1):
            add_order(customer, f"2026-03-{10 + n}T10:00:00", "10.00")

    every = get("rfm", admin_headers, as_of="2026-03-31")
    page = get("rfm", admin_headers, as_of="2026-03-31", limit=2, offset=2)
    assert page["total"] == 6 and page["limit"] == 2 and page["offset"] == 2
    assert page["items"] == every[2:4]
    champions = get("rfm", admin_headers, as_of="2026-03-31", segment="Champions")
    assert champions and all(c["segment"] == "Champions" for c in champions)
    get("rfm", admin_headers, 422, segment="Nobody")
    get("rfm", admin_headers, 422, offset=5)


def test_rfm_segment_summary(admin_headers, add_order, make_customer):
    for n in range(5):
        customer = make_customer(f"C-{n}")
        for k in range(n + 1):
            add_order(customer, f"2026-03-{10 + n}T10:00:00", "20.00")

    data = get("rfm/segments", admin_headers, as_of="2026-03-31")
    assert data["as_of"] == "2026-03-31" and data["customers"] == 5
    segments = {s["segment"]: s for s in data["segments"]}
    assert list(segments) == list(rfm.SEGMENTS)
    assert sum(s["customers"] for s in segments.values()) == 5
    assert segments["Champions"]["customers"] == 1
    assert segments["Champions"]["monetary"] == 100.0
    assert segments["Champions"]["share_percent"] == 20.0
    assert segments["Champions"]["monetary_share_percent"] == round(100 * 100 / 300, 1)
    assert segments["Champions"]["average_recency_days"] == 17.0
    # Scores run 11, 22, 33, 44, 55 from the least to the most active customer.
    assert segments["Hibernating"]["customers"] == 2
    assert segments["Need attention"]["customers"] == 1
    assert segments["Loyal customers"]["customers"] == 1
    empty = [s for s in segments.values() if s["customers"] == 0]
    assert all(s["average_recency_days"] is None and s["monetary"] == 0.0 for s in empty)


def test_rfm_with_no_orders(admin_headers):
    assert get("rfm", admin_headers) == []
    data = get("rfm/segments", admin_headers)
    assert data["customers"] == 0 and all(s["customers"] == 0 for s in data["segments"])
