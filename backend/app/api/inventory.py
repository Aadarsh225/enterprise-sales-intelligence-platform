"""Stock levels, stock movements (the inventory ledger) and reorder levels.

Inventory belongs to the product catalogue, so it follows the product access
rules: every role can read, ADMIN and MANAGER can record movements and set
reorder levels. Business rules live in app/services/inventory.py.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.permissions import require_role
from app.core.security import parse_user_id
from app.db.session import get_db
from app.models.identity import User
from app.models.inventory import DEFAULT_LOCATION_CODE, Inventory, InventoryTransaction
from app.models.products import Product
from app.schemas.common import APIResponse
from app.schemas.inventory import ReorderLevelUpdate, StockMovementCreate
from app.services import inventory as rules

router = APIRouter(prefix="/inventory", tags=["Inventory"])

PRODUCT_NOT_FOUND = "Product not found"
READ_ROLES = ("ADMIN", "MANAGER", "SALES", "ANALYST")
WRITE_ROLES = ("ADMIN", "MANAGER")
# Sign applied to the quantity a user enters for each movement type.
DIRECTION = {"PURCHASE": 1, "RETURN": 1, "DAMAGE": -1, "ADJUSTMENT": 1}


def _stock_of(product: Product) -> Inventory | None:
    return next((row for row in product.inventory if row.location_code == DEFAULT_LOCATION_CODE), None)


def serialize_stock(product: Product) -> dict:
    stock = _stock_of(product) or Inventory(quantity_on_hand=0, quantity_reserved=0, reorder_level=0)
    return {
        "product_id": str(product.id),
        "product_code": product.product_code,
        "product_name": product.name,
        "is_active": product.is_active,
        "quantity_on_hand": stock.quantity_on_hand,
        "quantity_reserved": stock.quantity_reserved,
        "quantity_available": rules.available(stock),
        "reorder_level": stock.reorder_level,
        "low_stock": rules.is_low_stock(stock),
        "updated_at": stock.updated_at.isoformat() if stock.updated_at else None,
    }


def serialize_movement(entry: InventoryTransaction, product_code: str, user: User | None) -> dict:
    return {
        "id": str(entry.id),
        "product_id": str(entry.product_id),
        "product_code": product_code,
        "transaction_type": entry.transaction_type,
        "quantity": entry.quantity,
        "reference_type": entry.reference_type,
        "reference_id": str(entry.reference_id) if entry.reference_id else None,
        "notes": entry.notes,
        "created_by": str(entry.created_by) if entry.created_by else None,
        "created_by_name": f"{user.first_name} {user.last_name}".strip() if user else None,
        "created_at": entry.created_at.isoformat() if entry.created_at else None,
    }


def _load_product(db: Session, product_id: uuid.UUID) -> Product:
    product = db.scalar(select(Product).options(selectinload(Product.inventory)).where(Product.id == product_id))
    if product is None:
        raise HTTPException(status_code=404, detail=PRODUCT_NOT_FOUND)
    return product


@router.get("/movements", response_model=APIResponse)
def get_movements(
    product_id: uuid.UUID | None = Query(default=None),
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    """The inventory ledger, newest first; optionally for one product."""
    statement = (
        select(InventoryTransaction, Product.product_code, User)
        .join(Product, Product.id == InventoryTransaction.product_id)
        .outerjoin(User, User.id == InventoryTransaction.created_by)
        .order_by(InventoryTransaction.created_at.desc(), InventoryTransaction.id)
    )
    if product_id is not None:
        statement = statement.where(InventoryTransaction.product_id == product_id)
    rows = db.execute(statement).all()
    return APIResponse(
        message="Stock movements retrieved successfully",
        data=[serialize_movement(entry, code, user) for entry, code, user in rows],
    )


@router.post("/movements", response_model=APIResponse, status_code=201)
def create_movement(
    movement: StockMovementCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    """Stock in (PURCHASE, RETURN), stock out (DAMAGE) or a signed ADJUSTMENT."""
    product = _load_product(db, movement.product_id)
    stock = rules.lock_stock(db, [product.id])[product.id]
    entry = rules.apply_movement(
        db,
        stock,
        movement.transaction_type,
        DIRECTION[movement.transaction_type] * movement.quantity,
        user_id=parse_user_id(current_user["sub"]),
        notes=movement.notes,
    )
    db.commit()
    db.refresh(product)
    user = db.get(User, entry.created_by) if entry.created_by else None
    return APIResponse(
        message="Stock movement recorded successfully",
        data={"movement": serialize_movement(entry, product.product_code, user), "stock": serialize_stock(product)},
    )


@router.get("", response_model=APIResponse)
def get_stock_levels(
    low_stock: bool | None = Query(default=None, description="true: only products at or below their reorder level"),
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    products = db.scalars(select(Product).options(selectinload(Product.inventory)).order_by(Product.product_code))
    levels = [serialize_stock(p) for p in products]
    if low_stock is not None:
        levels = [level for level in levels if level["low_stock"] is low_stock]
    return APIResponse(message="Stock levels retrieved successfully", data=levels)


@router.get("/{product_id}", response_model=APIResponse)
def get_stock_level(
    product_id: uuid.UUID,
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    return APIResponse(message="Stock level retrieved successfully", data=serialize_stock(_load_product(db, product_id)))


@router.put("/{product_id}/reorder-level", response_model=APIResponse)
def update_reorder_level(
    product_id: uuid.UUID,
    body: ReorderLevelUpdate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    product = _load_product(db, product_id)
    stock = rules.lock_stock(db, [product.id])[product.id]
    stock.reorder_level = body.reorder_level
    db.commit()
    db.refresh(product)
    return APIResponse(message="Reorder level updated successfully", data=serialize_stock(product))
