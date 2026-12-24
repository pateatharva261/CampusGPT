"""Run with python -m uvicorn app.main:app."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pymongo.errors import PyMongoError

from .api import auth, college_admin, student, super_admin
from .core.config import cors_origins
from .core.database import connect
from .core.security import jwt_secret


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.key = jwt_secret()
    # PyMuPDF must not process multiple documents concurrently in one process.
    app.state.ingestion_lock = asyncio.Lock()
    app.state.status_lock = asyncio.Lock()
    async with connect() as db:
        app.state.db = db
        yield


def configure_cors(application: FastAPI) -> None:
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type"],
    )


app = FastAPI(title="CampusGPT", lifespan=lifespan)
configure_cors(app)


@app.get("/health", tags=["Operations"])
async def health():
    return {"status": "ok"}


for router in (
    auth.router, auth.colleges, super_admin.router, college_admin.router,
    college_admin.roster, college_admin.uploads, student.router,
):
    app.include_router(router, prefix="/api")
    # Legacy clients use the unprefixed routes.
    app.include_router(router, include_in_schema=False)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if request.scope.get("endpoint") is auth.register_student and any(
        error["loc"] == ("body", "department") for error in exc.errors()
    ):
        return JSONResponse(status_code=400, content={"detail": "Select an academic department."})
    # Omit raw input because a malformed request can contain a password.
    errors = [{key: error[key] for key in ("loc", "msg", "type")} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(PyMongoError)
async def database_error(request: Request, exc: PyMongoError):
    return JSONResponse(status_code=503, content={"detail": "Database operation failed."})
