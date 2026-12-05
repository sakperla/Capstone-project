from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import re

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import structlog

import app.db.models
from app.db.database import Base, engine, get_session
from app.auth import get_current_user
from app.config import CORS_ORIGINS
from app.logging_config import configure_logging
from app.middleware.request_id import request_id_middleware
from app.routes.analytics import router as analytics_router
from app.routes.alerts import router as alerts_router
from app.routes.devices import router as devices_router
from app.routes.health import router as health_router
from app.routes.auth import router as auth_router
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError

# Configure logging at module load time
configure_logging()

logger = structlog.get_logger(__name__)


def extract_device_id(error_message: str) -> str | None:
	"""Extract device_id from error message if present (safe value only)."""
	match = re.search(r"Device '([a-zA-Z0-9_-]+)'", error_message)
	return match.group(1) if match else None


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
	Base.metadata.create_all(bind=engine)
	yield


app = FastAPI(
	title="Device API",
	lifespan=lifespan,
	dependencies=[Depends(get_session, scope="function")],
)

app.add_middleware(
	CORSMiddleware,
	allow_origins=CORS_ORIGINS,
	allow_methods=["GET", "POST", "PATCH"],
	allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
	expose_headers=["X-Request-ID"],
)
app.middleware("http")(request_id_middleware)


@app.middleware("http")
async def security_headers(request: Request, call_next):
	response = await call_next(request)
	response.headers["X-Content-Type-Options"] = "nosniff"
	response.headers["X-Frame-Options"] = "DENY"
	response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
	return response


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, error: RequestValidationError) -> JSONResponse:
	return JSONResponse(status_code=422, content={"detail": [
		{"type": item["type"], "loc": item["loc"], "msg": item["msg"]}
		for item in error.errors()
	]})


@app.exception_handler(DeviceAlreadyExistsError)
async def device_already_exists_handler(
	request: Request, error: DeviceAlreadyExistsError
) -> JSONResponse:
	device_id = extract_device_id(str(error))
	logger.warning("device_conflict", error_type="DeviceAlreadyExists", device_id=device_id)
	return JSONResponse(status_code=409, content={"detail": str(error)})


@app.exception_handler(DeviceNotFoundError)
async def device_not_found_handler(
	request: Request, error: DeviceNotFoundError
) -> JSONResponse:
	device_id = extract_device_id(str(error))
	logger.warning("device_not_found", error_type="DeviceNotFound", device_id=device_id)
	return JSONResponse(status_code=404, content={"detail": str(error)})


app.include_router(auth_router)
app.include_router(devices_router, dependencies=[Depends(get_current_user)])
app.include_router(alerts_router, dependencies=[Depends(get_current_user)])
app.include_router(health_router)
app.include_router(analytics_router, dependencies=[Depends(get_current_user)])
