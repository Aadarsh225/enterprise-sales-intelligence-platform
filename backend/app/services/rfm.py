"""RFM customer segmentation (Day 20).

For every customer with at least one non-cancelled order placed on or before
the reference date ("as of", a UTC day):

- **Recency**: days from the customer's last order to the reference date.
- **Frequency**: number of orders.
- **Monetary**: total order value.

Each measure is scored 1–5 by its position among all scored customers
(quintiles). Customers with equal values get the same score, and a better
value never gets a lower score: fewer days since the last order, more orders
and more spend all score higher. With fewer than five customers not every
score is used.

Segments follow the widely used recency × frequency grid:

    R\\F   1            2            3              4              5
    5     New          Potential    Potential      Champions      Champions
    4     Promising    Potential    Potential      Loyal          Loyal
    3     About to     About to     Need           Loyal          Loyal
          sleep        sleep        attention
    2     Hibernating  Hibernating  At risk        At risk        Can't lose
    1     Hibernating  Hibernating  At risk        At risk        Can't lose
"""
from bisect import bisect_left, bisect_right
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.errors import money_out
from app.models.customers import Customer
from app.models.sales import Order
from app.services.analytics import customer_name, utc_iso

SEGMENTS = (
    "Champions",
    "Loyal customers",
    "Potential loyalists",
    "New customers",
    "Promising",
    "Need attention",
    "About to sleep",
    "At risk",
    "Can't lose",
    "Hibernating",
)

SEGMENT_DESCRIPTIONS = {
    "Champions": "Bought recently, buy often and spend the most.",
    "Loyal customers": "Buy regularly; responsive to loyalty offers.",
    "Potential loyalists": "Recent customers with more than one order.",
    "New customers": "Bought very recently, for the first time.",
    "Promising": "Recent buyers who have not ordered often yet.",
    "Need attention": "Average recency and frequency; may slip away.",
    "About to sleep": "Below-average recency and frequency.",
    "At risk": "Bought often, but not for a while.",
    "Can't lose": "Used to order the most; have not returned recently.",
    "Hibernating": "Last ordered long ago and rarely.",
}


def segment_for(r: int, f: int) -> str:
    if r >= 5 and f >= 4:
        return "Champions"
    if r >= 3 and f >= 4:
        return "Loyal customers"
    if r >= 4 and f in (2, 3):
        return "Potential loyalists"
    if r == 5 and f == 1:
        return "New customers"
    if r == 4 and f == 1:
        return "Promising"
    if r == 3 and f == 3:
        return "Need attention"
    if r == 3:
        return "About to sleep"
    if f == 5:
        return "Can't lose"
    if f in (3, 4):
        return "At risk"
    return "Hibernating"


def _scores(values: list, higher_is_better: bool) -> list[int]:
    """Quintile score 1–5 for each value; ties share a score."""
    n = len(values)
    ordered = sorted(values)
    scores = []
    for value in values:
        if higher_is_better:
            below = bisect_left(ordered, value)
        else:
            below = n - bisect_right(ordered, value)
        scores.append(1 + (5 * below) // n)
    return scores


def score_customers(db: Session, as_of: date) -> list[dict]:
    cutoff = datetime.combine(as_of + timedelta(days=1), time.min, timezone.utc)
    rows = db.execute(
        select(
            Customer.id,
            Customer.customer_code,
            customer_name(),
            func.max(Order.order_date),
            func.count(Order.id),
            func.sum(Order.total_amount),
        )
        .join(Order, Order.customer_id == Customer.id)
        .where(Order.order_status != "CANCELLED", Order.order_date < cutoff)
        .group_by(Customer.id, Customer.customer_code, Customer.company_name, Customer.first_name, Customer.last_name)
        .order_by(Customer.customer_code)
    ).all()
    if not rows:
        return []

    recency = [(as_of - r[3].astimezone(timezone.utc).date()).days for r in rows]
    frequency = [r[4] for r in rows]
    monetary = [Decimal(r[5]) for r in rows]
    r_scores = _scores(recency, higher_is_better=False)
    f_scores = _scores(frequency, higher_is_better=True)
    m_scores = _scores(monetary, higher_is_better=True)

    customers = []
    for i, row in enumerate(rows):
        r, f, m = r_scores[i], f_scores[i], m_scores[i]
        customers.append(
            {
                "customer_id": str(row[0]),
                "customer_code": row[1],
                "name": row[2],
                "last_order_date": utc_iso(row[3]),
                "recency_days": recency[i],
                "frequency": frequency[i],
                "monetary": monetary[i],
                "r_score": r,
                "f_score": f,
                "m_score": m,
                "rfm_score": f"{r}{f}{m}",
                "segment": segment_for(r, f),
            }
        )
    return customers


def customers_out(customers: list[dict]) -> list[dict]:
    return [{**c, "monetary": money_out(c["monetary"])} for c in customers]


def segment_summary(customers: list[dict]) -> list[dict]:
    total = len(customers)
    total_value = sum((c["monetary"] for c in customers), Decimal("0"))
    result = []
    for name in SEGMENTS:
        members = [c for c in customers if c["segment"] == name]
        value = sum((c["monetary"] for c in members), Decimal("0"))
        count = len(members)
        result.append(
            {
                "segment": name,
                "description": SEGMENT_DESCRIPTIONS[name],
                "customers": count,
                "share_percent": round(count * 100 / total, 1) if total else 0.0,
                "monetary": money_out(value),
                "monetary_share_percent": round(float(value * 100 / total_value), 1) if total_value else 0.0,
                "average_recency_days": round(sum(c["recency_days"] for c in members) / count, 1) if count else None,
                "average_frequency": round(sum(c["frequency"] for c in members) / count, 2) if count else None,
            }
        )
    return result
