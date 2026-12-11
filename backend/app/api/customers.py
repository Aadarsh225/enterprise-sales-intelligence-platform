
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.listing import PageParams, list_or_page, matches, page_params, search_query
from app.core.permissions import require_role
from app.db.errors import commit_or_409, is_foreign_key_violation
from app.db.session import get_db
from app.models.customers import Customer
from app.schemas.common import APIResponse
from app.schemas.customer import CustomerCreate

router = APIRouter(
    prefix="/customers",
    tags=["Customers"],
)

DUPLICATE_CODE = "Customer code already exists"
NOT_FOUND = "Customer not found"
HAS_ORDERS = "Customer has existing orders and cannot be deleted"


def serialize_customer(customer: Customer) -> dict:
    return {
        "id": str(customer.id),
        "customer_code": customer.customer_code,
        "customer_type": customer.customer_type,
        "company_name": customer.company_name,
        "first_name": customer.first_name,
        "last_name": customer.last_name,
        "email": customer.email,
        "phone": customer.phone,
        "is_active": customer.is_active,
    }


def _get_or_404(db: Session, customer_id: uuid.UUID) -> Customer:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return customer


def _code_taken(db: Session, code: str, exclude_id: uuid.UUID | None = None) -> bool:
    statement = select(Customer.id).where(Customer.customer_code == code)
    if exclude_id is not None:
        statement = statement.where(Customer.id != exclude_id)
    return db.scalar(statement) is not None


@router.post("", response_model=APIResponse, status_code=201)
def create_customer(
    customer: CustomerCreate,
    current_user: dict = Depends(require_role("ADMIN", "MANAGER", "SALES")),
    db: Session = Depends(get_db),
):
    if _code_taken(db, customer.customer_code):
        raise HTTPException(status_code=409, detail=DUPLICATE_CODE)

    data = customer.model_dump()
    data["email"] = str(data["email"]) if data["email"] is not None else None
    new_customer = Customer(**data, is_active=True)
    db.add(new_customer)
    commit_or_409(db, unique_detail=DUPLICATE_CODE)

    return APIResponse(
        message="Customer created successfully",
        data=serialize_customer(new_customer),
    )


@router.get("", response_model=APIResponse)
def get_customers(
    search: str | None = Depends(search_query),
    customer_type: Literal["INDIVIDUAL", "BUSINESS"] | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    sort: Literal["oldest", "newest"] = Query(default="oldest"),
    page: PageParams = Depends(page_params),
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES", "ANALYST")
    ),
    db: Session = Depends(get_db),
):
    if sort == "newest":
        statement = select(Customer).order_by(Customer.created_at.desc(), Customer.customer_code.desc())
    else:
        statement = select(Customer).order_by(Customer.created_at, Customer.customer_code)
    if search is not None:
        statement = statement.where(
            matches(
                search,
                (Customer.customer_code, Customer.company_name, Customer.first_name, Customer.last_name, Customer.email),
            )
        )
    if customer_type is not None:
        statement = statement.where(Customer.customer_type == customer_type)
    if is_active is not None:
        statement = statement.where(Customer.is_active.is_(is_active))
    return APIResponse(
        message="Customers retrieved successfully",
        data=list_or_page(db, statement, page, serialize_customer),
    )


@router.get("/{customer_id}", response_model=APIResponse)
def get_customer(
    customer_id: uuid.UUID,
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES", "ANALYST")
    ),
    db: Session = Depends(get_db),
):
    return APIResponse(
        message="Customer retrieved successfully",
        data=serialize_customer(_get_or_404(db, customer_id)),
    )


@router.put("/{customer_id}", response_model=APIResponse)
def update_customer(
    customer_id: uuid.UUID,
    customer: CustomerCreate,
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES")
    ),
    db: Session = Depends(get_db),
):
    existing = _get_or_404(db, customer_id)

    if _code_taken(db, customer.customer_code, exclude_id=customer_id):
        raise HTTPException(status_code=409, detail=DUPLICATE_CODE)

    data = customer.model_dump()
    data["email"] = str(data["email"]) if data["email"] is not None else None
    # is_active is not part of the update payload and is preserved.
    for field, value in data.items():
        setattr(existing, field, value)
    commit_or_409(db, unique_detail=DUPLICATE_CODE)

    return APIResponse(
        message="Customer updated successfully",
        data=serialize_customer(existing),
    )


@router.delete("/{customer_id}", response_model=APIResponse)
def delete_customer(
    customer_id: uuid.UUID,
    current_user: dict = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    customer = _get_or_404(db, customer_id)
    deleted = serialize_customer(customer)

    db.delete(customer)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_foreign_key_violation(exc):
            # Orders reference this customer; historical orders must be kept.
            raise HTTPException(status_code=409, detail=HAS_ORDERS)
        raise

    return APIResponse(
        message="Customer deleted successfully",
        data=deleted,
    )
