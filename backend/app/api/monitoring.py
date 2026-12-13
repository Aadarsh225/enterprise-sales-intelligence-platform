"""Operational monitoring (Day 25): request metrics and service status.

ADMIN only. The numbers come from app.core.observability and describe the
answering worker process since it started; nothing here reads business data.
"""
import platform

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.observability import metrics
from app.core.permissions import require_role
from app.db.session import check_database_connection, engine
from app.schemas.common import APIResponse

router = APIRouter(prefix="/monitoring", tags=["Monitoring"])

admins = require_role("ADMIN")


def _pool_status() -> dict:
    pool = engine.pool
    status = {"class": type(pool).__name__}
    # QueuePool reports usage; other pool classes may not.
    for name in ("size", "checkedin", "checkedout", "overflow"):
        method = getattr(pool, name, None)
        if callable(method):
            status[name] = method()
    # QueuePool counts overflow from -size upwards; report connections
    # opened beyond the pool size, which is never negative.
    if "overflow" in status:
        status["overflow"] = max(status["overflow"], 0)
    return status


@router.get("/metrics", response_model=APIResponse)
async def get_metrics(current_user: dict = Depends(admins)):
    database_ok = await run_in_threadpool(check_database_connection)
    return APIResponse(
        message="Monitoring metrics retrieved",
        data={
            "service": {
                "name": settings.APP_NAME,
                "version": settings.APP_VERSION,
                "environment": settings.APP_ENV,
                "python": platform.python_version(),
            },
            "database": {
                "status": "connected" if database_ok else "unavailable",
                "pool": _pool_status(),
            },
            "requests": metrics.snapshot(),
        },
    )
