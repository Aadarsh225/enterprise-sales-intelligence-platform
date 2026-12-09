
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db.session import check_database_connection

router = APIRouter()


@router.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "service": "NexaSales API",
    }


@router.get("/health/database", tags=["Health"])
def database_health_check():
    """Report whether PostgreSQL is reachable, without exposing any details."""
    if check_database_connection():
        return {"status": "healthy", "database": "connected"}
    return JSONResponse(
        status_code=503,
        content={"status": "unhealthy", "database": "unavailable"},
    )
