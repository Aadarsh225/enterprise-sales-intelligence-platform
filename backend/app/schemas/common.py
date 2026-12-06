
from typing import Any

from pydantic import BaseModel
from pydantic import Field


class APIResponse(BaseModel):
    success: bool = True
    message: str = "Request completed successfully"
    data: Any = None


class ErrorResponse(BaseModel):
    success: bool = False
    message: str
    errors: list[str] = Field(default_factory=list)
