
from fastapi import FastAPI

from app.core.config import settings
from app.api.router import api_router

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.exceptions import NexaSalesException

app = FastAPI(
    title=settings.APP_NAME,
    description="Enterprise Sales Intelligence Platform API",
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
)

@app.exception_handler(NexaSalesException)
async def nexasales_exception_handler(
    request: Request,
    exc: NexaSalesException,
):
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


@app.get("/test-error")
def test_error():
    from app.core.exceptions import ResourceNotFoundException
    raise ResourceNotFoundException("Customer not found")