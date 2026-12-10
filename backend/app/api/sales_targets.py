"""Monthly sales targets for employees or departments.

Every role can read, ADMIN and MANAGER can create and update, and only ADMIN
can delete. Progress is computed from real orders: the total of non-cancelled
orders dated in the target month (UTC) whose salesperson is the employee, or
any current employee of the department.
"""
import uuid
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import require_role
from app.db.errors import commit_or_409, money_out
from app.db.session import get_db
from app.models.organization import Department, Employee, SalesTarget
from app.models.sales import Order
from app.schemas.common import APIResponse
from app.schemas.organization import SalesTargetCreate

router = APIRouter(prefix="/sales-targets", tags=["Sales targets"])

NOT_FOUND = "Sales target not found"
DUPLICATE = "A target already exists for this owner and month"

READ_ROLES = ("ADMIN", "MANAGER", "SALES", "ANALYST")
WRITE_ROLES = ("ADMIN", "MANAGER")


def _month_bounds(period: date) -> tuple[datetime, datetime]:
    start = datetime(period.year, period.month, 1, tzinfo=timezone.utc)
    end = datetime(period.year + (period.month == 12), period.month % 12 + 1, 1, tzinfo=timezone.utc)
    return start, end


def achieved(db: Session, target: SalesTarget) -> tuple[Decimal, int]:
    """Value and number of non-cancelled orders credited to the target's owner in its month."""
    start, end = _month_bounds(target.target_period)
    statement = select(func.coalesce(func.sum(Order.total_amount), 0), func.count()).where(
        Order.order_status != "CANCELLED", Order.order_date >= start, Order.order_date < end
    )
    if target.employee_id is not None:
        statement = statement.where(Order.salesperson_id == target.employee_id)
    else:
        members = select(Employee.id).where(Employee.department_id == target.department_id)
        statement = statement.where(Order.salesperson_id.in_(members))
    value, count = db.execute(statement).one()
    return Decimal(value), count


def serialize_target(db: Session, target: SalesTarget) -> dict:
    value, count = achieved(db, target)
    employee = db.get(Employee, target.employee_id) if target.employee_id else None
    department = db.get(Department, target.department_id) if target.department_id else None
    progress = (value / target.target_amount * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return {
        "id": str(target.id),
        "employee_id": str(target.employee_id) if target.employee_id else None,
        "employee_name": f"{employee.first_name} {employee.last_name}" if employee else None,
        "department_id": str(target.department_id) if target.department_id else None,
        "department_name": department.name if department else None,
        "target_period": target.target_period.isoformat(),
        "target_amount": money_out(target.target_amount),
        "achieved_amount": money_out(value),
        "order_count": count,
        "progress_percent": float(progress),
    }


def _load(db: Session, target_id: uuid.UUID) -> SalesTarget:
    target = db.get(SalesTarget, target_id)
    if target is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return target


def _check(db: Session, data: SalesTargetCreate, exclude_id: uuid.UUID | None = None) -> None:
    if data.employee_id is not None and db.get(Employee, data.employee_id) is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    if data.department_id is not None and db.get(Department, data.department_id) is None:
        raise HTTPException(status_code=404, detail="Department not found")
    statement = select(SalesTarget.id).where(
        SalesTarget.target_period == data.target_period,
        SalesTarget.employee_id == data.employee_id if data.employee_id else SalesTarget.employee_id.is_(None),
        SalesTarget.department_id == data.department_id if data.department_id else SalesTarget.department_id.is_(None),
    )
    if exclude_id is not None:
        statement = statement.where(SalesTarget.id != exclude_id)
    if db.scalar(statement) is not None:
        raise HTTPException(status_code=409, detail=DUPLICATE)


@router.post("", response_model=APIResponse, status_code=201)
def create_target(
    target: SalesTargetCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    _check(db, target)
    new_target = SalesTarget(**target.model_dump())
    db.add(new_target)
    commit_or_409(db, unique_detail=DUPLICATE, foreign_key_detail="Employee or department no longer exists")
    return APIResponse(message="Sales target created successfully", data=serialize_target(db, new_target))


@router.get("", response_model=APIResponse)
def get_targets(
    period: date | None = Query(default=None, description="Any day of the month to list"),
    employee_id: uuid.UUID | None = Query(default=None),
    department_id: uuid.UUID | None = Query(default=None),
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    statement = select(SalesTarget).order_by(SalesTarget.target_period.desc(), SalesTarget.created_at)
    if period is not None:
        statement = statement.where(SalesTarget.target_period == period.replace(day=1))
    if employee_id is not None:
        statement = statement.where(SalesTarget.employee_id == employee_id)
    if department_id is not None:
        statement = statement.where(SalesTarget.department_id == department_id)
    return APIResponse(
        message="Sales targets retrieved successfully",
        data=[serialize_target(db, t) for t in db.scalars(statement)],
    )


@router.get("/{target_id}", response_model=APIResponse)
def get_target(
    target_id: uuid.UUID,
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    return APIResponse(message="Sales target retrieved successfully", data=serialize_target(db, _load(db, target_id)))


@router.put("/{target_id}", response_model=APIResponse)
def update_target(
    target_id: uuid.UUID,
    target: SalesTargetCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    existing = _load(db, target_id)
    _check(db, target, exclude_id=target_id)
    for field, value in target.model_dump().items():
        setattr(existing, field, value)
    commit_or_409(db, unique_detail=DUPLICATE, foreign_key_detail="Employee or department no longer exists")
    return APIResponse(message="Sales target updated successfully", data=serialize_target(db, existing))


@router.delete("/{target_id}", response_model=APIResponse)
def delete_target(
    target_id: uuid.UUID,
    current_user: dict = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    target = _load(db, target_id)
    deleted = serialize_target(db, target)
    db.delete(target)
    db.commit()
    return APIResponse(message="Sales target deleted successfully", data=deleted)
