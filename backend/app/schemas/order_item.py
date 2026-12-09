import uuid
from decimal import Decimal

from pydantic import BaseModel, Field

# PostgreSQL INTEGER upper bound; larger values cannot be stored.
MAX_INT = 2_147_483_647


class OrderItemCreate(BaseModel):
    product_id: uuid.UUID
    quantity: int = Field(gt=0, le=MAX_INT)
    # Price agreed for this order (stored as the price at time of purchase).
    unit_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)


class OrderItemResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    quantity: int
    unit_price: float
    subtotal: float
