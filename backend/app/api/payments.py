"""Payments recorded against orders.

Payments are part of an order, so they follow the order access rules: every
role can read, ADMIN, MANAGER and SALES can record and update, and only ADMIN
can delete. Business rules live in app/services/payments.py.
"""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.listing import PageParams, list_or_page, page_params
from app.core.permissions import require_role
from app.db.errors import commit_or_409, is_foreign_key_violation, money_out
from app.db.session import get_db
from app.models.sales import PAYMENT_METHODS, PAYMENT_STATUSES, Order, Payment
from app.schemas.common import APIResponse
from app.schemas.payment import PaymentCreate, PaymentUpdate
from app.services import payments as rules

router = APIRouter(prefix="/payments", tags=["Payments"])

NOT_FOUND = "Payment not found"
ORDER_NOT_FOUND = "Order not found"
DUPLICATE = "Payment reference already exists"

READ_ROLES = ("ADMIN", "MANAGER", "SALES", "ANALYST")
WRITE_ROLES = ("ADMIN", "MANAGER", "SALES")


def serialize_payment(payment: Payment) -> dict:
    return {
        "id": str(payment.id),
        "order_id": str(payment.order_id),
        "order_number": payment.order.order_number,
        "payment_reference": payment.payment_reference,
        "payment_method": payment.payment_method,
        "payment_status": payment.payment_status,
        "amount": money_out(payment.amount),
        "transaction_date": payment.transaction_date.isoformat(),
    }


def _load(db: Session, payment_id: uuid.UUID) -> Payment:
    payment = db.scalar(select(Payment).options(selectinload(Payment.order)).where(Payment.id == payment_id))
    if payment is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return payment


def _lock_order(db: Session, order_id: uuid.UUID) -> Order:
    """Load the order with a row lock so concurrent payments cannot overpay it."""
    order = db.scalar(
        select(Order).options(selectinload(Order.payments)).where(Order.id == order_id).with_for_update()
    )
    if order is None:
        raise HTTPException(status_code=404, detail=ORDER_NOT_FOUND)
    return order


def _check_reference(db: Session, reference: str, exclude_id: uuid.UUID | None = None) -> None:
    statement = select(Payment.id).where(Payment.payment_reference == reference)
    if exclude_id is not None:
        statement = statement.where(Payment.id != exclude_id)
    if db.scalar(statement) is not None:
        raise HTTPException(status_code=409, detail=DUPLICATE)


@router.post("", response_model=APIResponse, status_code=201)
def create_payment(
    payment: PaymentCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    order = _lock_order(db, payment.order_id)
    rules.check_order_accepts_payments(order)
    rules.check_capacity(order, payment.amount, payment.payment_status)
    reference = payment.payment_reference or rules.new_reference()
    _check_reference(db, reference)

    new_payment = Payment(
        order_id=order.id,
        payment_reference=reference,
        payment_method=payment.payment_method,
        payment_status=payment.payment_status,
        amount=payment.amount,
        transaction_date=rules.resolve_transaction_date(payment.transaction_date),
    )
    db.add(new_payment)
    commit_or_409(db, unique_detail=DUPLICATE, foreign_key_detail=ORDER_NOT_FOUND)
    return APIResponse(message="Payment recorded successfully", data=serialize_payment(_load(db, new_payment.id)))


@router.get("", response_model=APIResponse)
def get_payments(
    order_id: uuid.UUID | None = Query(default=None, description="Only payments for this order"),
    payment_status: Literal[PAYMENT_STATUSES] | None = Query(default=None),
    payment_method: Literal[PAYMENT_METHODS] | None = Query(default=None),
    page: PageParams = Depends(page_params),
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    statement = select(Payment).options(selectinload(Payment.order))
    if order_id is not None:
        statement = statement.where(Payment.order_id == order_id)
    if payment_status is not None:
        statement = statement.where(Payment.payment_status == payment_status)
    if payment_method is not None:
        statement = statement.where(Payment.payment_method == payment_method)
    statement = statement.order_by(Payment.transaction_date.desc(), Payment.payment_reference)
    return APIResponse(
        message="Payments retrieved successfully",
        data=list_or_page(db, statement, page, serialize_payment),
    )


@router.get("/{payment_id}", response_model=APIResponse)
def get_payment(
    payment_id: uuid.UUID,
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    return APIResponse(message="Payment retrieved successfully", data=serialize_payment(_load(db, payment_id)))


@router.put("/{payment_id}", response_model=APIResponse)
def update_payment(
    payment_id: uuid.UUID,
    payment: PaymentUpdate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    existing = _load(db, payment_id)
    order = _lock_order(db, existing.order_id)

    reference = payment.payment_reference or existing.payment_reference
    transaction_date = (
        rules.resolve_transaction_date(payment.transaction_date)
        if payment.transaction_date is not None
        else existing.transaction_date
    )
    changed = {
        field
        for field, old, new in (
            ("payment_method", existing.payment_method, payment.payment_method),
            ("amount", existing.amount, payment.amount),
            ("payment_reference", existing.payment_reference, reference),
            ("transaction_date", existing.transaction_date, transaction_date),
        )
        if old != new
    }
    rules.check_transition(existing, payment.payment_status, changed)
    if payment.payment_status != existing.payment_status or "amount" in changed:
        rules.check_capacity(order, payment.amount, payment.payment_status, exclude_id=existing.id)
    _check_reference(db, reference, exclude_id=existing.id)

    existing.payment_method = payment.payment_method
    existing.payment_status = payment.payment_status
    existing.amount = payment.amount
    existing.payment_reference = reference
    existing.transaction_date = transaction_date
    commit_or_409(db, unique_detail=DUPLICATE)
    return APIResponse(message="Payment updated successfully", data=serialize_payment(_load(db, payment_id)))


@router.delete("/{payment_id}", response_model=APIResponse)
def delete_payment(
    payment_id: uuid.UUID,
    current_user: dict = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    payment = _load(db, payment_id)
    rules.check_deletable(payment)
    deleted = serialize_payment(payment)

    db.delete(payment)
    try:
        db.commit()
    except IntegrityError as exc:  # pragma: no cover - nothing references payments
        db.rollback()
        if is_foreign_key_violation(exc):
            raise HTTPException(status_code=409, detail="Payment is referenced and cannot be deleted")
        raise
    return APIResponse(message="Payment deleted successfully", data=deleted)
