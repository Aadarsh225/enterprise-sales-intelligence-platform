"""Tests for the predictive insights (Day 21): forecasting, churn risk and anomalies."""
import random
from datetime import date, datetime, timedelta, timezone
from math import exp

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services.analytics import _bucket_start
from app.services.ml import anomalies, churn, forecasting
from tests.test_analytics import add_order  # noqa: F401  (fixture)

API = settings.API_V1_PREFIX
client = TestClient(app)


def get(path: str, headers, status: int = 200, **params):
    response = client.get(f"{API}/insights/{path}", params=params, headers=headers)
    assert response.status_code == status, response.text
    return response.json().get("data") if status == 200 else response.json()


def stamp(day: date, hour: int = 12) -> str:
    return datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc).isoformat()


ENDPOINTS = ("forecast", "churn", "churn/summary", "anomalies/days", "anomalies/orders")


@pytest.mark.parametrize("role", ["ADMIN", "MANAGER", "SALES", "ANALYST"])
def test_every_role_can_read_insights(role, headers_for_role):
    headers = headers_for_role(role)
    for path in ENDPOINTS:
        get(path, headers)


def test_insights_require_a_role_and_a_token(no_role_headers):
    for path in ENDPOINTS:
        assert client.get(f"{API}/insights/{path}", headers=no_role_headers).status_code == 403
        assert client.get(f"{API}/insights/{path}").status_code == 401


def test_parameter_validation(admin_headers):
    get("forecast", admin_headers, 422, horizon=27)
    get("forecast", admin_headers, 422, horizon=0)
    get("forecast", admin_headers, 422, granularity="year")
    get("forecast", admin_headers, 422, metric="profit")
    get("forecast", admin_headers, granularity="month", horizon=12)
    get("churn", admin_headers, 422, risk_level="extreme")
    get("churn", admin_headers, 422, offset=3)
    get("anomalies/days", admin_headers, 422, date_from="2026-03-02", date_to="2026-03-01")


def test_empty_database_is_reported_not_guessed(admin_headers):
    data = get("forecast", admin_headers)
    assert data["available"] is False and data["forecast"] == [] and data["model"] is None
    assert data["reason"] == "A forecast needs at least 8 complete weeks of order history; 0 are recorded."
    assert get("churn/summary", admin_headers)["reason"] == "No customer has ordered yet."
    assert get("churn", admin_headers) == []
    assert get("anomalies/days", admin_headers)["reason"] == "No orders have been recorded yet."
    orders = get("anomalies/orders", admin_headers)
    assert orders["available"] is False and orders["reason"].endswith("0 were found.")
    assert get("anomalies/days", admin_headers)["period"]["days"] == 90


# --------------------------------------------------------------------------- #
# Forecasting
# --------------------------------------------------------------------------- #

def test_model_fits_a_straight_line_exactly():
    model = forecasting.fit([10.0 + 5 * t for t in range(12)])
    assert model.sse == 0 and model.phi == 1.0
    assert model.forecast(3) == [70.0, 75.0, 80.0]
    assert model.spread(5) == 0.0


def test_interval_widens_with_the_horizon_and_backtest_beats_naive_on_a_trend():
    rng = random.Random(1)
    series = [100 + 3 * t + rng.gauss(0, 8) for t in range(30)]
    model = forecasting.fit(series)
    spreads = [model.spread(h) for h in range(1, 6)]
    assert spreads == sorted(spreads) and spreads[0] == pytest.approx(model.sigma())
    result = forecasting.backtest(series, 6)
    assert result["periods"] == 6 and result["beats_naive"] is True
    assert forecasting.backtest(series[:9], 6) is None  # too short to hold anything back


def test_weekly_forecast_from_recorded_orders(admin_headers, add_order, make_customer):  # noqa: F811
    customer = make_customer()
    this_week = _bucket_start(datetime.now(timezone.utc).date(), "week")
    for k in range(12):
        week = this_week - timedelta(weeks=12 - k)
        add_order(customer, stamp(week + timedelta(days=2)), f"{100 + 10 * k}.00")
    add_order(customer, stamp(this_week - timedelta(weeks=3)), "999.00", status="CANCELLED")
    # The current week is incomplete and stays out of the history.
    add_order(customer, stamp(this_week, hour=0), "5.00")

    data = get("forecast", admin_headers)
    assert data["available"] is True and data["granularity"] == "week" and data["horizon"] == 8
    assert [p["value"] for p in data["history"]] == [100.0 + 10 * k for k in range(12)]
    assert data["history"][-1]["period_start"] == (this_week - timedelta(weeks=1)).isoformat()
    first = data["forecast"][0]
    assert first["period_start"] == this_week.isoformat()
    assert first == {"period_start": this_week.isoformat(), "value": 220.0, "lower": 220.0, "upper": 220.0}
    assert [p["value"] for p in data["forecast"]] == [220.0 + 10 * h for h in range(8)]
    assert data["model"]["phi"] == 1.0 and data["model"]["residual_sd"] == 0.0
    assert data["backtest"]["mae"] == 0.0 and data["backtest"]["naive_mae"] > 0

    counts = get("forecast", admin_headers, metric="orders", horizon=2)
    assert [p["value"] for p in counts["history"]] == [1.0] * 12
    assert [p["value"] for p in counts["forecast"]] == [1.0, 1.0]


def test_too_little_history_is_explained(admin_headers, add_order, make_customer):  # noqa: F811
    customer = make_customer()
    this_month = _bucket_start(datetime.now(timezone.utc).date(), "month")
    add_order(customer, stamp(this_month - timedelta(days=40)), "10.00")
    data = get("forecast", admin_headers, granularity="month")
    assert data["available"] is False
    assert data["reason"] == "A forecast needs at least 8 complete months of order history; 2 are recorded."
    assert len(data["history"]) == 2


def test_forecast_never_goes_below_zero(admin_headers, add_order, make_customer):  # noqa: F811
    customer = make_customer()
    this_week = _bucket_start(datetime.now(timezone.utc).date(), "week")
    for k in range(10):
        add_order(customer, stamp(this_week - timedelta(weeks=10 - k) + timedelta(days=1)), f"{1000 - 100 * k}.00")
    data = get("forecast", admin_headers, horizon=26)
    assert all(p["value"] >= 0 and p["lower"] >= 0 for p in data["forecast"])
    assert data["forecast"][-1]["value"] == 0.0


# --------------------------------------------------------------------------- #
# Churn risk
# --------------------------------------------------------------------------- #

def test_churn_needs_a_repeat_customer(admin_headers, add_order, make_customer):  # noqa: F811
    add_order(make_customer(), "2026-03-01T10:00:00", "10.00")
    customer = make_customer()
    add_order(customer, "2026-03-02T09:00:00", "10.00")
    add_order(customer, "2026-03-02T17:00:00", "10.00")  # same day: still one order day
    data = get("churn/summary", admin_headers, as_of="2026-03-31")
    assert data["available"] is False and "two different days" in data["reason"]


def test_churn_risk_follows_each_customers_rhythm(admin_headers, add_order, make_customer):  # noqa: F811
    steady = make_customer("C-A", company_name="Steady Co")
    lapsed = make_customer("C-B", company_name="Lapsed Co")
    fresh = make_customer("C-C", company_name="Fresh Co")
    for day in ("2026-03-01", "2026-03-11", "2026-03-21"):
        add_order(steady, f"{day}T10:00:00", "100.00")
    add_order(steady, "2026-03-21T15:00:00", "50.00")
    add_order(lapsed, "2026-01-01T10:00:00", "500.00")
    add_order(lapsed, "2026-01-31T10:00:00", "500.00")
    add_order(lapsed, "2026-03-15T10:00:00", "900.00", status="CANCELLED")
    add_order(fresh, "2026-03-30T10:00:00", "20.00")
    add_order(fresh, "2026-04-05T10:00:00", "20.00")  # after the reference day

    rows = get("churn", admin_headers, as_of="2026-03-31")
    assert [r["customer_code"] for r in rows] == ["C-B", "C-A", "C-C"]
    b, a, c = rows
    # Typical gap = median of the repeat customers' mean gaps (10 and 30) = 20.
    assert a["expected_gap_days"] == 15.0  # (10 + 10 + 2 * 20) / 4
    assert a["churn_risk"] == round(1 - exp(-10 / 15), 3) and a["risk_level"] == "low"
    assert (a["orders"], a["order_days"], a["monetary"]) == (4, 3, 350.0)
    assert b["expected_gap_days"] == round(70 / 3, 1)
    assert b["churn_risk"] == round(1 - exp(-59 / (70 / 3)), 3) and b["risk_level"] == "high"
    assert b["days_since_last_order"] == 59 and b["days_overdue"] == 36 and b["expected_next_order"] == "2026-02-23"
    assert c["expected_gap_days"] == 20.0 and c["risk_level"] == "low" and c["days_since_last_order"] == 1

    summary = get("churn/summary", admin_headers, as_of="2026-03-31")
    assert summary["available"] is True and summary["typical_gap_days"] == 20.0 and summary["customers"] == 3
    levels = {lv["risk_level"]: lv for lv in summary["levels"]}
    assert (levels["high"]["customers"], levels["high"]["monetary"]) == (1, 1000.0)
    assert levels["low"]["customers"] == 2 and levels["medium"]["customers"] == 0
    assert levels["low"]["share_percent"] == 66.7

    assert [r["customer_code"] for r in get("churn", admin_headers, as_of="2026-03-31", risk_level="high")] == ["C-B"]
    page = get("churn", admin_headers, as_of="2026-03-31", limit=1, offset=1)
    assert page["total"] == 3 and [r["customer_code"] for r in page["items"]] == ["C-A"]


def test_risk_levels():
    assert [churn.level_for(r) for r in (0.0, 0.49, 0.5, 0.79, 0.8, 1.0)] == ["low", "low", "medium", "medium", "high", "high"]


# --------------------------------------------------------------------------- #
# Anomalies
# --------------------------------------------------------------------------- #

def test_robust_scale():
    assert anomalies.robust_scale([1, 2, 3, 4, 100]) == (3, 1)
    centre, scale = anomalies.robust_scale([5, 5, 5, 5, 9])
    assert centre == 5 and scale == pytest.approx(0.6745 * 1.253314 * 0.8)
    assert anomalies.robust_scale([7, 7, 7]) == (7, 0.0)


def test_unusual_days(admin_headers, add_order, make_customer):  # noqa: F811
    customer = make_customer()
    first = date(2026, 1, 1)
    for i in range(41):
        day = first + timedelta(days=i)
        if i == 35:
            continue  # a day without any orders
        value = "1000.00" if i == 40 else f"{100 + (i % 5) * 10}.00"
        add_order(customer, stamp(day), value)

    data = get("anomalies/days", admin_headers, date_from="2026-01-31", date_to="2026-02-10")
    assert data["available"] is True and data["scored_days"] == 11
    assert [(d["day"], d["direction"]) for d in data["days"]] == [("2026-02-10", "high"), ("2026-02-05", "low")]
    spike = data["days"][0]
    assert spike["order_value"] == 1000.0 and spike["expected_value"] == 120.0 and spike["orders"] == 1
    assert spike["score"] == round(0.6745 * (1000 - 120) / 10, 2)

    early = get("anomalies/days", admin_headers, date_from="2026-01-01", date_to="2026-01-10")
    assert early["available"] is False and "14 earlier days" in early["reason"]


def test_unusual_orders(admin_headers, add_order, make_customer):  # noqa: F811
    customer = make_customer("C-AN", company_name="Anomaly Co")
    for i in range(25):
        add_order(customer, stamp(date(2026, 2, 1) + timedelta(days=i)), f"{50 + i}.00")
    big = add_order(customer, "2026-03-10T10:00:00", "5000.00")
    tiny = add_order(customer, "2026-03-11T10:00:00", "0.50")
    add_order(customer, "2026-03-12T10:00:00", "90000.00", status="CANCELLED")

    data = get("anomalies/orders", admin_headers, date_from="2026-03-01", date_to="2026-03-31")
    assert data["available"] is True and data["scored_orders"] == 2
    assert data["typical_order_value"] == pytest.approx(62.0, abs=1)
    flagged = {o["order_number"]: o for o in data["orders"]}
    assert set(flagged) == {big.order_number, tiny.order_number}
    assert flagged[big.order_number]["direction"] == "high" and flagged[big.order_number]["total_amount"] == 5000.0
    assert flagged[tiny.order_number]["direction"] == "low"
    assert flagged[big.order_number]["customer_name"] == "Anomaly Co"
    assert flagged[big.order_number]["order_date"].startswith("2026-03-10T10:00:00")

    february = get("anomalies/orders", admin_headers, date_from="2026-02-01", date_to="2026-02-28")
    assert february["available"] is True and february["orders"] == []
    short = get("anomalies/orders", admin_headers, date_from="2026-02-01", date_to="2026-02-05")
    assert short["available"] is False and short["reason"].endswith("5 were found.")
