
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class CustomerCreate(BaseModel):
    customer_code: str = Field(min_length=3, max_length=30)
    customer_type: Literal["INDIVIDUAL", "BUSINESS"]
    # Lengths match the customers table columns.
    company_name: str | None = Field(default=None, max_length=200)
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)


class CustomerResponse(BaseModel):
    id: uuid.UUID
    customer_code: str
    customer_type: str
    first_name: str | None = None
    last_name: str | None = None
    email: EmailStr | None = None
    is_active: bool = True


class CustomerAddressCreate(BaseModel):
    """An address of a customer. Lengths match the customer_addresses columns.

    is_default marks the customer's default address of its type (for example the
    default SHIPPING address); setting it clears the flag on the customer's other
    addresses of the same type.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    address_type: Literal["HOME", "OFFICE", "BILLING", "SHIPPING", "OTHER"]
    address_line_1: str = Field(min_length=1, max_length=255)
    address_line_2: str | None = Field(default=None, max_length=255)
    city: str = Field(min_length=1, max_length=100)
    state_province: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str = Field(min_length=2, max_length=100)
    is_default: bool = False

    @field_validator("address_line_2", "state_province", "postal_code")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        return value or None
