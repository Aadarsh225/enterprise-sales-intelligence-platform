"""Request bodies for the product catalogue's categories and suppliers.

Field lengths match the categories and suppliers table columns.
"""
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class CategoryCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=255)
    is_active: bool = True


class SupplierCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    supplier_code: str = Field(min_length=3, max_length=30)
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    is_active: bool = True
