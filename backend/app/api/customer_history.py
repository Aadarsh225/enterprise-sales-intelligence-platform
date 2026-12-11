"""A customer's purchase history: GET /customers/{customer_id}/purchase-history.

Every figure is computed from the customer's real orders and payments; nothing
is estimated. Cancelled orders are listed but left out of the totals.
"""
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.permissions import require_role
from app.db.errors import money_out
from app.db.session import get_db
from app.models.customers import Customer
from app.models.products import Product
from app.models.sales import Order, OrderItem
from app.services.payments import payment_summary
from app.schemas.common import APIResponse

router = APIRouter(prefix="/customers/{customer_id}/purchase-history", tags=["Customers"])

READ_ROLES = ("ADMIN", "MANAGER", "SALES", "ANALYST")
TOP_PRODUCTS = 5
ZERO = Decimal("0.00")


def _order_row(order: Order) -> dict:
    summary = payment_summary(order)
    return {
        "id": str(order.id),
        "order_number": order.order_number,
        "order_date": order.order_date.isoformat() if order.order_date else None,
        "status": order.order_status,
        "item_count": sum(item.quantity for item in order.items),
        "total_amount": money_out(order.total_amount),
        "amount_paid": money_out(summary["amount_paid"]),
        "balance_due": money_out(summary["balance_due"]),
        "payment_status": summary["payment_status"],
    }


@router.get("", response_model=APIResponse)
def get_purchase_history(
    customer_id: uuid.UUID,
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    if db.get(Customer, customer_id) is None:
        raise HTTPException(status_code=404, detail="Customer not found")

    orders = list(
        db.scalars(
            select(Order)
            .options(selectinload(Order.items), selectinload(Order.payments))
            .where(Order.customer_id == customer_id)
            .order_by(Order.order_date.desc(), Order.order_number.desc())
        )
    )
    counted = [order for order in orders if order.order_status != "CANCELLED"]

    total_spent = sum((order.total_amount for order in counted), ZERO)
    summaries = [payment_summary(order) for order in counted]
    amount_paid = sum((s["amount_paid"] for s in summaries), ZERO)
    balance_due = sum((s["balance_due"] for s in summaries), ZERO)
    dates = [order.order_date for order in counted if order.order_date]

    # Products bought most (by spend, then units), from non-cancelled orders.
    bought: dict[uuid.UUID, dict] = {}
    for order in counted:
        for item in order.items:
            entry = bought.setdefault(item.product_id, {"quantity": 0, "amount": ZERO})
            entry["quantity"] += item.quantity
            entry["amount"] += item.line_total
    ranked = sorted(bought.items(), key=lambda pair: (-pair[1]["amount"], -pair[1]["quantity"], str(pair[0])))[:TOP_PRODUCTS]
    products = {
        p.id: p for p in db.scalars(select(Product).where(Product.id.in_([product_id for product_id, _ in ranked])))
    } if ranked else {}

    count = len(counted)
    return APIResponse(
        message="Purchase history retrieved successfully",
        data={
            "customer_id": str(customer_id),
            "summary": {
                "order_count": count,
                "cancelled_count": len(orders) - count,
                "total_spent": money_out(total_spent),
                "average_order_value": money_out((total_spent / count).quantize(Decimal("0.01")) if count else ZERO),
                "amount_paid": money_out(amount_paid),
                "balance_due": money_out(balance_due),
                "first_order_date": min(dates).isoformat() if dates else None,
                "last_order_date": max(dates).isoformat() if dates else None,
            },
            "top_products": [
                {
                    "product_id": str(product_id),
                    "product_code": products[product_id].product_code if product_id in products else None,
                    "name": products[product_id].name if product_id in products else None,
                    "quantity": entry["quantity"],
                    "amount": money_out(entry["amount"]),
                }
                for product_id, entry in ranked
            ],
            "orders": [_order_row(order) for order in orders],
        },
    )
