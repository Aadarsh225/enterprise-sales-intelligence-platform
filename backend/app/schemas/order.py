import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.order_item import OrderItemCreate


class OrderCreate(BaseModel):
    customer_id: uuid.UUID
    items: list[OrderItemCreate] = Field(min_length=1)
    shipping_address: str = Field(min_length=5)
    billing_address: str = Field(min_length=5)
    notes: str | None = None
    # Added Day 16: the employee credited with the sale. Optional; on update,
    # leaving it out keeps the current salesperson and null clears it.
    salesperson_id: uuid.UUID | None = None


class OrderResponse(BaseModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    order_number: str
    status: Literal[
        "PENDING",
        "CONFIRMED",
        "PROCESSING",
        "SHIPPED",
        "DELIVERED",
        "CANCELLED",
    ]
    total_amount: float
    shipping_address: str
    billing_address: str
