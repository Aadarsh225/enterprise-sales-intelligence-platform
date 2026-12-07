
from pydantic import BaseModel, Field


class ProductCreate(BaseModel):
    product_code: str = Field(min_length=3, max_length=30)
    name: str = Field(min_length=2, max_length=200)
    description: str | None = None
    category_id: int | None = None
    supplier_id: int | None = None
    unit_price: float = Field(gt=0)
    cost_price: float = Field(gt=0)
    quantity_on_hand: int = Field(ge=0)
    is_active: bool = True


class ProductResponse(BaseModel):
    id: int
    product_code: str
    name: str
    description: str | None = None
    unit_price: float
    cost_price: float
    quantity_on_hand: int
    is_active: bool
