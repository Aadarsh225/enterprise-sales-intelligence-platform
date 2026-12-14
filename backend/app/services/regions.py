"""Sales by region (Day 31).

Orders keep their delivery address as free text, so the region of an order is
taken from the customer's structured address book instead, in this order:
1. the customer's default SHIPPING address;
2. any other default address;
3. any SHIPPING address;
4. the oldest address.

Customers without an address are reported as "Unknown". Place names are
compared after trimming spaces and ignoring case, and shown as first entered.

Order value and periods follow app/services/analytics.py: non-cancelled
orders, whole UTC days.
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import case, distinct, func, select
from sqlalchemy.dialects.postgresql import aggregate_order_by, distinct_on
from sqlalchemy.orm import Session

from app.models.customers import CustomerAddress
from app.models.sales import Order
from app.services.analytics import _counted_orders, _with_share, period_info

LEVELS = ("country", "state", "city")
UNKNOWN = "Unknown"


def _customer_regions():
    """One address per customer (DISTINCT ON), chosen by the priority above."""
    priority = case(
        ((CustomerAddress.is_default.is_(True)) & (CustomerAddress.address_type == "SHIPPING"), 0),
        (CustomerAddress.is_default.is_(True), 1),
        (CustomerAddress.address_type == "SHIPPING", 2),
        else_=3,
    )
    return (
        select(
            CustomerAddress.customer_id,
            func.trim(CustomerAddress.country).label("country"),
            func.nullif(func.trim(CustomerAddress.state_province), "").label("state"),
            func.trim(CustomerAddress.city).label("city"),
            CustomerAddress.created_at,
        )
        .ext(distinct_on(CustomerAddress.customer_id))
        .order_by(CustomerAddress.customer_id, priority, CustomerAddress.created_at, CustomerAddress.id)
        .subquery()
    )


def by_region(db: Session, start: date, end: date, level: str = "country") -> dict:
    regions = _customer_regions()
    columns = {"country": [regions.c.country], "state": [regions.c.country, regions.c.state], "city": [regions.c.country, regions.c.state, regions.c.city]}[level]
    keys = [func.lower(column) for column in columns]
    # The spelling of the earliest address in the group.
    labels = [func.array_agg(aggregate_order_by(column, regions.c.created_at, regions.c.customer_id))[1] for column in columns]
    value = func.sum(Order.total_amount)
    rows = db.execute(
        select(*labels, func.count(Order.id), func.count(distinct(Order.customer_id)), value)
        .select_from(Order)
        .outerjoin(regions, regions.c.customer_id == Order.customer_id)
        .where(_counted_orders(start, end))
        .group_by(*keys)
        .order_by(value.desc(), *keys)
    ).all()

    out = []
    for row in rows:
        names = list(row[: len(columns)])
        entry = {"country": names[0] or UNKNOWN}
        if level in ("state", "city"):
            entry["state"] = names[1] if names[0] else None
        if level == "city":
            entry["city"] = names[2] if names[0] else None
        entry.update({"orders": row[-3], "customers": row[-2], "order_value": Decimal(row[-1])})
        out.append(entry)
    return {"period": period_info(start, end), "level": level, "regions": _with_share(out)}
