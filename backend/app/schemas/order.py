from typing import Literal
from pydantic import BaseModel, Field
from app.schemas.order_item import OrderItemCreate


class OrderCreate(BaseModel):
    customer_id: int
    items: list[OrderItemCreate] = Field(min_length=1)
    shipping_address: str = Field(min_length=5)
    billing_address: str = Field(min_length=5)
    notes: str | None = None


class OrderResponse(BaseModel):
    id: int
    customer_id: int
    order_number: str
    status: Literal[
        "PENDING",
        "CONFIRMED",
        "SHIPPED",
        "DELIVERED",
        "CANCELLED",
    ]
    total_amount: float
    shipping_address: str
    billing_address: str