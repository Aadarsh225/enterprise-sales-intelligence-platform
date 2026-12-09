
import uuid
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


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
