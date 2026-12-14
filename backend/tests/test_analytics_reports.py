"""Day 31 analytics: sales by region, cohort retention and inventory turnover.

Orders are written directly with exact timestamps and every request names its
period, so results do not depend on today's date.
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.models import CustomerAddress, Order, OrderItem

API = settings.API_V1_PREFIX
client = TestClient(app)
UTC = timezone.utc
MARCH = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


@pytest.fixture
def add_order(db):
    def _add(customer, when: str, total: str, status: str = "DELIVERED", items=()) -> Order:
        order = Order(
            order_number=f"T-{uuid.uuid4().hex[:10]}",
            customer_id=customer.id,
            order_status=status,
            order_date=at(when),
            subtotal=Decimal(total),
            total_amount=Decimal(total),
        )
        for position, (product, quantity) in enumerate(items, start=1):
            order.items.append(
                OrderItem(product_id=product.id, position=position, quantity=quantity, unit_price=Decimal(total) / quantity, line_total=Decimal(total))
            )
        db.add(order)
        db.commit()
        return order

    return _add


@pytest.fixture
def add_address(db):
    def _add(customer, country: str, city: str = "Springfield", state: str | None = None, address_type: str = "SHIPPING", is_default: bool = False):
        address = CustomerAddress(
            customer_id=customer.id,
            address_type=address_type,
            address_line_1="1 Main Street",
            city=city,
            state_province=state,
            country=country,
            is_default=is_default,
        )
        db.add(address)
        db.commit()
        return address

    return _add


def get(path: str, headers, status: int = 200, **params):
    response = client.get(f"{API}/analytics/{path}", params=params, headers=headers)
    assert response.status_code == status, response.text
    return response.json().get("data") if status == 200 else response.json()


# --------------------------------------------------------------------------- #
# Sales by region
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("role", ["ADMIN", "MANAGER", "SALES", "ANALYST"])
def test_every_role_can_read_regions(headers_for_role, role):
    assert get("regions", headers_for_role(role), **MARCH)["regions"] == []


def test_regions_require_a_role(no_role_headers):
    get("regions", no_role_headers, status=403, **MARCH)


def test_regions_group_order_value_by_country(admin_headers, make_customer, add_address, add_order):
    india, india2, usa, nowhere = (make_customer() for _ in range(4))
    add_address(india, "India", "Bhubaneswar", "Odisha")
    add_address(india2, " india ", "Mumbai", "Maharashtra")
    add_address(usa, "USA", "Austin", "Texas")
    add_order(india, "2026-03-02T10:00:00", "100.00")
    add_order(india2, "2026-03-03T10:00:00", "50.00")
    add_order(usa, "2026-03-04T10:00:00", "300.00")
    add_order(nowhere, "2026-03-05T10:00:00", "25.00")
    add_order(usa, "2026-03-06T10:00:00", "999.00", status="CANCELLED")
    add_order(india, "2026-04-01T00:00:00", "999.00")  # outside the period

    data = get("regions", admin_headers, **MARCH)

    assert data["level"] == "country"
    assert data["period"]["days"] == 31
    rows = [(r["country"], r["orders"], r["customers"], r["order_value"], r["share_percent"]) for r in data["regions"]]
    assert rows == [
        ("USA", 1, 1, 300.0, 63.2),
        ("India", 2, 2, 150.0, 31.6),  # " india " counts as India
        ("Unknown", 1, 1, 25.0, 5.3),
    ]


def test_region_uses_the_preferred_address(admin_headers, make_customer, add_address, add_order):
    customer = make_customer()
    add_address(customer, "Germany", address_type="BILLING")
    add_address(customer, "France", address_type="SHIPPING")
    add_address(customer, "Spain", address_type="OFFICE", is_default=True)
    add_order(customer, "2026-03-10T10:00:00", "10.00")

    assert [r["country"] for r in get("regions", admin_headers, **MARCH)["regions"]] == ["Spain"]

    add_address(customer, "Italy", address_type="SHIPPING", is_default=True)
    assert [r["country"] for r in get("regions", admin_headers, **MARCH)["regions"]] == ["Italy"]


def test_regions_by_state_and_city(admin_headers, make_customer, add_address, add_order):
    a, b, c = make_customer(), make_customer(), make_customer()
    add_address(a, "India", "Bhubaneswar", "Odisha")
    add_address(b, "India", "Cuttack", "Odisha")
    add_address(c, "India", "Mumbai", "Maharashtra")
    for customer, total in ((a, "10.00"), (b, "20.00"), (c, "5.00")):
        add_order(customer, "2026-03-10T10:00:00", total)

    states = get("regions", admin_headers, level="state", **MARCH)["regions"]
    cities = get("regions", admin_headers, level="city", **MARCH)["regions"]

    assert [(r["country"], r["state"], r["order_value"]) for r in states] == [("India", "Odisha", 30.0), ("India", "Maharashtra", 5.0)]
    assert [(r["state"], r["city"], r["order_value"]) for r in cities] == [
        ("Odisha", "Cuttack", 20.0),
        ("Odisha", "Bhubaneswar", 10.0),
        ("Maharashtra", "Mumbai", 5.0),
    ]


@pytest.mark.parametrize(
    "params",
    [{"level": "planet"}, {"date_from": "2026-03-10", "date_to": "2026-03-01"}, {"date_from": "not-a-date"}],
)
def test_invalid_region_requests_return_422(admin_headers, params):
    get("regions", admin_headers, status=422, **params)


# --------------------------------------------------------------------------- #
# Cohort retention
# --------------------------------------------------------------------------- #

def cells(cohort: dict) -> list[tuple]:
    return [(m["month"], m["customers"], m["retention_percent"]) for m in cohort["months"]]


def test_cohorts_track_customers_from_their_first_month(admin_headers, make_customer, add_order):
    a, b, c, d = (make_customer() for _ in range(4))
    # January cohort: a, b. a comes back in February and March; b in March only.
    add_order(a, "2026-01-05T10:00:00", "10.00")
    add_order(a, "2026-02-07T10:00:00", "10.00")
    add_order(a, "2026-03-01T00:00:00", "10.00")
    add_order(b, "2026-01-31T23:59:59", "20.00")
    add_order(b, "2026-03-15T10:00:00", "20.00")
    # February cohort: c (its cancelled January order does not count), returns in March.
    add_order(c, "2026-01-10T10:00:00", "99.00", status="CANCELLED")
    add_order(c, "2026-02-10T10:00:00", "5.00")
    add_order(c, "2026-03-10T10:00:00", "5.00")
    # An order after the report is ignored.
    add_order(d, "2026-04-02T10:00:00", "5.00")

    data = get("cohorts", admin_headers, months=3, month_to="2026-03")

    assert (data["month_from"], data["month_to"], data["new_customers"]) == ("2026-01", "2026-03", 3)
    january, february, march = data["cohorts"]
    assert (january["cohort"], january["customers"]) == ("2026-01", 2)
    assert cells(january) == [("2026-01", 2, 100.0), ("2026-02", 1, 50.0), ("2026-03", 2, 100.0)]
    assert [m["order_value"] for m in january["months"]] == [30.0, 10.0, 30.0]
    assert (february["cohort"], february["customers"]) == ("2026-02", 1)
    assert cells(february) == [("2026-02", 1, 100.0), ("2026-03", 1, 100.0)]
    assert (march["customers"], cells(march)) == (0, [("2026-03", 0, None)])
    # Averages weight cohorts by size: offset 1 is (1 + 1) / (2 + 1).
    assert [(a["offset"], a["retention_percent"], a["cohorts_customers"]) for a in data["average"]] == [
        (0, 100.0, 3),
        (1, 66.7, 3),
        (2, 100.0, 2),
    ]


def test_customers_who_started_before_the_report_are_left_out(admin_headers, make_customer, add_order):
    old = make_customer()
    add_order(old, "2025-12-20T10:00:00", "10.00")
    add_order(old, "2026-01-20T10:00:00", "10.00")

    data = get("cohorts", admin_headers, months=1, month_to="2026-01")

    assert data["new_customers"] == 0
    assert cells(data["cohorts"][0]) == [("2026-01", 0, None)]
    assert data["average"] == []


def test_cohort_months_use_utc(admin_headers, make_customer, add_order):
    customer = make_customer()
    add_order(customer, "2026-01-31T23:30:00", "10.00")  # still January in UTC

    data = get("cohorts", admin_headers, months=2, month_to="2026-02")

    assert [c["customers"] for c in data["cohorts"]] == [1, 0]


def test_cohorts_default_to_twelve_months_ending_this_month(admin_headers):
    data = get("cohorts", admin_headers)

    assert len(data["cohorts"]) == 12
    assert data["cohorts"][-1]["cohort"] == data["month_to"]
    assert len(data["cohorts"][0]["months"]) == 12


@pytest.mark.parametrize("role", ["ADMIN", "MANAGER", "SALES", "ANALYST"])
def test_every_role_can_read_cohorts(headers_for_role, role):
    get("cohorts", headers_for_role(role), months=1)


@pytest.mark.parametrize(
    "params",
    [{"months": 0}, {"months": 37}, {"month_to": "2026-13"}, {"month_to": "2026-1"}, {"month_to": "March"}],
)
def test_invalid_cohort_requests_return_422(admin_headers, params):
    get("cohorts", admin_headers, status=422, **params)


# --------------------------------------------------------------------------- #
# Inventory turnover
# --------------------------------------------------------------------------- #

@pytest.fixture
def move(db):
    """Record a stock movement at an exact time and keep on-hand stock in step with the ledger."""
    from app.models import Inventory, InventoryTransaction

    def _move(product, kind: str, quantity: int, when: str, order: bool = False):
        db.add(
            InventoryTransaction(
                product_id=product.id,
                transaction_type=kind,
                quantity=quantity,
                reference_type="ORDER" if order else None,
                reference_id=uuid.uuid4() if order else None,
                created_at=at(when),
            )
        )
        stock = db.query(Inventory).filter_by(product_id=product.id).one()
        stock.quantity_on_hand += quantity
        db.commit()

    return _move


@pytest.fixture
def stocked(make_product, move):
    a = make_product("TA-A", quantity=0, cost_price="10.00")
    move(a, "PURCHASE", 100, "2026-02-15T09:00:00")
    move(a, "SALE", -30, "2026-03-10T09:00:00", order=True)
    move(a, "SALE", -20, "2026-03-20T09:00:00", order=True)
    move(a, "RETURN", 10, "2026-03-25T09:00:00", order=True)  # an order was reduced
    move(a, "PURCHASE", 50, "2026-04-05T09:00:00")  # after the period
    b = make_product("TA-B", quantity=0, cost_price="10.00")
    move(b, "PURCHASE", 20, "2026-01-01T09:00:00")
    make_product("TA-C", quantity=0)  # never stocked, never sold
    d = make_product("TA-D", quantity=0, cost_price="10.00")
    move(d, "PURCHASE", 10, "2026-02-01T09:00:00")
    move(d, "DAMAGE", -5, "2026-03-15T09:00:00")  # stock out, but not a sale
    return a, b, d


def test_turnover_is_computed_from_the_ledger(admin_headers, stocked):
    data = get("inventory-turnover", admin_headers, **MARCH)

    assert data["period"]["days"] == 31
    rows = {p["product_code"]: p for p in data["products"]}
    assert set(rows) == {"TA-A", "TA-B", "TA-D"}  # TA-C had nothing to turn over
    a = rows["TA-A"]
    assert (a["opening_stock"], a["closing_stock"], a["average_stock"], a["units_sold"]) == (100, 60, 80.0, 40)
    assert (a["turnover"], a["days_of_inventory"], a["cost_of_units_sold"]) == (0.5, 62.0, 400.0)
    b = rows["TA-B"]
    assert (b["opening_stock"], b["closing_stock"], b["units_sold"], b["turnover"], b["days_of_inventory"]) == (20, 20, 0, 0.0, None)
    d = rows["TA-D"]
    assert (d["opening_stock"], d["closing_stock"], d["average_stock"], d["units_sold"]) == (10, 5, 7.5, 0)
    assert data["summary"] == {
        "products": 3,
        "units_sold": 40,
        "cost_of_units_sold": 400.0,
        "average_stock_value": 1075.0,
        "turnover": 0.37,
        "days_of_inventory": 83.3,
        "not_selling": 2,
    }


def test_turnover_sorting(admin_headers, stocked):
    fastest = [p["product_code"] for p in get("inventory-turnover", admin_headers, **MARCH)["products"]]
    slowest = [p["product_code"] for p in get("inventory-turnover", admin_headers, sort="slowest", **MARCH)["products"]]

    assert fastest == ["TA-A", "TA-B", "TA-D"]
    assert slowest == ["TA-B", "TA-D", "TA-A"]


def test_product_sold_out_with_no_stock_left_has_no_turnover(admin_headers, make_product, move):
    p = make_product("TA-E", quantity=0)
    move(p, "PURCHASE", 5, "2026-03-02T09:00:00")
    move(p, "SALE", -5, "2026-03-03T09:00:00", order=True)

    [row] = get("inventory-turnover", admin_headers, **MARCH)["products"]

    # Opening and closing stock are both 0: there is no average stock to turn over.
    assert (row["average_stock"], row["units_sold"], row["turnover"], row["days_of_inventory"]) == (0.0, 5, None, None)


def test_turnover_defaults_to_ninety_days(admin_headers):
    data = get("inventory-turnover", admin_headers)

    assert data["period"]["days"] == 90
    assert data["products"] == []
    assert data["summary"]["turnover"] is None


@pytest.mark.parametrize("role", ["ADMIN", "MANAGER", "SALES", "ANALYST"])
def test_every_role_can_read_turnover(headers_for_role, role):
    get("inventory-turnover", headers_for_role(role), **MARCH)


@pytest.mark.parametrize("params", [{"sort": "random"}, {"date_from": "2026-03-10", "date_to": "2026-03-01"}])
def test_invalid_turnover_requests_return_422(admin_headers, params):
    get("inventory-turnover", admin_headers, status=422, **params)
