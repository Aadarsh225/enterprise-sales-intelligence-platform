
from fastapi import FastAPI

app = FastAPI(
    title="NexaSales API",
    description="Enterprise Sales Intelligence Platform API",
    version="1.0.0",
)


@app.get("/")
def root():
    return {
        "message": "Welcome to NexaSales API",
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "NexaSales API",
    }
