"""Product suppliers.

Suppliers belong to the product catalogue, so they follow the product
access rules: every role can read, ADMIN and MANAGER can create and update,
and only ADMIN can delete.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import require_role
from app.db.errors import commit_or_409, is_foreign_key_violation
from app.db.session import get_db
from app.models.products import Product, Supplier
from app.schemas.catalog import SupplierCreate
from app.schemas.common import APIResponse

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])

DUPLICATE = "Supplier code already exists"
NOT_FOUND = "Supplier not found"
IN_USE = "Supplier is assigned to products and cannot be deleted"

READ_ROLES = ("ADMIN", "MANAGER", "SALES", "ANALYST")
WRITE_ROLES = ("ADMIN", "MANAGER")


def serialize_supplier(supplier: Supplier, product_count: int = 0) -> dict:
    return {
        "id": str(supplier.id),
        "supplier_code": supplier.supplier_code,
        "name": supplier.name,
        "email": supplier.email,
        "phone": supplier.phone,
        "address": supplier.address,
        "city": supplier.city,
        "country": supplier.country,
        "is_active": supplier.is_active,
        "product_count": product_count,
    }


def _product_counts(db: Session) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(Product.supplier_id, func.count()).where(Product.supplier_id.is_not(None)).group_by(Product.supplier_id)
    )
    return {supplier_id: count for supplier_id, count in rows}


def _product_count(db: Session, supplier_id: uuid.UUID) -> int:
    return db.scalar(select(func.count()).select_from(Product).where(Product.supplier_id == supplier_id)) or 0


def _load(db: Session, supplier_id: uuid.UUID) -> Supplier:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return supplier


def _check_unique(db: Session, code: str, exclude_id: uuid.UUID | None = None) -> None:
    statement = select(Supplier.id).where(Supplier.supplier_code == code)
    if exclude_id is not None:
        statement = statement.where(Supplier.id != exclude_id)
    if db.scalar(statement) is not None:
        raise HTTPException(status_code=409, detail=DUPLICATE)


def _values(supplier: SupplierCreate) -> dict:
    data = supplier.model_dump()
    data["email"] = str(supplier.email) if supplier.email else None
    return data


@router.post("", response_model=APIResponse, status_code=201)
def create_supplier(
    supplier: SupplierCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    _check_unique(db, supplier.supplier_code)
    new_supplier = Supplier(**_values(supplier))
    db.add(new_supplier)
    commit_or_409(db, unique_detail=DUPLICATE)
    return APIResponse(message="Supplier created successfully", data=serialize_supplier(new_supplier))


@router.get("", response_model=APIResponse)
def get_suppliers(
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    counts = _product_counts(db)
    suppliers = db.scalars(select(Supplier).order_by(Supplier.supplier_code))
    return APIResponse(
        message="Suppliers retrieved successfully",
        data=[serialize_supplier(s, counts.get(s.id, 0)) for s in suppliers],
    )


@router.get("/{supplier_id}", response_model=APIResponse)
def get_supplier(
    supplier_id: uuid.UUID,
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    supplier = _load(db, supplier_id)
    return APIResponse(
        message="Supplier retrieved successfully",
        data=serialize_supplier(supplier, _product_count(db, supplier_id)),
    )


@router.put("/{supplier_id}", response_model=APIResponse)
def update_supplier(
    supplier_id: uuid.UUID,
    supplier: SupplierCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    existing = _load(db, supplier_id)
    _check_unique(db, supplier.supplier_code, exclude_id=supplier_id)
    for field, value in _values(supplier).items():
        setattr(existing, field, value)
    commit_or_409(db, unique_detail=DUPLICATE)
    return APIResponse(
        message="Supplier updated successfully",
        data=serialize_supplier(existing, _product_count(db, supplier_id)),
    )


@router.delete("/{supplier_id}", response_model=APIResponse)
def delete_supplier(
    supplier_id: uuid.UUID,
    current_user: dict = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    supplier = _load(db, supplier_id)
    if _product_count(db, supplier_id) > 0:
        raise HTTPException(status_code=409, detail=IN_USE)
    deleted = serialize_supplier(supplier)

    db.delete(supplier)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_foreign_key_violation(exc):
            # A product was assigned between the check and the delete.
            raise HTTPException(status_code=409, detail=IN_USE)
        raise
    return APIResponse(message="Supplier deleted successfully", data=deleted)
