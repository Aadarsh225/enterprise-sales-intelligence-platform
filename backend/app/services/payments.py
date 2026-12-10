"""Payment business rules shared by the payment and order APIs.

Money is handled as Decimal throughout. A payment "counts" toward an order's
balance while it is PENDING or COMPLETED; only COMPLETED payments are money
actually received.
"""
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException

from app.models.sales import Order, Payment

COUNTED = ("PENDING", "COMPLETED")
# Payments in these states are financial records and are never deleted.
PERMANENT = ("COMPLETED", "REFUNDED")
# Allowed status changes. COMPLETED can only become REFUNDED; the rest are final.
TRANSITIONS = {
    "PENDING": {"PENDING", "COMPLETED", "FAILED", "CANCELLED"},
    "COMPLETED": {"COMPLETED", "REFUNDED"},
    "FAILED": {"FAILED"},
    "REFUNDED": {"REFUNDED"},
    "CANCELLED": {"CANCELLED"},
}
# Clock skew tolerated for a client-supplied transaction date.
FUTURE_TOLERANCE = timedelta(minutes=5)

ZERO = Decimal("0.00")


def _sum(payments, statuses, exclude_id: uuid.UUID | None = None) -> Decimal:
    return sum(
        (p.amount for p in payments if p.payment_status in statuses and p.id != exclude_id),
        ZERO,
    )


def payment_summary(order: Order) -> dict:
    """Amounts paid and due for an order (its payments must be loaded)."""
    paid = _sum(order.payments, ("COMPLETED",))
    pending = _sum(order.payments, ("PENDING",))
    total = order.total_amount
    if paid >= total:
        status = "PAID"
    elif paid > 0:
        status = "PARTIALLY_PAID"
    else:
        status = "UNPAID"
    return {"amount_paid": paid, "amount_pending": pending, "balance_due": max(total - paid, ZERO), "payment_status": status}


def committed_amount(order: Order, exclude_id: uuid.UUID | None = None) -> Decimal:
    """Completed plus pending payments: money received or expected."""
    return _sum(order.payments, COUNTED, exclude_id)


def check_order_accepts_payments(order: Order) -> None:
    if order.order_status == "CANCELLED":
        raise HTTPException(status_code=409, detail="Cannot record a payment for a cancelled order")


def check_capacity(order: Order, amount: Decimal, status: str, exclude_id: uuid.UUID | None = None) -> None:
    """Completed and pending payments may not exceed the order total."""
    if status not in COUNTED:
        return
    if committed_amount(order, exclude_id) + amount > order.total_amount:
        raise HTTPException(status_code=422, detail="Payment exceeds the order's outstanding balance")


def check_transition(payment: Payment, new_status: str, changed_fields: set[str]) -> None:
    current = payment.payment_status
    if new_status not in TRANSITIONS[current]:
        raise HTTPException(status_code=409, detail=f"A {current.lower()} payment cannot become {new_status.lower()}")
    if current != "PENDING" and changed_fields:
        raise HTTPException(
            status_code=409,
            detail="Only pending payments can be edited; a completed payment can only be refunded",
        )


def check_deletable(payment: Payment) -> None:
    if payment.payment_status in PERMANENT:
        raise HTTPException(
            status_code=409,
            detail="Completed or refunded payments are financial records and cannot be deleted",
        )


def resolve_transaction_date(value: datetime | None) -> datetime:
    now = datetime.now(timezone.utc)
    if value is None:
        return now
    if value > now + FUTURE_TOLERANCE:
        raise HTTPException(status_code=422, detail="Transaction date cannot be in the future")
    return value


def new_reference() -> str:
    """A unique-enough reference when the client supplies none, e.g. PAY-20261210-3F9A1C2B."""
    return f"PAY-{datetime.now(timezone.utc):%Y%m%d}-{secrets.token_hex(4).upper()}"
