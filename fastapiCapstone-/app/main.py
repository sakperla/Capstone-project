from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import re

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import structlog

import app.db.models
from app.db.database import Base, engine, get_session
from app.logging_config import configure_logging
from app.middleware.request_id import request_id_middleware
from app.routes.analytics import router as analytics_router
from app.routes.alerts import router as alerts_router
from app.routes.devices import router as devices_router
from app.routes.health import router as health_router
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
	allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
	allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
	allow_headers=["Content-Type", "X-Request-ID"],
	expose_headers=["X-Request-ID"],
)
app.middleware("http")(request_id_middleware)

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


app.include_router(devices_router)
app.include_router(alerts_router)
app.include_router(health_router)
app.include_router(analytics_router)
