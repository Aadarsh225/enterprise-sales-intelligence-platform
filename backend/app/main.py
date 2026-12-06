
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.exceptions import NexaSalesException
from app.core.logging import logger, setup_logging
from app.api.router import api_router


setup_logging()
logger.info("NexaSales API application initialized")


app = FastAPI(
    title=settings.APP_NAME,
    description="Enterprise Sales Intelligence Platform API",
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
)


@app.on_event("startup")
async def startup_event():
    logger.info("NexaSales API started successfully")


@app.on_event("shutdown")
async def shutdown_event():
    logger.info("NexaSales API shutting down")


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
