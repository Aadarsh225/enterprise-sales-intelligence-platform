"""Customer cohort retention (Day 31).

- A customer's **cohort** is the UTC calendar month of their first
  non-cancelled order, ever.
- For each cohort, month offset 0 is that month, offset 1 the next month, and
  so on up to the last month of the report.
- **Active** customers at an offset are cohort members with at least one
  non-cancelled order in that month. **Retention** is active ÷ cohort size.
- The **average** row weights every cohort by its size and only counts
  cohorts old enough to have reached that offset.
"""
from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import and_, distinct, func, select
from sqlalchemy.orm import Session

from app.db.errors import money_out
from app.models.sales import Order
from app.services.analytics import today_utc

MAX_MONTHS = 36
DEFAULT_MONTHS = 12


def _month(text: str | None) -> date:
    if text is None:
        today = today_utc()
        return date(today.year, today.month, 1)
    try:
        year, month = (int(part) for part in text.split("-"))
        return date(year, month, 1)
    except ValueError:
        raise HTTPException(status_code=422, detail="month_to must be a month in the form YYYY-MM")


def _add_months(month: date, count: int) -> date:
    index = month.year * 12 + month.month - 1 + count
    return date(index // 12, index % 12 + 1, 1)


def _months_between(first: date, last: date) -> int:
    return (last.year - first.year) * 12 + last.month - first.month


def retention(db: Session, months: int = DEFAULT_MONTHS, month_to: str | None = None) -> dict:
    last = _month(month_to)
    first = _add_months(last, -(months - 1))
    order_month = func.date_trunc("month", func.timezone("UTC", Order.order_date))
    counted = Order.order_status != "CANCELLED"

    cohort_of = (
        select(Order.customer_id.label("customer_id"), func.min(order_month).label("cohort"))
        .where(counted)
        .group_by(Order.customer_id)
        .subquery()
    )
    month_column = order_month.label("month")
    rows = db.execute(
        select(cohort_of.c.cohort, month_column, func.count(distinct(Order.customer_id)), func.sum(Order.total_amount))
        .join(cohort_of, cohort_of.c.customer_id == Order.customer_id)
        .where(
            counted,
            and_(cohort_of.c.cohort >= first, cohort_of.c.cohort <= last),
            order_month <= last,
        )
        .group_by(cohort_of.c.cohort, month_column)
    ).all()

    activity: dict[date, dict[int, tuple[int, Decimal]]] = {}
    for cohort, month, customers, value in rows:
        cohort_month, active_month = cohort.date(), month.date()
        activity.setdefault(cohort_month, {})[_months_between(cohort_month, active_month)] = (customers, Decimal(value))

    cohorts = []
    reached: dict[int, list[int]] = {}  # offset -> [active, size] over cohorts that reached it
    for index in range(months):
        cohort_month = _add_months(first, index)
        offsets = activity.get(cohort_month, {})
        size = offsets.get(0, (0, Decimal(0)))[0]
        cells = []
        for offset in range(_months_between(cohort_month, last) + 1):
            active, value = offsets.get(offset, (0, Decimal(0)))
            cells.append(
                {
                    "offset": offset,
                    "month": _add_months(cohort_month, offset).strftime("%Y-%m"),
                    "customers": active,
                    "retention_percent": round(active * 100 / size, 1) if size else None,
                    "order_value": money_out(value),
                }
            )
            if size:
                totals = reached.setdefault(offset, [0, 0])
                totals[0] += active
                totals[1] += size
        cohorts.append({"cohort": cohort_month.strftime("%Y-%m"), "customers": size, "months": cells})

    average = [
        {"offset": offset, "retention_percent": round(active * 100 / size, 1), "cohorts_customers": size}
        for offset, (active, size) in sorted(reached.items())
    ]
    return {
        "month_from": first.strftime("%Y-%m"),
        "month_to": last.strftime("%Y-%m"),
        "new_customers": sum(c["customers"] for c in cohorts),
        "cohorts": cohorts,
        "average": average,
    }
