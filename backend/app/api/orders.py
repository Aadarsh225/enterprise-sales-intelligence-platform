
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.listing import PageParams, list_or_page, matches, page_params, search_query
from app.core.permissions import get_user_role_names, require_role
from app.core.security import parse_user_id
from app.db.errors import is_foreign_key_violation, money_out, to_money
from app.db.session import get_db
from app.models.customers import Customer
from app.models.organization import Employee
from app.models.products import Product
from app.models.sales import ORDER_STATUSES, Order, OrderItem, order_number_seq
from app.schemas.common import APIResponse
from app.schemas.order import OrderCreate
from app.services.inventory import apply_order_change, quantities
from app.services.payments import committed_amount, payment_summary

router = APIRouter(prefix="/orders", tags=["Orders"])

NOT_FOUND = "Order not found"
HAS_PAYMENTS = "Order has payments and cannot be deleted"
# Largest value a NUMERIC(12,2) column can hold.
MAX_AMOUNT = Decimal("9999999999.99")
GONE = "Order references a customer or product that no longer exists"
# Roles that may agree a price other than the catalogue price.
PRICE_OVERRIDE_ROLES = frozenset({"ADMIN", "MANAGER"})


def serialize_order(order: Order) -> dict:
    return {
        "id": str(order.id),
        "customer_id": str(order.customer_id),
        "order_number": order.order_number,
        "status": order.order_status,
        "items": [
            {
                "id": str(item.id),
                "product_id": str(item.product_id),
                "quantity": item.quantity,
                "unit_price": money_out(item.unit_price),
                "subtotal": money_out(item.line_total),
            }
            for item in order.items
        ],
        "total_amount": money_out(order.total_amount),
        "shipping_address": order.shipping_address,
        "billing_address": order.billing_address,
        "notes": order.notes,
        "order_date": order.order_date.isoformat() if order.order_date else None,
        # Added Day 16 (additive).
        "salesperson_id": str(order.salesperson_id) if order.salesperson_id else None,
        # Payment summary (added Day 14); payments must be loaded.
        **{key: (value if key == "payment_status" else money_out(value)) for key, value in payment_summary(order).items()},
    }


def _load(db: Session, order_id: uuid.UUID) -> Order:
    order = db.scalar(
        select(Order).options(selectinload(Order.items), selectinload(Order.payments)).where(Order.id == order_id)
    )
    if order is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return order


def _validate_references(db: Session, data: OrderCreate) -> None:
    if db.get(Customer, data.customer_id) is None:
        raise HTTPException(status_code=404, detail="Customer not found")

    requested = {item.product_id for item in data.items}
    found = set(db.scalars(select(Product.id).where(Product.id.in_(requested))))
    missing = sorted(str(product_id) for product_id in requested - found)
    if missing:
        raise HTTPException(status_code=404, detail=f"Product not found: {', '.join(missing)}")


def _validate_salesperson(db: Session, salesperson_id: uuid.UUID | None, current: uuid.UUID | None = None) -> None:
    """A newly assigned salesperson must exist and be active; keeping the current one is always allowed."""
    if salesperson_id is None or salesperson_id == current:
        return
    employee = db.get(Employee, salesperson_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Salesperson not found")
    if not employee.is_active:
        raise HTTPException(status_code=422, detail="Salesperson is inactive")


def _check_prices(db: Session, data: OrderCreate, current_user: dict, existing: Order | None = None) -> None:
    """Enforce the pricing rule on the server.

    ADMIN and MANAGER may agree any price. Other roles (SALES) must use the
    product's current catalogue price; when updating an order they may also
    keep the price already stored on that order for the same product, so a
    later catalogue change does not block unrelated edits.
    """
    if get_user_role_names(db, parse_user_id(current_user["sub"])) & PRICE_OVERRIDE_ROLES:
        return
    products = {
        product.id: product
        for product in db.scalars(select(Product).where(Product.id.in_({item.product_id for item in data.items})))
    }
    kept: dict[uuid.UUID, set[Decimal]] = {}
    for line in existing.items if existing is not None else []:
        kept.setdefault(line.product_id, set()).add(to_money(line.unit_price))
    for item in data.items:
        product = products[item.product_id]
        allowed = {to_money(product.unit_price)} | kept.get(item.product_id, set())
        if to_money(item.unit_price) not in allowed:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Unit price for {product.product_code} must be the catalogue price "
                    f"{to_money(product.unit_price)}; only a manager or administrator can agree a different price"
                ),
            )


def _build_items(data: OrderCreate) -> tuple[list[OrderItem], Decimal]:
    """Create the order lines and the order total, using exact decimal maths."""
    items = []
    total = Decimal("0")
    for position, item in enumerate(data.items, start=1):
        line_total = to_money(item.quantity * item.unit_price)
        total += line_total
        items.append(
            OrderItem(
                position=position,
                product_id=item.product_id,
                quantity=item.quantity,
                unit_price=item.unit_price,
                discount_amount=Decimal("0"),
                line_total=line_total,
            )
        )

    total = to_money(total)
    if max([total] + [i.line_total for i in items]) > MAX_AMOUNT:
        raise HTTPException(status_code=422, detail="Order amount exceeds the maximum supported value")
    return items, total


def _apply_totals(order: Order, total: Decimal) -> None:
    order.subtotal = total
    order.discount_amount = Decimal("0")
    order.tax_amount = Decimal("0")
    order.total_amount = total


@router.post("", response_model=APIResponse, status_code=201)
def create_order(
    order: OrderCreate,
    current_user: dict = Depends(require_role("ADMIN", "MANAGER", "SALES")),
    db: Session = Depends(get_db),
):
    _validate_references(db, order)
    _validate_salesperson(db, order.salesperson_id)
    _check_prices(db, order, current_user)
    items, total = _build_items(order)

    sequence_number = db.execute(order_number_seq.next_value()).scalar_one()
    new_order = Order(
        id=uuid.uuid4(),
        order_number=f"ORD-{sequence_number:05d}",
        customer_id=order.customer_id,
        order_status="PENDING",
        shipping_address=order.shipping_address,
        billing_address=order.billing_address,
        notes=order.notes,
        salesperson_id=order.salesperson_id,
        items=items,
        payments=[],
    )
    _apply_totals(new_order, total)
    db.add(new_order)

    # The order, its items and the stock it takes are written in a single
    # transaction: either everything is stored or nothing is.
    try:
        apply_order_change(
            db, new_order.id, new_order.order_number, {}, quantities(order.items), user_id=parse_user_id(current_user["sub"])
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_foreign_key_violation(exc):
            # A customer or product was deleted after it was validated.
            raise HTTPException(status_code=409, detail=GONE)
        raise
    except HTTPException:
        db.rollback()
        raise

    return APIResponse(
        message="Order created successfully",
        data=serialize_order(new_order),
    )


@router.get("", response_model=APIResponse)
def get_orders(
    search: str | None = Depends(search_query),
    status: Literal[ORDER_STATUSES] | None = Query(default=None),
    customer_id: uuid.UUID | None = Query(default=None),
    salesperson_id: uuid.UUID | None = Query(default=None),
    date_from: date | None = Query(default=None, description="Orders placed on or after this day (UTC)"),
    date_to: date | None = Query(default=None, description="Orders placed on or before this day (UTC)"),
    sort: Literal["oldest", "newest"] = Query(default="oldest"),
    page: PageParams = Depends(page_params),
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES", "ANALYST")
    ),
    db: Session = Depends(get_db),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from must not be after date_to")

    statement = select(Order).options(selectinload(Order.items), selectinload(Order.payments))
    if sort == "newest":
        statement = statement.order_by(Order.order_date.desc(), Order.order_number.desc())
    else:
        statement = statement.order_by(Order.order_date, Order.order_number)
    if search is not None:
        statement = statement.where(matches(search, (Order.order_number,)))
    if status is not None:
        statement = statement.where(Order.order_status == status)
    if customer_id is not None:
        statement = statement.where(Order.customer_id == customer_id)
    if salesperson_id is not None:
        statement = statement.where(Order.salesperson_id == salesperson_id)
    if date_from is not None:
        statement = statement.where(Order.order_date >= datetime.combine(date_from, time.min, timezone.utc))
    if date_to is not None:
        end = datetime.combine(date_to + timedelta(days=1), time.min, timezone.utc)
        statement = statement.where(Order.order_date < end)
    return APIResponse(
        message="Orders retrieved successfully",
        data=list_or_page(db, statement, page, serialize_order),
    )


@router.get("/{order_id}", response_model=APIResponse)
def get_order(
    order_id: uuid.UUID,
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES", "ANALYST")
    ),
    db: Session = Depends(get_db),
):
    return APIResponse(
        message="Order retrieved successfully",
        data=serialize_order(_load(db, order_id)),
    )


@router.put("/{order_id}", response_model=APIResponse)
def update_order(
    order_id: uuid.UUID,
    order: OrderCreate,
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES")
    ),
    db: Session = Depends(get_db),
):
    existing = _load(db, order_id)
    _validate_references(db, order)
    # Older clients do not send salesperson_id: leaving it out keeps the current one.
    salesperson_given = "salesperson_id" in order.model_fields_set
    if salesperson_given:
        _validate_salesperson(db, order.salesperson_id, existing.salesperson_id)
    _check_prices(db, order, current_user, existing)
    items, total = _build_items(order)
    committed = committed_amount(existing)
    if total < committed:
        raise HTTPException(
            status_code=409,
            detail="Order total cannot be less than the amount already paid or pending",
        )

    before = quantities(existing.items)

    # order_number and status are server-managed and are preserved.
    existing.customer_id = order.customer_id
    existing.shipping_address = order.shipping_address
    existing.billing_address = order.billing_address
    existing.notes = order.notes
    if salesperson_given:
        existing.salesperson_id = order.salesperson_id
    existing.items.clear()
    # Remove the old lines before inserting the new ones, in the same transaction.
    db.flush()
    existing.items.extend(items)
    _apply_totals(existing, total)

    try:
        # Only the difference in quantities moves stock.
        apply_order_change(
            db, existing.id, existing.order_number, before, quantities(order.items), user_id=parse_user_id(current_user["sub"])
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_foreign_key_violation(exc):
            raise HTTPException(status_code=409, detail=GONE)
        raise
    except HTTPException:
        db.rollback()
        raise

    db.refresh(existing)
    return APIResponse(
        message="Order updated successfully",
        data=serialize_order(existing),
    )


@router.delete("/{order_id}", response_model=APIResponse)
def delete_order(
    order_id: uuid.UUID,
    current_user: dict = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    order = _load(db, order_id)
    if order.payments:
        # Checked explicitly: with payments loaded, SQLAlchemy would otherwise try
        # to null their order_id instead of letting the foreign key refuse.
        raise HTTPException(status_code=409, detail=HAS_PAYMENTS)
    deleted = serialize_order(order)

    # The order's stock goes back on hand, recorded as a RETURN in the ledger.
    apply_order_change(db, order.id, order.order_number, quantities(order.items), {}, user_id=parse_user_id(current_user["sub"]))
    # Order items are deleted with the order (ON DELETE CASCADE).
    db.delete(order)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_foreign_key_violation(exc):
            raise HTTPException(status_code=409, detail=HAS_PAYMENTS)
        raise

    return APIResponse(
        message="Order deleted successfully",
        data=deleted,
    )
