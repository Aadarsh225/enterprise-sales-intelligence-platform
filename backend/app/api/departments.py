"""Departments.

Departments are organization data and use the employee permissions: every
role can read, ADMIN and MANAGER can create and update, and only ADMIN can
delete. A department with employees or sales targets cannot be deleted.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import require_role
from app.db.errors import commit_or_409, is_foreign_key_violation
from app.db.session import get_db
from app.models.organization import Department, Employee, SalesTarget
from app.schemas.common import APIResponse
from app.schemas.organization import DepartmentCreate

router = APIRouter(prefix="/departments", tags=["Departments"])

DUPLICATE = "Department name already exists"
NOT_FOUND = "Department not found"
IN_USE = "Department has employees or sales targets and cannot be deleted"

READ_ROLES = ("ADMIN", "MANAGER", "SALES", "ANALYST")
WRITE_ROLES = ("ADMIN", "MANAGER")


def serialize_department(department: Department, employee_count: int = 0) -> dict:
    return {
        "id": str(department.id),
        "name": department.name,
        "description": department.description,
        "is_active": department.is_active,
        "employee_count": employee_count,
    }


def _employee_count(db: Session, department_id: uuid.UUID) -> int:
    return db.scalar(select(func.count()).select_from(Employee).where(Employee.department_id == department_id)) or 0


def _load(db: Session, department_id: uuid.UUID) -> Department:
    department = db.get(Department, department_id)
    if department is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return department


def _check_unique(db: Session, name: str, exclude_id: uuid.UUID | None = None) -> None:
    statement = select(Department.id).where(func.lower(Department.name) == name.lower())
    if exclude_id is not None:
        statement = statement.where(Department.id != exclude_id)
    if db.scalar(statement) is not None:
        raise HTTPException(status_code=409, detail=DUPLICATE)


@router.post("", response_model=APIResponse, status_code=201)
def create_department(
    department: DepartmentCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    _check_unique(db, department.name)
    new_department = Department(**department.model_dump())
    db.add(new_department)
    commit_or_409(db, unique_detail=DUPLICATE)
    return APIResponse(message="Department created successfully", data=serialize_department(new_department))


@router.get("", response_model=APIResponse)
def get_departments(
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    counts = dict(db.execute(select(Employee.department_id, func.count()).group_by(Employee.department_id)).all())
    departments = db.scalars(select(Department).order_by(func.lower(Department.name)))
    return APIResponse(
        message="Departments retrieved successfully",
        data=[serialize_department(d, counts.get(d.id, 0)) for d in departments],
    )


@router.get("/{department_id}", response_model=APIResponse)
def get_department(
    department_id: uuid.UUID,
    current_user: dict = Depends(require_role(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    department = _load(db, department_id)
    return APIResponse(
        message="Department retrieved successfully",
        data=serialize_department(department, _employee_count(db, department_id)),
    )


@router.put("/{department_id}", response_model=APIResponse)
def update_department(
    department_id: uuid.UUID,
    department: DepartmentCreate,
    current_user: dict = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    existing = _load(db, department_id)
    _check_unique(db, department.name, exclude_id=department_id)
    for field, value in department.model_dump().items():
        setattr(existing, field, value)
    commit_or_409(db, unique_detail=DUPLICATE)
    return APIResponse(
        message="Department updated successfully",
        data=serialize_department(existing, _employee_count(db, department_id)),
    )


@router.delete("/{department_id}", response_model=APIResponse)
def delete_department(
    department_id: uuid.UUID,
    current_user: dict = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    department = _load(db, department_id)
    targets = db.scalar(select(func.count()).select_from(SalesTarget).where(SalesTarget.department_id == department_id))
    if _employee_count(db, department_id) > 0 or targets:
        raise HTTPException(status_code=409, detail=IN_USE)
    deleted = serialize_department(department)

    db.delete(department)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_foreign_key_violation(exc):
            raise HTTPException(status_code=409, detail=IN_USE)
        raise
    return APIResponse(message="Department deleted successfully", data=deleted)
