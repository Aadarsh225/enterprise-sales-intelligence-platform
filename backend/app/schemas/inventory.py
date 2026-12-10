"""Request bodies for stock movements and reorder levels."""
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# PostgreSQL INTEGER range; quantities are stored as INTEGER.
MAX_QUANTITY = 2_147_483_647

# PURCHASE and RETURN add stock, DAMAGE removes it, ADJUSTMENT takes the sign given.
# SALE entries are written by orders and cannot be recorded directly.
MovementType = Literal["PURCHASE", "RETURN", "ADJUSTMENT", "DAMAGE"]


class StockMovementCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    product_id: uuid.UUID
    transaction_type: MovementType
    # A positive count of units for PURCHASE, RETURN and DAMAGE; a signed,
    # non-zero change for ADJUSTMENT (for example -3 after a stock count).
    quantity: int = Field(ge=-MAX_QUANTITY, le=MAX_QUANTITY)
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def check_quantity(self):
        if self.quantity == 0:
            raise ValueError("Quantity cannot be zero")
        if self.transaction_type != "ADJUSTMENT" and self.quantity < 0:
            raise ValueError("Quantity must be positive; use an ADJUSTMENT for corrections")
        return self


class ReorderLevelUpdate(BaseModel):
    # 0 turns low-stock tracking off for the product.
    reorder_level: int = Field(ge=0, le=MAX_QUANTITY)
