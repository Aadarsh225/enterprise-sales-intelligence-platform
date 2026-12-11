"""Employees.

Every role can read (salespeople are chosen on orders), ADMIN and MANAGER can
create and update, and only ADMIN can delete. An employee credited on orders
or with sales targets cannot be deleted; deactivate them instead.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.listing import PageParams, list_or_page, matches, page_params, search_query
from app.core.permissions import require_role
from app.db.errors import is_foreign_key_violation, is_unique_violation
from app.db.session import get_db
from app.models.organization import Department, Employee, SalesTarget
from app.models.sales import Order
from app.schemas.common import APIResponse
from app.schemas.organization import EmployeeCreate

router = APIRouter(prefix="/employees", tags=["Employees"])

NOT_FOUND = "Employee not found"
DEPARTMENT_NOT_FOUND = "Department not found"
DEPARTMENT_INACTIVE = "Department is inactive"
DUPLICATE_CODE = "Employee code already exists"
DUPLICATE_EMAIL = "Employee email already exists"
IN_USE = "Employee has orders or sales targets and cannot be deleted"

READ_ROLES = ("ADMIN", "MANAGER", "SALES", "ANALYST")
WRITE_ROLES = ("ADMIN", "MANAGER")


def serialize_employee(employee: Employee) -> dict:
    return {
        "id": str(employee.id),
        "employee_code": employee.employee_code,
        "department_id": str(employee.department_id),
        "department_name": employee.department.name,
        "first_name": employee.first_name,
        "last_name": employee.last_name,
        "full_name": f"{employee.first_name} {employee.last_name}",
        "email": employee.email,
        "phone": employee.phone,
        "job_title": employee.job_title,
        "hire_date": employee.hire_date.isoformat(),
        "is_active": employee.is_active,
    }


def _load(db: Session, employee_id: uuid.UUID) -> Employee:
    employee = db.scalar(select(Employee).options(selectinload(Employee.department)).where(Employee.id == employee_id))
    if employee is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return employee


def _check(db: Session, data: EmployeeCreate, existing: Employee | None = None) -> None:
    department = db.get(Department, data.department_id)
    if department is None:
        raise HTTPException(status_code=404, detail=DEPARTMENT_NOT_FOUND)
    moving = existing is None or existing.department_id != data.department_id
    if moving and not department.is_active:
        raise HTTPException(status_code=422, detail=DEPARTMENT_INACTIVE)

    others = select(Employee.id)
    if existing is not None:
        others = others.where(Employee.id != existing.id)
    if db.scalar(others.where(Employee.employee_code == data.employee_code)) is not None:
        raise HTTPException(status_code=409, detail=DUPLICATE_CODE)
    if db.scalar(others.where(func.lower(Employee.email) == data.email.lower())) is not None:
        raise HTTPException(status_code=409, detail=DUPLICATE_EMAIL)


def _apply(employee: Employee, data: EmployeeCreate) -> None:
    for field, value in data.model_dump().items():
        setattr(employee, field, value)
    employee.email = data.email.lower()


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_unique_violation(exc):
            detail = DUPLICATE_EMAIL if "email" in str(exc.orig) else DUPLICATE_CODE
            raise HTTPException(status_code=409, detail=detail)
        if is_foreign_key_violation(exc):
            raise HTTPException(status_code=409, detail="Department no longer exists")
        raise


@router.post("", response_model=APIResponse, status_code=201)
def create_employee(
    employee: EmployeeCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    _check(db, employee)
    new_employee = Employee()
    _apply(new_employee, employee)
    db.add(new_employee)
    _commit(db)
    return APIResponse(message="Employee created successfully", data=serialize_employee(_load(db, new_employee.id)))


@router.get("", response_model=APIResponse)
def get_employees(
    department_id: uuid.UUID | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    search: str | None = Depends(search_query),
    page: PageParams = Depends(page_params),
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    statement = select(Employee).options(selectinload(Employee.department)).order_by(Employee.employee_code)
    if search is not None:
        statement = statement.where(
            matches(
                search,
                (Employee.employee_code, Employee.first_name, Employee.last_name, Employee.email, Employee.job_title),
            )
        )
    if department_id is not None:
        statement = statement.where(Employee.department_id == department_id)
    if is_active is not None:
        statement = statement.where(Employee.is_active.is_(is_active))
    return APIResponse(
        message="Employees retrieved successfully",
        data=list_or_page(db, statement, page, serialize_employee),
    )


@router.get("/{employee_id}", response_model=APIResponse)
def get_employee(
    employee_id: uuid.UUID,
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    return APIResponse(message="Employee retrieved successfully", data=serialize_employee(_load(db, employee_id)))


@router.put("/{employee_id}", response_model=APIResponse)
def update_employee(
    employee_id: uuid.UUID,
    employee: EmployeeCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    existing = _load(db, employee_id)
    _check(db, employee, existing)
    _apply(existing, employee)
    _commit(db)
    db.expire_all()
    return APIResponse(message="Employee updated successfully", data=serialize_employee(_load(db, employee_id)))


@router.delete("/{employee_id}", response_model=APIResponse)
def delete_employee(
    employee_id: uuid.UUID,
    current_user: dict = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    employee = _load(db, employee_id)
    orders = db.scalar(select(func.count()).select_from(Order).where(Order.salesperson_id == employee_id))
    targets = db.scalar(select(func.count()).select_from(SalesTarget).where(SalesTarget.employee_id == employee_id))
    if orders or targets:
        raise HTTPException(status_code=409, detail=IN_USE)
    deleted = serialize_employee(employee)

    db.delete(employee)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_foreign_key_violation(exc):
            raise HTTPException(status_code=409, detail=IN_USE)
        raise
    return APIResponse(message="Employee deleted successfully", data=deleted)
