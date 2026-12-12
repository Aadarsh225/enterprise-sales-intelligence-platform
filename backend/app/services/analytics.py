"""Sales analytics computed in PostgreSQL from real orders and payments (Day 20).

Definitions used everywhere
---------------------------
- **Period**: whole UTC days, ``date_from`` to ``date_to`` inclusive. An order
  belongs to the day of its ``order_date`` in UTC.
- **Order value**: the sum of ``total_amount`` of non-cancelled orders. It is
  what customers ordered, not necessarily what has been paid.
- **Payments received**: completed payments whose ``transaction_date`` falls
  in the period.
- **Previous period**: the same number of days immediately before the period.
  A change is reported only when the previous value is not zero; otherwise
  it is ``None`` (a percentage of nothing is meaningless).

Nothing here is estimated: an empty period returns zeros.
"""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import and_, distinct, func, select
from sqlalchemy.orm import Session

from app.db.errors import money_out
from app.models.customers import Customer
from app.models.organization import Employee
from app.models.products import Category, Product
from app.models.sales import ORDER_STATUSES, Order, OrderItem, Payment

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
GRANULARITIES = ("day", "week", "month")
MAX_BUCKETS = 400
MAX_DAYS = 366 * 5
DEFAULT_DAYS = 30


# --------------------------------------------------------------------------- #
# Periods
# --------------------------------------------------------------------------- #

def today_utc() -> date:
    return datetime.now(timezone.utc).date()


def resolve_period(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    """Defaults to the last 30 days ending today (UTC); validates the range."""
    end = date_to or today_utc()
    start = date_from or end - timedelta(days=DEFAULT_DAYS - 1)
    if start > end:
        raise HTTPException(status_code=422, detail="date_from must not be after date_to")
    if (end - start).days + 1 > MAX_DAYS:
        raise HTTPException(status_code=422, detail=f"The period can be at most {MAX_DAYS} days")
    return start, end


def _bounds(start: date, end: date) -> tuple[datetime, datetime]:
    return datetime.combine(start, time.min, timezone.utc), datetime.combine(end + timedelta(days=1), time.min, timezone.utc)


def _in_period(column, start: date, end: date):
    low, high = _bounds(start, end)
    return and_(column >= low, column < high)


def _counted_orders(start: date, end: date):
    return and_(Order.order_status != "CANCELLED", _in_period(Order.order_date, start, end))


def period_info(start: date, end: date) -> dict:
    return {"date_from": start.isoformat(), "date_to": end.isoformat(), "days": (end - start).days + 1}


def _change(current: Decimal | int, previous: Decimal | int) -> float | None:
    if not previous:
        return None
    return float((Decimal(current) - Decimal(previous)) * 100 / Decimal(previous))


# --------------------------------------------------------------------------- #
# Summary
# --------------------------------------------------------------------------- #

def _totals(db: Session, start: date, end: date) -> dict:
    row = db.execute(
        select(
            func.count(Order.id),
            func.coalesce(func.sum(Order.total_amount), 0),
            func.count(distinct(Order.customer_id)),
        ).where(_counted_orders(start, end))
    ).one()
    orders, value, customers = row[0], Decimal(row[1]), row[2]
    units = db.scalar(
        select(func.coalesce(func.sum(OrderItem.quantity), 0)).join(Order, Order.id == OrderItem.order_id).where(_counted_orders(start, end))
    )
    cancelled = db.scalar(
        select(func.count(Order.id)).where(Order.order_status == "CANCELLED", _in_period(Order.order_date, start, end))
    )
    received = Decimal(
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.payment_status == "COMPLETED", _in_period(Payment.transaction_date, start, end)
            )
        )
    )
    average = (value / orders).quantize(CENT) if orders else ZERO
    return {
        "orders": orders,
        "order_value": value,
        "average_order_value": average,
        "customers": customers,
        "units": int(units),
        "cancelled_orders": cancelled,
        "payments_received": received,
    }


def summary(db: Session, start: date, end: date) -> dict:
    days = (end - start).days + 1
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=days - 1)
    current = _totals(db, start, end)
    previous = _totals(db, previous_start, previous_end)
    money = ("order_value", "average_order_value", "payments_received")

    def out(totals: dict) -> dict:
        return {key: money_out(value) if key in money else value for key, value in totals.items()}

    return {
        "period": period_info(start, end),
        "previous_period": period_info(previous_start, previous_end),
        "current": out(current),
        "previous": out(previous),
        "change_percent": {key: _change(current[key], previous[key]) for key in current},
    }


# --------------------------------------------------------------------------- #
# Trend
# --------------------------------------------------------------------------- #

def _bucket_start(day: date, granularity: str) -> date:
    if granularity == "month":
        return day.replace(day=1)
    if granularity == "week":
        return day - timedelta(days=day.weekday())  # ISO weeks start on Monday
    return day


def _next_bucket(day: date, granularity: str) -> date:
    if granularity == "month":
        return (day.replace(day=28) + timedelta(days=4)).replace(day=1)
    return day + timedelta(days=7 if granularity == "week" else 1)


def trend(db: Session, start: date, end: date, granularity: str) -> dict:
    buckets: list[date] = []
    cursor = _bucket_start(start, granularity)
    while cursor <= end:
        buckets.append(cursor)
        if len(buckets) > MAX_BUCKETS:
            raise HTTPException(status_code=422, detail=f"Too many {granularity}s in the period; choose a coarser granularity")
        cursor = _next_bucket(cursor, granularity)

    utc_day = func.timezone("UTC", Order.order_date)
    bucket = func.date_trunc(granularity, utc_day)
    rows = db.execute(
        select(bucket, func.count(Order.id), func.coalesce(func.sum(Order.total_amount), 0))
        .where(_counted_orders(start, end))
        .group_by(bucket)
    ).all()
    found = {row[0].date(): (row[1], Decimal(row[2])) for row in rows}
    return {
        "period": period_info(start, end),
        "granularity": granularity,
        "points": [
            {
                "period_start": b.isoformat(),
                "orders": found.get(b, (0, ZERO))[0],
                "order_value": money_out(found.get(b, (0, ZERO))[1]),
            }
            for b in buckets
        ],
    }


# --------------------------------------------------------------------------- #
# Breakdowns
# --------------------------------------------------------------------------- #

def status_breakdown(db: Session, start: date, end: date) -> dict:
    rows = dict(
        (status, (count, Decimal(value)))
        for status, count, value in db.execute(
            select(Order.order_status, func.count(Order.id), func.coalesce(func.sum(Order.total_amount), 0))
            .where(_in_period(Order.order_date, start, end))
            .group_by(Order.order_status)
        )
    )
    total = sum(count for count, _ in rows.values())
    return {
        "period": period_info(start, end),
        "total_orders": total,
        "statuses": [
            {
                "status": status,
                "orders": rows.get(status, (0, ZERO))[0],
                "share_percent": round(rows.get(status, (0, ZERO))[0] * 100 / total, 1) if total else 0.0,
                "order_value": money_out(rows.get(status, (0, ZERO))[1]),
            }
            for status in ORDER_STATUSES
        ],
    }


def _with_share(rows: list[dict], key: str = "order_value") -> list[dict]:
    total = sum(row[key] for row in rows)
    for row in rows:
        row["share_percent"] = round(float(row[key] * 100 / total), 1) if total else 0.0
        row[key] = money_out(row[key])
    return rows


def top_products(db: Session, start: date, end: date, limit: int) -> dict:
    value = func.sum(OrderItem.line_total)
    rows = db.execute(
        select(
            Product.id, Product.product_code, Product.name, func.sum(OrderItem.quantity), value, func.count(distinct(Order.id))
        )
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(_counted_orders(start, end))
        .group_by(Product.id, Product.product_code, Product.name)
        .order_by(value.desc(), Product.product_code)
        .limit(limit)
    ).all()
    return {
        "period": period_info(start, end),
        "products": [
            {"product_id": str(r[0]), "product_code": r[1], "name": r[2], "units": int(r[3]), "order_value": money_out(r[4]), "orders": r[5]}
            for r in rows
        ],
    }


def utc_iso(moment: datetime | None) -> str | None:
    """Timestamps are reported in UTC, the zone every period is defined in."""
    return moment.astimezone(timezone.utc).isoformat() if moment else None


def customer_name():
    return func.coalesce(Customer.company_name, func.nullif(func.concat_ws(" ", Customer.first_name, Customer.last_name), ""), Customer.customer_code)


def top_customers(db: Session, start: date, end: date, limit: int) -> dict:
    value = func.sum(Order.total_amount)
    rows = db.execute(
        select(Customer.id, Customer.customer_code, customer_name(), func.count(Order.id), value, func.max(Order.order_date))
        .join(Order, Order.customer_id == Customer.id)
        .where(_counted_orders(start, end))
        .group_by(Customer.id, Customer.customer_code, Customer.company_name, Customer.first_name, Customer.last_name)
        .order_by(value.desc(), Customer.customer_code)
        .limit(limit)
    ).all()
    return {
        "period": period_info(start, end),
        "customers": [
            {
                "customer_id": str(r[0]),
                "customer_code": r[1],
                "name": r[2],
                "orders": r[3],
                "order_value": money_out(r[4]),
                "last_order_date": utc_iso(r[5]),
            }
            for r in rows
        ],
    }


def by_category(db: Session, start: date, end: date) -> dict:
    value = func.sum(OrderItem.line_total)
    rows = db.execute(
        select(Category.id, Category.name, func.sum(OrderItem.quantity), value)
        .select_from(OrderItem)
        .join(Order, Order.id == OrderItem.order_id)
        .join(Product, Product.id == OrderItem.product_id)
        .outerjoin(Category, Category.id == Product.category_id)
        .where(_counted_orders(start, end))
        .group_by(Category.id, Category.name)
        .order_by(value.desc(), Category.name)
    ).all()
    categories = [
        {"category_id": str(r[0]) if r[0] else None, "name": r[1] or "Uncategorized", "units": int(r[2]), "order_value": Decimal(r[3])}
        for r in rows
    ]
    return {"period": period_info(start, end), "categories": _with_share(categories)}


def by_salesperson(db: Session, start: date, end: date) -> dict:
    value = func.sum(Order.total_amount)
    rows = db.execute(
        select(Employee.id, Employee.employee_code, Employee.first_name, Employee.last_name, func.count(Order.id), value)
        .select_from(Order)
        .outerjoin(Employee, Employee.id == Order.salesperson_id)
        .where(_counted_orders(start, end))
        .group_by(Employee.id, Employee.employee_code, Employee.first_name, Employee.last_name)
        .order_by(value.desc(), Employee.employee_code)
    ).all()
    people = [
        {
            "employee_id": str(r[0]) if r[0] else None,
            "employee_code": r[1],
            "name": f"{r[2]} {r[3]}" if r[0] else "Unassigned",
            "orders": r[4],
            "order_value": Decimal(r[5]),
        }
        for r in rows
    ]
    return {"period": period_info(start, end), "salespeople": _with_share(people)}
