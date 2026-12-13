
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlalchemy.exc import (
    DataError,
    IntegrityError,
    OperationalError,
    SQLAlchemyError,
    TimeoutError as PoolTimeoutError,
)

from app.core.config import settings
from app.core.exceptions import NexaSalesException
from app.core.logging import logger, setup_logging
from app.core.observability import RequestContextMiddleware
from app.core.security_headers import SecurityHeadersMiddleware
from app.api.router import api_router
from app.db.session import check_database_connection, engine


setup_logging()
logger.info("NexaSales API application initialized")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Code before `yield` runs once at startup, code after it once at shutdown.
    if await run_in_threadpool(check_database_connection):
        logger.info("Database connection OK (%s)", settings.database_url_safe)
    else:
        # Start anyway so /health keeps answering; database-backed requests
        # return 503 until the database is reachable.
        logger.warning("Database unavailable at startup (%s)", settings.database_url_safe)
    logger.info(
        "NexaSales API started successfully (version %s, environment %s, log format %s)",
        settings.APP_VERSION,
        settings.APP_ENV,
        settings.LOG_FORMAT,
    )
    yield
    engine.dispose()
    logger.info("NexaSales API shutting down")


app = FastAPI(
    title=settings.APP_NAME,
    description="Enterprise Sales Intelligence Platform API",
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
    lifespan=lifespan,
)

# Request id, access log and metrics for every request (app.core.observability).
app.add_middleware(RequestContextMiddleware)
# Security headers on every response (app.core.security_headers).
app.add_middleware(SecurityHeadersMiddleware)


@app.exception_handler(NexaSalesException)
async def nexasales_exception_handler(
    request: Request,
    exc: NexaSalesException,
):
    logger.error("Application error: %s", exc.message)

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "message": exc.message,
            "data": None,
        },
    )


def _error(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"success": False, "message": message, "data": None},
    )


# Database errors. Only the exception class is logged: driver messages can
# include connection details, and responses never include internals.
@app.exception_handler(OperationalError)
@app.exception_handler(PoolTimeoutError)
async def database_unavailable_handler(request: Request, exc: Exception):
    logger.error("Database unavailable during %s %s: %s", request.method, request.url.path, type(exc).__name__)
    return _error(503, "Database is temporarily unavailable. Please try again later.")


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    logger.warning("Integrity error during %s %s: %s", request.method, request.url.path, getattr(exc.orig, "sqlstate", None))
    return _error(409, "The request conflicts with existing data")


@app.exception_handler(DataError)
async def data_error_handler(request: Request, exc: DataError):
    logger.warning("Invalid data during %s %s: %s", request.method, request.url.path, getattr(exc.orig, "sqlstate", None))
    return _error(422, "The request contains a value the database cannot store")


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, exc: SQLAlchemyError):
    logger.error("Database error during %s %s: %s", request.method, request.url.path, type(exc).__name__)
    return _error(500, "An unexpected database error occurred")


@app.get("/")
def root():
    return {
        "message": "Welcome to NexaSales API",
        "status": "running",
    }


app.include_router(
    api_router,
    prefix=settings.API_V1_PREFIX,
)
