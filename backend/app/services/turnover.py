"""Inventory turnover (Day 31), computed from the stock ledger.

Every stock change writes an `inventory_transactions` row with a signed
quantity (app/services/inventory.py), so stock at any past moment is today's
stock minus the movements since then.

For each product over the period (whole UTC days):
- **Opening / closing stock**: units on hand when the period starts / ends.
- **Units sold**: net units that left through orders, i.e. order SALEs minus
  order RETURNs (edits and cancellations) recorded in the period.
- **Average stock**: (opening + closing) / 2.
- **Turnover**: units sold ÷ average stock. This is None when the average is 0,
  where there is nothing to turn over.
- **Days of inventory**: days in the period ÷ turnover, i.e. how long the
  average stock lasts at this rate. This is None when nothing was sold.
- **Value figures** use the product's *current* cost price, because past cost
  prices are not stored.

Products with no stock and no sales in the period are left out.
"""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.db.errors import money_out
from app.models.inventory import Inventory, InventoryTransaction
from app.models.products import Product
from app.services.analytics import CENT, _bounds, period_info, resolve_period, today_utc
from app.services.inventory import ORDER_REFERENCE

DEFAULT_DAYS = 90
SORTS = ("fastest", "slowest")


def resolve(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    end = date_to or today_utc()
    return resolve_period(date_from or end - timedelta(days=DEFAULT_DAYS - 1), end)


def _ratio(numerator: Decimal, denominator: Decimal) -> float | None:
    return round(float(numerator / denominator), 2) if denominator else None


def _days(days: Decimal, average: Decimal, sold: Decimal) -> float | None:
    """Days the average stock lasts at the period's rate of sale."""
    return round(float(days * average / sold), 1) if sold > 0 and average > 0 else None


def inventory_turnover(db: Session, start: date, end: date, sort: str = "fastest") -> dict:
    low, high = _bounds(start, end)
    tx = InventoryTransaction
    since_start = func.coalesce(func.sum(case((tx.created_at >= low, tx.quantity), else_=0)), 0)
    since_end = func.coalesce(func.sum(case((tx.created_at >= high, tx.quantity), else_=0)), 0)
    sold = -func.coalesce(
        func.sum(
            case(
                (
                    and_(
                        tx.transaction_type.in_(("SALE", "RETURN")),
                        tx.reference_type == ORDER_REFERENCE,
                        tx.created_at >= low,
                        tx.created_at < high,
                    ),
                    tx.quantity,
                ),
                else_=0,
            )
        ),
        0,
    )
    ledger = (
        select(tx.product_id, since_start.label("since_start"), since_end.label("since_end"), sold.label("sold"))
        .where(tx.created_at >= low)
        .group_by(tx.product_id)
        .subquery()
    )
    stock = (
        select(Inventory.product_id, func.sum(Inventory.quantity_on_hand).label("on_hand"))
        .group_by(Inventory.product_id)
        .subquery()
    )
    rows = db.execute(
        select(
            Product.id,
            Product.product_code,
            Product.name,
            Product.cost_price,
            Product.is_active,
            func.coalesce(stock.c.on_hand, 0),
            func.coalesce(ledger.c.since_start, 0),
            func.coalesce(ledger.c.since_end, 0),
            func.coalesce(ledger.c.sold, 0),
        )
        .outerjoin(stock, stock.c.product_id == Product.id)
        .outerjoin(ledger, ledger.c.product_id == Product.id)
    ).all()

    days = Decimal((end - start).days + 1)
    products = []
    total_sold_value = total_average_value = Decimal(0)
    total_units = 0
    for product_id, code, name, cost, active, on_hand, since_start_qty, since_end_qty, units in rows:
        opening = max(0, int(on_hand) - int(since_start_qty))
        closing = max(0, int(on_hand) - int(since_end_qty))
        units = int(units)
        average = Decimal(opening + closing) / 2
        if average == 0 and units == 0:
            continue
        turnover = _ratio(Decimal(units), average)
        cost = Decimal(cost)
        total_units += units
        total_sold_value += units * cost
        total_average_value += average * cost
        products.append(
            {
                "product_id": str(product_id),
                "product_code": code,
                "name": name,
                "is_active": active,
                "opening_stock": opening,
                "closing_stock": closing,
                "average_stock": float(average),
                "units_sold": units,
                "turnover": turnover,
                "days_of_inventory": _days(days, average, Decimal(units)),
                "cost_of_units_sold": money_out(units * cost),
            }
        )

    def order(row):
        # Products without a turnover (nothing in stock) sort last either way.
        missing = row["turnover"] is None
        value = row["turnover"] or 0
        return (missing, -value if sort == "fastest" else value, row["product_code"])

    products.sort(key=order)
    overall = _ratio(total_sold_value, total_average_value)
    return {
        "period": period_info(start, end),
        "summary": {
            "products": len(products),
            "units_sold": total_units,
            "cost_of_units_sold": money_out(total_sold_value),
            "average_stock_value": money_out(total_average_value.quantize(CENT)),
            "turnover": overall,
            "days_of_inventory": _days(days, total_average_value, total_sold_value),
            "not_selling": sum(1 for p in products if p["units_sold"] <= 0),
        },
        "products": products,
    }
