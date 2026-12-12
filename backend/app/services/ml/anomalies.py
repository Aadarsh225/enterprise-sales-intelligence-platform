"""Anomaly detection with robust z-scores (Iglewicz & Hoaglin).

    modified z = 0.6745 * (value - median) / MAD

where MAD is the median absolute deviation of the baseline. Median and MAD are
not dragged around by the outliers being looked for, unlike mean and standard
deviation. A value is flagged when |z| exceeds ``THRESHOLD`` (3.5, the
authors' recommendation). When MAD is zero the mean absolute deviation × 1.2533
is used instead; when that is zero too the baseline is constant and nothing
is scored.

**Unusual days.** Each UTC day in the period is compared with the
``WINDOW`` days before it (order value of non-cancelled orders, days without
orders counting as zero). Days before the first recorded order are not part
of any baseline, and a day needs ``MIN_BASELINE_DAYS`` of baseline to be scored.

**Unusual orders.** Each non-cancelled order placed in the period is compared,
on a logarithmic scale (order values are skewed), with every non-cancelled
order placed in the ``ORDER_BASELINE_DAYS`` up to the end of the period. At
least ``MIN_BASELINE_ORDERS`` orders are needed.
"""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from math import exp, log1p
from statistics import median

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.db.errors import money_out
from app.models.customers import Customer
from app.models.sales import Order
from app.services.analytics import customer_name, period_info, utc_iso

THRESHOLD = 3.5
WINDOW = 28
MIN_BASELINE_DAYS = 14
ORDER_BASELINE_DAYS = 365
MIN_BASELINE_ORDERS = 20
METHOD = "Robust z-score (median and median absolute deviation)"


def _start(day: date) -> datetime:
    return datetime.combine(day, time.min, timezone.utc)


def robust_scale(values: list[float]) -> tuple[float, float]:
    """(median, scale) where scale is MAD, or the mean-absolute-deviation fallback."""
    centre = median(values)
    deviations = [abs(v - centre) for v in values]
    mad = median(deviations)
    if mad > 0:
        return centre, mad
    # With z = 0.6745 * (x - m) / scale this gives (x - m) / (1.253314 * mean absolute deviation).
    return centre, 0.6745 * 1.253314 * sum(deviations) / len(deviations)


def modified_z(value: float, centre: float, scale: float) -> float:
    return 0.6745 * (value - centre) / scale


def unusual_days(db: Session, start: date, end: date) -> dict:
    base = {"period": period_info(start, end), "method": METHOD, "threshold": THRESHOLD, "window_days": WINDOW}
    first = db.scalar(select(func.min(Order.order_date)).where(Order.order_status != "CANCELLED"))
    if first is None:
        return {**base, "available": False, "reason": "No orders have been recorded yet.", "scored_days": 0, "days": []}
    first_day = first.astimezone(timezone.utc).date()

    load_from = max(first_day, start - timedelta(days=WINDOW))
    utc_day = func.date(func.timezone("UTC", Order.order_date))
    rows = db.execute(
        select(utc_day, func.count(Order.id), func.sum(Order.total_amount))
        .where(Order.order_status != "CANCELLED", Order.order_date >= _start(load_from), Order.order_date < _start(end + timedelta(days=1)))
        .group_by(utc_day)
    ).all()
    daily = {r[0]: (r[1], float(r[2])) for r in rows}

    flagged, scored = [], 0
    day = max(start, first_day)
    while day <= end:
        window = [daily.get(day - timedelta(days=k), (0, 0.0))[1] for k in range(1, WINDOW + 1) if day - timedelta(days=k) >= first_day]
        if len(window) >= MIN_BASELINE_DAYS:
            centre, scale = robust_scale(window)
            if scale > 0:
                scored += 1
                orders, value = daily.get(day, (0, 0.0))
                z = modified_z(value, centre, scale)
                if abs(z) > THRESHOLD:
                    flagged.append(
                        {
                            "day": day.isoformat(),
                            "orders": orders,
                            "order_value": round(value, 2),
                            "expected_value": round(centre, 2),
                            "score": round(z, 2),
                            "direction": "high" if z > 0 else "low",
                        }
                    )
        day += timedelta(days=1)

    if scored == 0:
        return {
            **base,
            "available": False,
            "reason": f"Each day needs {MIN_BASELINE_DAYS} earlier days of varying order history to be judged; none in this period has.",
            "scored_days": 0,
            "days": [],
        }
    flagged.sort(key=lambda d: (-abs(d["score"]), d["day"]))
    return {**base, "available": True, "reason": None, "scored_days": scored, "days": flagged}


def unusual_orders(db: Session, start: date, end: date) -> dict:
    base = {"period": period_info(start, end), "method": METHOD, "threshold": THRESHOLD, "baseline_days": ORDER_BASELINE_DAYS}
    period_end = _start(end + timedelta(days=1))
    baseline = [
        float(v)
        for v in db.scalars(
            select(Order.total_amount).where(
                Order.order_status != "CANCELLED",
                Order.order_date >= _start(end - timedelta(days=ORDER_BASELINE_DAYS - 1)),
                Order.order_date < period_end,
            )
        )
    ]
    if len(baseline) < MIN_BASELINE_ORDERS:
        return {
            **base,
            "available": False,
            "reason": f"At least {MIN_BASELINE_ORDERS} orders in the {ORDER_BASELINE_DAYS} days up to the end of the period are needed; "
            f"{len(baseline)} {'was' if len(baseline) == 1 else 'were'} found.",
            "typical_order_value": None,
            "scored_orders": 0,
            "orders": [],
        }
    centre, scale = robust_scale([log1p(v) for v in baseline])
    typical = money_out(Decimal(str(round(exp(centre) - 1, 2))))
    if scale == 0:
        return {
            **base,
            "available": False,
            "reason": "Every order in the baseline has the same value, so none can be unusual.",
            "typical_order_value": typical,
            "scored_orders": 0,
            "orders": [],
        }

    rows = db.execute(
        select(Order.id, Order.order_number, Order.order_date, Order.total_amount, Customer.customer_code, customer_name())
        .join(Customer, Customer.id == Order.customer_id)
        .where(and_(Order.order_status != "CANCELLED", Order.order_date >= _start(start), Order.order_date < period_end))
    ).all()
    flagged = []
    for oid, number, placed, total, code, name in rows:
        z = modified_z(log1p(float(total)), centre, scale)
        if abs(z) > THRESHOLD:
            flagged.append(
                {
                    "order_id": str(oid),
                    "order_number": number,
                    "order_date": utc_iso(placed),
                    "customer_code": code,
                    "customer_name": name,
                    "total_amount": money_out(total),
                    "score": round(z, 2),
                    "direction": "high" if z > 0 else "low",
                }
            )
    flagged.sort(key=lambda o: (-abs(o["score"]), o["order_number"]))
    return {**base, "available": True, "reason": None, "typical_order_value": typical, "scored_orders": len(rows), "orders": flagged}
