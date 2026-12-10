"""Request bodies for departments, employees and sales targets.

Field lengths match the departments, employees and sales_targets columns.
"""
import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class DepartmentCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=255)
    is_active: bool = True


class EmployeeCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    employee_code: str = Field(min_length=3, max_length=30)
    department_id: uuid.UUID
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: EmailStr = Field(max_length=255)
    phone: str | None = Field(default=None, max_length=30)
    job_title: str | None = Field(default=None, max_length=100)
    hire_date: date
    is_active: bool = True

    @field_validator("hire_date")
    @classmethod
    def not_in_future(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("Hire date cannot be in the future")
        return value


class SalesTargetCreate(BaseModel):
    """A monthly target for one employee or one department (exactly one)."""

    employee_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    # Any day of the month; stored as the first day of that month.
    target_period: date
    # NUMERIC(14,2)
    target_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)

    @field_validator("target_period")
    @classmethod
    def month_start(cls, value: date) -> date:
        return value.replace(day=1)

    @model_validator(mode="after")
    def one_owner(self):
        if (self.employee_id is None) == (self.department_id is None):
            raise ValueError("Set either employee_id or department_id, not both")
        return self
