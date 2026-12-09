
import uuid
from decimal import Decimal

from pydantic import BaseModel, Field

# PostgreSQL INTEGER upper bound; larger values cannot be stored.
MAX_INT = 2_147_483_647


class ProductCreate(BaseModel):
    product_code: str = Field(min_length=3, max_length=30)
    name: str = Field(min_length=2, max_length=200)
    description: str | None = None
    category_id: uuid.UUID | None = None
    supplier_id: uuid.UUID | None = None
    sku: str | None = Field(default=None, min_length=1, max_length=100)
    # NUMERIC(12,2): at most 10 digits before and 2 after the decimal point.
    unit_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    cost_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    quantity_on_hand: int = Field(ge=0, le=MAX_INT)
    is_active: bool = True


class ProductResponse(BaseModel):
    id: uuid.UUID
    product_code: str
    name: str
    description: str | None = None
    category_id: uuid.UUID | None = None
    supplier_id: uuid.UUID | None = None
    sku: str | None = None
    unit_price: float
    cost_price: float
    quantity_on_hand: int
    is_active: bool
