
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.listing import PageParams, list_or_page, matches, page_params, search_query
from app.core.permissions import require_role
from app.core.security import parse_user_id
from app.db.errors import commit_or_409, is_foreign_key_violation, money_out
from app.db.session import get_db
from app.models.inventory import DEFAULT_LOCATION_CODE, Inventory, InventoryTransaction
from app.models.products import Category, Product, Supplier
from app.schemas.common import APIResponse
from app.schemas.product import ProductCreate
from app.services.inventory import set_quantity

router = APIRouter(prefix="/products", tags=["Products"])

DUPLICATE = "Product code or SKU already exists"
NOT_FOUND = "Product not found"
IN_USE = "Product is used in existing orders and cannot be deleted"


def _stock_record(product: Product) -> Inventory | None:
    return next(
        (row for row in product.inventory if row.location_code == DEFAULT_LOCATION_CODE),
        None,
    )


def serialize_product(product: Product) -> dict:
    stock = _stock_record(product)
    return {
        "id": str(product.id),
        "product_code": product.product_code,
        "name": product.name,
        "description": product.description,
        "category_id": str(product.category_id) if product.category_id else None,
        "supplier_id": str(product.supplier_id) if product.supplier_id else None,
        "sku": product.sku,
        "unit_price": money_out(product.unit_price),
        "cost_price": money_out(product.cost_price),
        "quantity_on_hand": stock.quantity_on_hand if stock else 0,
        "is_active": product.is_active,
    }


def _load(db: Session, product_id: uuid.UUID) -> Product:
    product = db.scalar(
        select(Product)
        .options(selectinload(Product.inventory))
        .where(Product.id == product_id)
    )
    if product is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return product


def _exists(db: Session, condition, exclude_id: uuid.UUID | None) -> bool:
    statement = select(Product.id).where(condition)
    if exclude_id is not None:
        statement = statement.where(Product.id != exclude_id)
    return db.scalar(statement) is not None


def _check_unique(db: Session, data: ProductCreate, exclude_id: uuid.UUID | None = None) -> None:
    if _exists(db, Product.product_code == data.product_code, exclude_id):
        raise HTTPException(status_code=409, detail="Product code already exists")
    if data.sku is not None and _exists(db, Product.sku == data.sku, exclude_id):
        raise HTTPException(status_code=409, detail="SKU already exists")


def _check_references(db: Session, data: ProductCreate) -> None:
    if data.category_id is not None and db.get(Category, data.category_id) is None:
        raise HTTPException(status_code=404, detail="Category not found")
    if data.supplier_id is not None and db.get(Supplier, data.supplier_id) is None:
        raise HTTPException(status_code=404, detail="Supplier not found")


def _apply(product: Product, data: ProductCreate) -> None:
    """Copy the product fields; quantity_on_hand goes through the inventory ledger."""
    for field, value in data.model_dump(exclude={"quantity_on_hand"}).items():
        setattr(product, field, value)


@router.post("", response_model=APIResponse, status_code=201)
def create_product(
    product: ProductCreate,
    current_user: dict = Depends(require_role("ADMIN", "MANAGER")),
    db: Session = Depends(get_db),
):
    _check_unique(db, product)
    _check_references(db, product)

    new_product = Product(id=uuid.uuid4(), inventory=[])
    _apply(new_product, product)
    new_product.inventory.append(Inventory(location_code=DEFAULT_LOCATION_CODE, quantity_on_hand=product.quantity_on_hand))
    db.add(new_product)
    if product.quantity_on_hand:
        db.add(
            InventoryTransaction(
                product=new_product,
                transaction_type="ADJUSTMENT",
                quantity=product.quantity_on_hand,
                notes="Opening stock",
                created_by=parse_user_id(current_user["sub"]),
            )
        )
    # Product, stock record and opening ledger entry are written in one transaction.
    commit_or_409(db, unique_detail=DUPLICATE)

    return APIResponse(message="Product created successfully", data=serialize_product(new_product))


@router.get("", response_model=APIResponse)
def get_products(
    search: str | None = Depends(search_query),
    category_id: uuid.UUID | None = Query(default=None),
    supplier_id: uuid.UUID | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    page: PageParams = Depends(page_params),
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES", "ANALYST")
    ),
    db: Session = Depends(get_db),
):
    statement = (
        select(Product)
        .options(selectinload(Product.inventory))
        .order_by(Product.created_at, Product.product_code)
    )
    if search is not None:
        statement = statement.where(matches(search, (Product.product_code, Product.name, Product.sku)))
    if category_id is not None:
        statement = statement.where(Product.category_id == category_id)
    if supplier_id is not None:
        statement = statement.where(Product.supplier_id == supplier_id)
    if is_active is not None:
        statement = statement.where(Product.is_active.is_(is_active))
    return APIResponse(
        message="Products retrieved successfully",
        data=list_or_page(db, statement, page, serialize_product),
    )


@router.get("/{product_id}", response_model=APIResponse)
def get_product(
    product_id: uuid.UUID,
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES", "ANALYST")
    ),
    db: Session = Depends(get_db),
):
    return APIResponse(message="Product retrieved successfully", data=serialize_product(_load(db, product_id)))


@router.put("/{product_id}", response_model=APIResponse)
def update_product(
    product_id: uuid.UUID,
    product: ProductCreate,
    current_user: dict = Depends(require_role("ADMIN", "MANAGER")),
    db: Session = Depends(get_db),
):
    existing = _load(db, product_id)
    _check_unique(db, product, exclude_id=product_id)
    _check_references(db, product)

    # Lock and adjust stock before changing fields, so the lock's query has nothing to flush.
    set_quantity(db, existing.id, product.quantity_on_hand, user_id=parse_user_id(current_user["sub"]), notes="Set from the product form")
    _apply(existing, product)
    commit_or_409(db, unique_detail=DUPLICATE)

    return APIResponse(message="Product updated successfully", data=serialize_product(existing))


@router.delete("/{product_id}", response_model=APIResponse)
def delete_product(
    product_id: uuid.UUID,
    current_user: dict = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    product = _load(db, product_id)
    deleted = serialize_product(product)

    # Its stock ledger goes with it. If the product is on an order, the commit
    # below fails and the rollback keeps both the product and its ledger.
    db.execute(delete(InventoryTransaction).where(InventoryTransaction.product_id == product.id))
    db.delete(product)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_foreign_key_violation(exc):
            # Order items reference this product; sales history must be kept.
            raise HTTPException(status_code=409, detail=IN_USE)
        raise

    return APIResponse(message="Product deleted successfully", data=deleted)
