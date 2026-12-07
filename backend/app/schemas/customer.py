
from pydantic import BaseModel, EmailStr, Field
from typing import Literal


class CustomerCreate(BaseModel):
    customer_code: str = Field(min_length=3, max_length=30)
    customer_type: Literal["INDIVIDUAL", "BUSINESS"]
    company_name: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)


class CustomerResponse(BaseModel):
    id: int
    customer_code: str
    customer_type: str
    first_name: str | None = None
    last_name: str | None = None
    email: EmailStr | None = None
    is_active: bool = True
