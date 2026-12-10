"""Product categories.

Categories belong to the product catalogue, so they follow the product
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
from app.models.products import Category, Product
from app.schemas.catalog import CategoryCreate
from app.schemas.common import APIResponse

router = APIRouter(prefix="/categories", tags=["Categories"])

DUPLICATE = "Category name already exists"
NOT_FOUND = "Category not found"
IN_USE = "Category is assigned to products and cannot be deleted"

READ_ROLES = ("ADMIN", "MANAGER", "SALES", "ANALYST")
WRITE_ROLES = ("ADMIN", "MANAGER")


def serialize_category(category: Category, product_count: int = 0) -> dict:
    return {
        "id": str(category.id),
        "name": category.name,
        "description": category.description,
        "is_active": category.is_active,
        "product_count": product_count,
    }


def _product_counts(db: Session) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(Product.category_id, func.count()).where(Product.category_id.is_not(None)).group_by(Product.category_id)
    )
    return {category_id: count for category_id, count in rows}


def _product_count(db: Session, category_id: uuid.UUID) -> int:
    return db.scalar(select(func.count()).select_from(Product).where(Product.category_id == category_id)) or 0


def _load(db: Session, category_id: uuid.UUID) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return category


def _check_unique(db: Session, name: str, exclude_id: uuid.UUID | None = None) -> None:
    # Names are compared case-insensitively so "Laptops" and "laptops" cannot coexist.
    statement = select(Category.id).where(func.lower(Category.name) == name.lower())
    if exclude_id is not None:
        statement = statement.where(Category.id != exclude_id)
    if db.scalar(statement) is not None:
        raise HTTPException(status_code=409, detail=DUPLICATE)


@router.post("", response_model=APIResponse, status_code=201)
def create_category(
    category: CategoryCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    _check_unique(db, category.name)
    new_category = Category(**category.model_dump())
    db.add(new_category)
    commit_or_409(db, unique_detail=DUPLICATE)
    return APIResponse(message="Category created successfully", data=serialize_category(new_category))


@router.get("", response_model=APIResponse)
def get_categories(
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    counts = _product_counts(db)
    categories = db.scalars(select(Category).order_by(func.lower(Category.name)))
    return APIResponse(
        message="Categories retrieved successfully",
        data=[serialize_category(c, counts.get(c.id, 0)) for c in categories],
    )


@router.get("/{category_id}", response_model=APIResponse)
def get_category(
    category_id: uuid.UUID,
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    category = _load(db, category_id)
    return APIResponse(
        message="Category retrieved successfully",
        data=serialize_category(category, _product_count(db, category_id)),
    )


@router.put("/{category_id}", response_model=APIResponse)
def update_category(
    category_id: uuid.UUID,
    category: CategoryCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    existing = _load(db, category_id)
    _check_unique(db, category.name, exclude_id=category_id)
    for field, value in category.model_dump().items():
        setattr(existing, field, value)
    commit_or_409(db, unique_detail=DUPLICATE)
    return APIResponse(
        message="Category updated successfully",
        data=serialize_category(existing, _product_count(db, category_id)),
    )


@router.delete("/{category_id}", response_model=APIResponse)
def delete_category(
    category_id: uuid.UUID,
    current_user: dict = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    category = _load(db, category_id)
    if _product_count(db, category_id) > 0:
        raise HTTPException(status_code=409, detail=IN_USE)
    deleted = serialize_category(category)

    db.delete(category)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_foreign_key_violation(exc):
            # A product was assigned between the check and the delete.
            raise HTTPException(status_code=409, detail=IN_USE)
        raise
    return APIResponse(message="Category deleted successfully", data=deleted)
