"""Addresses of a customer, under /customers/{customer_id}/addresses.

Addresses are part of the customer record, so they follow the customer access
rules for reading and editing: every role reads, and ADMIN, MANAGER and SALES
add, change and remove addresses (removing an address is an edit of the
customer, not a deletion of the customer).

A customer has at most one default address per address type. Marking an
address as the default clears the flag on the customer's other addresses of
that type; the customer row is locked while this happens so two requests
cannot both leave a default behind.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import require_role
from app.db.session import get_db
from app.models.customers import Customer, CustomerAddress
from app.schemas.common import APIResponse
from app.schemas.customer import CustomerAddressCreate

router = APIRouter(prefix="/customers/{customer_id}/addresses", tags=["Customer addresses"])

CUSTOMER_NOT_FOUND = "Customer not found"
NOT_FOUND = "Address not found"

READ_ROLES = ("ADMIN", "MANAGER", "SALES", "ANALYST")
WRITE_ROLES = ("ADMIN", "MANAGER", "SALES")


def serialize_address(address: CustomerAddress) -> dict:
    return {
        "id": str(address.id),
        "customer_id": str(address.customer_id),
        "address_type": address.address_type,
        "address_line_1": address.address_line_1,
        "address_line_2": address.address_line_2,
        "city": address.city,
        "state_province": address.state_province,
        "postal_code": address.postal_code,
        "country": address.country,
        "is_default": address.is_default,
    }


def _customer(db: Session, customer_id: uuid.UUID, lock: bool = False) -> Customer:
    statement = select(Customer).where(Customer.id == customer_id)
    if lock:
        statement = statement.with_for_update()
    customer = db.scalar(statement)
    if customer is None:
        raise HTTPException(status_code=404, detail=CUSTOMER_NOT_FOUND)
    return customer


def _address(db: Session, customer_id: uuid.UUID, address_id: uuid.UUID) -> CustomerAddress:
    address = db.scalar(
        select(CustomerAddress).where(CustomerAddress.id == address_id, CustomerAddress.customer_id == customer_id)
    )
    if address is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return address


def _clear_other_defaults(db: Session, customer_id: uuid.UUID, address_type: str, keep_id: uuid.UUID) -> None:
    others = db.scalars(
        select(CustomerAddress).where(
            CustomerAddress.customer_id == customer_id,
            CustomerAddress.address_type == address_type,
            CustomerAddress.is_default.is_(True),
            CustomerAddress.id != keep_id,
        )
    )
    # Loaded and changed one by one (not a bulk UPDATE) so the audit log
    # records each address that lost its default flag.
    for other in others:
        other.is_default = False


@router.get("", response_model=APIResponse)
def list_addresses(
    customer_id: uuid.UUID,
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    _customer(db, customer_id)
    addresses = db.scalars(
        select(CustomerAddress)
        .where(CustomerAddress.customer_id == customer_id)
        .order_by(CustomerAddress.address_type, CustomerAddress.is_default.desc(), CustomerAddress.created_at, CustomerAddress.id)
    )
    return APIResponse(message="Addresses retrieved successfully", data=[serialize_address(a) for a in addresses])


@router.post("", response_model=APIResponse, status_code=201)
def create_address(
    customer_id: uuid.UUID,
    address: CustomerAddressCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    _customer(db, customer_id, lock=True)
    new_address = CustomerAddress(id=uuid.uuid4(), customer_id=customer_id, **address.model_dump())
    if new_address.is_default:
        _clear_other_defaults(db, customer_id, new_address.address_type, new_address.id)
    db.add(new_address)
    db.commit()
    return APIResponse(message="Address added successfully", data=serialize_address(new_address))


@router.put("/{address_id}", response_model=APIResponse)
def update_address(
    customer_id: uuid.UUID,
    address_id: uuid.UUID,
    address: CustomerAddressCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    _customer(db, customer_id, lock=True)
    existing = _address(db, customer_id, address_id)
    for field, value in address.model_dump().items():
        setattr(existing, field, value)
    if existing.is_default:
        _clear_other_defaults(db, customer_id, existing.address_type, existing.id)
    db.commit()
    return APIResponse(message="Address updated successfully", data=serialize_address(existing))


@router.delete("/{address_id}", response_model=APIResponse)
def delete_address(
    customer_id: uuid.UUID,
    address_id: uuid.UUID,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    _customer(db, customer_id, lock=True)
    address = _address(db, customer_id, address_id)
    deleted = serialize_address(address)
    db.delete(address)
    db.commit()
    return APIResponse(message="Address deleted successfully", data=deleted)
