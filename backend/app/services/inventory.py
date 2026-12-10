"""Inventory business rules shared by the inventory, product and order APIs.

Stock lives in one `inventory` row per product at the MAIN location. Every
change made through these helpers also writes an `inventory_transactions` row:
its signed quantity is positive for stock in and negative for stock out, so the
ledger of a product sums to the movements applied to it.

Rows are locked (SELECT ... FOR UPDATE) in product-id order before they are
changed, so concurrent orders cannot sell the same units twice or deadlock.
"""
import uuid
from collections.abc import Iterable, Mapping

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventory import DEFAULT_LOCATION_CODE, Inventory, InventoryTransaction
from app.models.products import Product

# Types a user may record directly. SALE and order RETURNs come from orders;
# TRANSFER needs more than one location, which the API does not expose yet.
MANUAL_TYPES = ("PURCHASE", "RETURN", "ADJUSTMENT", "DAMAGE")
# Direction of each manual type; ADJUSTMENT takes the sign the user gives.
STOCK_IN = ("PURCHASE", "RETURN")
STOCK_OUT = ("DAMAGE",)

ORDER_REFERENCE = "ORDER"
# Stock is stored as INTEGER.
MAX_QUANTITY = 2_147_483_647


def available(stock: Inventory) -> int:
    return stock.quantity_on_hand - stock.quantity_reserved


def is_low_stock(stock: Inventory) -> bool:
    """At or below the reorder level. A reorder level of 0 means "not tracked"."""
    return stock.reorder_level > 0 and available(stock) <= stock.reorder_level


def lock_stock(db: Session, product_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Inventory]:
    """Lock and return the MAIN stock rows of these products, creating missing ones."""
    ids = sorted(set(product_ids))
    if not ids:
        return {}
    rows = {
        row.product_id: row
        for row in db.scalars(
            select(Inventory)
            .where(Inventory.product_id.in_(ids), Inventory.location_code == DEFAULT_LOCATION_CODE)
            .order_by(Inventory.product_id)
            .with_for_update()
            # Read the locked values even if the rows were loaded earlier in this session.
            .execution_options(populate_existing=True)
        )
    }
    for product_id in ids:
        if product_id not in rows:
            row = Inventory(product_id=product_id, location_code=DEFAULT_LOCATION_CODE, quantity_on_hand=0)
            db.add(row)
            rows[product_id] = row
    db.flush()
    return rows


def _product_label(db: Session, product_id: uuid.UUID) -> str:
    code = db.scalar(select(Product.product_code).where(Product.id == product_id))
    return code or str(product_id)


def apply_movement(
    db: Session,
    stock: Inventory,
    transaction_type: str,
    quantity: int,
    *,
    user_id: uuid.UUID | None,
    notes: str | None = None,
    reference_type: str | None = None,
    reference_id: uuid.UUID | None = None,
) -> InventoryTransaction:
    """Change a locked stock row by a signed quantity and record it in the ledger."""
    if quantity == 0:
        raise ValueError("A stock movement needs a non-zero quantity")
    if quantity < 0 and available(stock) + quantity < 0:
        raise HTTPException(
            status_code=409,
            detail=f"Insufficient stock for {_product_label(db, stock.product_id)}: "
            f"{available(stock)} available, {-quantity} requested",
        )
    if stock.quantity_on_hand + quantity > MAX_QUANTITY:
        raise HTTPException(status_code=422, detail="Stock on hand cannot exceed 2147483647 units")
    stock.quantity_on_hand += quantity
    entry = InventoryTransaction(
        product_id=stock.product_id,
        transaction_type=transaction_type,
        quantity=quantity,
        reference_type=reference_type,
        reference_id=reference_id,
        notes=notes,
        created_by=user_id,
    )
    db.add(entry)
    return entry


def quantities(items) -> dict[uuid.UUID, int]:
    """Total quantity per product for order lines (a product may appear twice)."""
    totals: dict[uuid.UUID, int] = {}
    for item in items:
        totals[item.product_id] = totals.get(item.product_id, 0) + item.quantity
    return totals


def apply_order_change(
    db: Session,
    order_id: uuid.UUID,
    order_number: str,
    before: Mapping[uuid.UUID, int],
    after: Mapping[uuid.UUID, int],
    *,
    user_id: uuid.UUID | None,
) -> None:
    """Move stock by the difference between an order's old and new quantities.

    More units than before are a SALE (stock out, checked against what is
    available); fewer are a RETURN (stock back in). Unchanged products are untouched.
    """
    deltas = {pid: after.get(pid, 0) - before.get(pid, 0) for pid in set(before) | set(after)}
    deltas = {pid: delta for pid, delta in deltas.items() if delta != 0}
    stock = lock_stock(db, deltas)
    # Returns first, then sales, in a stable order so error messages are deterministic.
    for product_id in sorted(deltas, key=lambda pid: (deltas[pid] > 0, str(pid))):
        delta = deltas[product_id]
        apply_movement(
            db,
            stock[product_id],
            "SALE" if delta > 0 else "RETURN",
            -delta,
            user_id=user_id,
            notes=f"Order {order_number}",
            reference_type=ORDER_REFERENCE,
            reference_id=order_id,
        )


def set_quantity(db: Session, product_id: uuid.UUID, quantity: int, *, user_id: uuid.UUID | None, notes: str) -> None:
    """Set the on-hand quantity (product form), recording the change as an ADJUSTMENT."""
    stock = lock_stock(db, [product_id])[product_id]
    delta = quantity - stock.quantity_on_hand
    if delta:
        apply_movement(db, stock, "ADJUSTMENT", delta, user_id=user_id, notes=notes)