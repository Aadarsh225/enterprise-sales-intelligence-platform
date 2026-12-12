"""Churn risk from each customer's own ordering rhythm.

Method
------
For every customer with a non-cancelled order on or before the reference day
(``as_of``, a UTC day) the model looks at the distinct UTC days they ordered on:

1. **Typical gap.** The average number of days between consecutive order days,
   shrunk towards the gap typical of all repeat customers (the median of their
   average gaps), as if every customer had also shown ``PRIOR_WEIGHT`` gaps of
   that typical length:

       expected_gap = (sum of own gaps + K * typical gap) / (own gaps + K)

   A customer with one order therefore gets the typical gap, and a customer
   with a long history mostly their own.

2. **Churn risk.** Treating the time to an active customer's next order as
   exponential with that mean, the risk is the probability that such a
   customer would already have ordered again by now:

       risk = 1 - exp(-days_since_last_order / expected_gap)

   0 means the customer ordered today; around 0.63 means they are exactly one
   typical gap past their last order; 0.8 or more means the silence is
   unusually long for them.

Levels: low below 0.5, medium below 0.8, high from 0.8.

Without at least one customer who ordered on two different days there is no
rhythm to learn from, and the model reports that instead of a score.
"""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from math import exp
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.errors import money_out
from app.models.customers import Customer
from app.models.sales import Order
from app.services.analytics import customer_name

PRIOR_WEIGHT = 2
LEVELS = ("low", "medium", "high")
METHOD = "Purchase-rhythm model (exponential inter-order time, pooled prior)"


def level_for(risk: float) -> str:
    if risk >= 0.8:
        return "high"
    if risk >= 0.5:
        return "medium"
    return "low"


def _histories(db: Session, as_of: date) -> list[dict]:
    cutoff = datetime.combine(as_of + timedelta(days=1), time.min, timezone.utc)
    day = func.date(func.timezone("UTC", Order.order_date))
    rows = db.execute(
        select(Customer.id, Customer.customer_code, customer_name(), day, func.count(Order.id), func.sum(Order.total_amount))
        .join(Order, Order.customer_id == Customer.id)
        .where(Order.order_status != "CANCELLED", Order.order_date < cutoff)
        .group_by(Customer.id, Customer.customer_code, Customer.company_name, Customer.first_name, Customer.last_name, day)
        .order_by(Customer.customer_code, day)
    ).all()
    customers: dict = {}
    for cid, code, name, order_day, count, value in rows:
        c = customers.setdefault(cid, {"id": cid, "code": code, "name": name, "days": [], "orders": 0, "value": Decimal("0")})
        c["days"].append(order_day)
        c["orders"] += count
        c["value"] += Decimal(value)
    return list(customers.values())


def score(db: Session, as_of: date) -> dict:
    customers = _histories(db, as_of)
    base = {"as_of": as_of.isoformat(), "method": METHOD, "prior_weight": PRIOR_WEIGHT}
    if not customers:
        return {**base, "available": False, "reason": "No customer has ordered yet.", "typical_gap_days": None, "customers": []}

    gaps = {c["id"]: [(b - a).days for a, b in zip(c["days"], c["days"][1:])] for c in customers}
    repeat_means = [sum(g) / len(g) for g in gaps.values() if g]
    if not repeat_means:
        return {
            **base,
            "available": False,
            "reason": "No customer has ordered on two different days yet, so there is no ordering rhythm to learn from.",
            "typical_gap_days": None,
            "customers": [],
        }
    typical = median(repeat_means)

    scored = []
    for c in customers:
        own = gaps[c["id"]]
        expected = (sum(own) + PRIOR_WEIGHT * typical) / (len(own) + PRIOR_WEIGHT)
        last = c["days"][-1]
        recency = (as_of - last).days
        risk = 1 - exp(-recency / expected) if expected > 0 else 1.0
        scored.append(
            {
                "customer_id": str(c["id"]),
                "customer_code": c["code"],
                "name": c["name"],
                "orders": c["orders"],
                "order_days": len(c["days"]),
                "monetary": c["value"],
                "last_order_day": last.isoformat(),
                "days_since_last_order": recency,
                "expected_gap_days": round(expected, 1),
                "expected_next_order": (last + timedelta(days=round(expected))).isoformat(),
                "days_overdue": max(0, recency - round(expected)),
                "churn_risk": round(risk, 3),
                "risk_level": level_for(risk),
            }
        )
    scored.sort(key=lambda c: (-c["churn_risk"], -c["monetary"], c["customer_code"]))
    return {**base, "available": True, "reason": None, "typical_gap_days": round(typical, 1), "customers": scored}


def customers_out(customers: list[dict]) -> list[dict]:
    return [{**c, "monetary": money_out(c["monetary"])} for c in customers]


def summary(result: dict) -> dict:
    customers = result["customers"]
    total = len(customers)
    levels = []
    for level in LEVELS:
        members = [c for c in customers if c["risk_level"] == level]
        levels.append(
            {
                "risk_level": level,
                "customers": len(members),
                "share_percent": round(len(members) * 100 / total, 1) if total else 0.0,
                "monetary": money_out(sum((c["monetary"] for c in members), Decimal("0"))),
            }
        )
    return {
        key: result[key] for key in ("as_of", "method", "prior_weight", "available", "reason", "typical_gap_days")
    } | {"customers": total, "levels": levels}
