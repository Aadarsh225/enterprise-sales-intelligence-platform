"""Seed 20 weeks of dated order history into the isolated E2E database.

The order API always stamps orders with the current time, so the forecasting,
churn and anomaly models would otherwise see too little history in E2E runs.
This writes test-only orders directly, dated relative to today (UTC):

- one order per day for 140 days, rotating over six HIST customers, with a
  gentle upward trend and deterministic noise;
- the sixth customer stops ordering 60 days ago (a churn candidate);
- one unusually large order 10 days ago (an anomalous day and order).

Idempotent: when the HIST customers already exist it only re-anchors the
history, shifting every HIST order by whole days so the newest is yesterday
again; the pattern above stays relative to today on any later run. Refuses to
touch any database but the E2E one (see e2e_db.py).
"""
import e2e_db  # noqa: F401  (must be first: binds the app to the E2E database)

import random
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import text

from app.db.session import SessionLocal
from app.models import Customer, Inventory, Order, OrderItem, Product
from app.models.inventory import DEFAULT_LOCATION_CODE

PREFIX = "E2E-HIST-"
DAYS = 140
SPIKE_DAY = 10
LAPSED_FROM = 60


def reanchor(db) -> int:
    """Shift HIST orders so the newest falls on yesterday (UTC); returns days shifted."""
    newest = db.execute(
        text("SELECT max((order_date AT TIME ZONE 'UTC')::date) FROM orders WHERE order_number LIKE :p"),
        {"p": f"{PREFIX}%"},
    ).scalar()
    if newest is None:
        return 0
    shift = (datetime.now(timezone.utc).date() - timedelta(days=1) - newest).days
    if shift == 0:
        return 0
    # Order numbers carry the date and are unique, so move them out of the
    # way first, then rename from the shifted dates.
    db.execute(
        text(
            "UPDATE orders SET order_date = order_date + make_interval(days => :shift), "
            "order_number = order_number || '-shift' WHERE order_number LIKE :p"
        ),
        {"shift": shift, "p": f"{PREFIX}%"},
    )
    db.execute(
        text(
            "UPDATE orders SET order_number = :prefix || to_char((order_date AT TIME ZONE 'UTC')::date, 'YYYY-MM-DD') "
            "WHERE order_number LIKE :p"
        ),
        {"prefix": PREFIX, "p": f"{PREFIX}%-shift"},
    )
    db.commit()
    return shift


def main() -> None:
    db = SessionLocal()
    try:
        if db.query(Customer).filter(Customer.customer_code.like(f"{PREFIX}%")).count():
            shift = reanchor(db)
            print(f"history already seeded (re-anchored by {shift} days)" if shift else "history already seeded")
            return
        product = Product(
            product_code=f"{PREFIX}P",
            name="History Item",
            unit_price=Decimal("1.00"),
            cost_price=Decimal("0.50"),
            inventory=[Inventory(location_code=DEFAULT_LOCATION_CODE, quantity_on_hand=0)],
        )
        customers = [Customer(customer_code=f"{PREFIX}{n}", customer_type="BUSINESS", company_name=f"History Buyer {n}") for n in range(1, 7)]
        db.add_all([product, *customers])
        db.flush()

        rng = random.Random(21)
        today = datetime.now(timezone.utc).date()
        created = 0
        for k in range(DAYS, 0, -1):
            day = today - timedelta(days=k)
            customer = customers[k % 6]
            if customer is customers[5] and k < LAPSED_FROM:
                customer = customers[k % 5]
            value = Decimal("2500.00") if k == SPIKE_DAY else Decimal(f"{80 + (DAYS - k) * 0.5 + rng.uniform(-15, 15):.2f}")
            order = Order(
                order_number=f"{PREFIX}{day.isoformat()}",
                customer_id=customer.id,
                order_status="DELIVERED",
                order_date=datetime.combine(day, time(10), timezone.utc),
                subtotal=value,
                total_amount=value,
            )
            order.items.append(OrderItem(product_id=product.id, position=1, quantity=1, unit_price=value, line_total=value))
            db.add(order)
            created += 1
        db.commit()
        print(f"seeded {created} history orders")
    finally:
        db.close()


if __name__ == "__main__":
    main()
