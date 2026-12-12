"""GET /data-quality: rule checks over the live data (see app/services/data_quality.py).

Read-only. ADMIN, MANAGER and ANALYST can run it: it reviews data across the
whole business, which is not part of the SALES role's work.
"""
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.permissions import require_role
from app.db.session import get_db
from app.schemas.common import APIResponse
from app.services import data_quality

router = APIRouter(prefix="/data-quality", tags=["Data quality"])


@router.get("", response_model=APIResponse)
def get_data_quality(
    entity: Literal[data_quality.ENTITIES] | None = Query(default=None, description="Only the checks for this entity"),
    current_user: dict = Depends(require_role("ADMIN", "MANAGER", "ANALYST")),
    db: Session = Depends(get_db),
):
    return APIResponse(message="Data quality report generated", data=data_quality.report(db, entity))
