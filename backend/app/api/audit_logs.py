"""Read-only access to the audit trail. Administrators only.

Audit rows are written by app/services/audit.py; there is no endpoint to
create, change or delete them.
"""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import require_role
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.identity import User
from app.schemas.common import APIResponse
from app.services.audit import ACTIONS, AUDITED_TABLES

router = APIRouter(prefix="/audit-logs", tags=["Audit log"])

MAX_LIMIT = 500


def serialize_entry(entry: AuditLog, user: User | None) -> dict:
    return {
        "id": str(entry.id),
        "created_at": entry.created_at.isoformat(),
        "user_id": str(entry.user_id) if entry.user_id else None,
        "user_email": user.email if user else None,
        "user_name": f"{user.first_name} {user.last_name}".strip() if user else None,
        "action": entry.action,
        "resource_type": entry.resource_type,
        "resource_id": str(entry.resource_id) if entry.resource_id else None,
        "old_values": entry.old_values,
        "new_values": entry.new_values,
        "ip_address": entry.ip_address,
        "user_agent": entry.user_agent,
    }


@router.get("", response_model=APIResponse)
def list_audit_logs(
    resource_type: str | None = Query(default=None, max_length=100),
    resource_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    action: str | None = Query(default=None, max_length=100),
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
    current_user: dict = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    if action is not None and action not in ACTIONS:
        raise HTTPException(status_code=422, detail=f"action must be one of: {', '.join(ACTIONS)}")
    if resource_type is not None and resource_type not in AUDITED_TABLES:
        raise HTTPException(
            status_code=422,
            detail=f"resource_type must be one of: {', '.join(sorted(AUDITED_TABLES))}",
        )
    if created_from and created_to and created_from > created_to:
        raise HTTPException(status_code=422, detail="created_from must not be after created_to")

    conditions = []
    if resource_type is not None:
        conditions.append(AuditLog.resource_type == resource_type)
    if resource_id is not None:
        conditions.append(AuditLog.resource_id == resource_id)
    if user_id is not None:
        conditions.append(AuditLog.user_id == user_id)
    if action is not None:
        conditions.append(AuditLog.action == action)
    if created_from is not None:
        conditions.append(AuditLog.created_at >= created_from)
    if created_to is not None:
        conditions.append(AuditLog.created_at <= created_to)

    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conditions))
    rows = db.execute(
        select(AuditLog, User)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    return APIResponse(
        message="Audit log retrieved successfully",
        data={
            "items": [serialize_entry(entry, user) for entry, user in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        },
    )
