import asyncio
from datetime import datetime, timedelta, timezone
import json

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import main
from app.db.models import AlertRow, DeviceRow, UserRow
from app.schemas import LoginRequest, TokenResponse, UserResponse


@pytest.fixture
def engine(tmp_path):
	engine = create_engine(f"sqlite:///{tmp_path / 'users.db'}")
	yield engine
	engine.dispose()


def test_startup_adds_users_without_changing_existing_data(engine, monkeypatch):
	DeviceRow.__table__.create(engine)
	AlertRow.__table__.create(engine)
	timestamp = datetime(2020, 1, 1, tzinfo=timezone.utc)
	with Session(engine) as session:
		session.add(DeviceRow(
			device_id="router-1", name="Router", device_type="router",
			ip_address="192.0.2.1", status="offline",
		))
		session.add(AlertRow(device_id="router-1", message="Offline", timestamp=timestamp))
		session.commit()

	monkeypatch.setattr(main, "engine", engine)

	async def startup():
		async with main.app.router.lifespan_context(main.app):
			pass

	asyncio.run(startup())
	asyncio.run(startup())
	assert set(inspect(engine).get_table_names()) == {"devices", "alerts", "users"}
	with Session(engine) as session:
		device = session.get(DeviceRow, "router-1")
		assert (device.device_id, device.name, device.device_type, device.ip_address, device.status) == (
			"router-1", "Router", "router", "192.0.2.1", "offline",
		)
		alert = session.scalar(select(AlertRow))
		assert (alert.id, alert.device_id, alert.message, alert.timestamp) == (1, "router-1", "Offline", timestamp)
		assert len(session.scalars(select(DeviceRow)).all()) == 1
		assert len(session.scalars(select(AlertRow)).all()) == 1
		assert session.scalars(select(UserRow)).all() == []


def test_username_is_unique_and_indexed(engine):
	UserRow.__table__.create(engine)
	indexes = inspect(engine).get_indexes("users")
	assert any(index["unique"] and index["column_names"] == ["username"] for index in indexes)
	with Session(engine) as session:
		session.add(UserRow(username="alice", hashed_password="hash-one", role="admin"))
		session.commit()
		session.add(UserRow(username="alice", hashed_password="hash-two", role="viewer"))
		with pytest.raises(IntegrityError):
			session.commit()
		session.rollback()
		assert len(session.scalars(select(UserRow)).all()) == 1


@pytest.mark.parametrize("role", ["admin", "viewer"])
def test_user_defaults_and_utc_timestamp(engine, role):
	UserRow.__table__.create(engine)
	before = datetime.now(timezone.utc)
	with Session(engine) as session:
		session.add(UserRow(username=role, hashed_password="hash", role=role))
		session.commit()
		session.expire_all()
		user = session.scalar(select(UserRow))
		assert user.is_active is True
		assert user.created_at.utcoffset() == timedelta(0)
		assert before <= user.created_at <= datetime.now(timezone.utc)


def test_invalid_role_is_rejected_by_database(engine):
	UserRow.__table__.create(engine)
	with Session(engine) as session:
		session.add(UserRow(username="alice", hashed_password="hash", role="owner"))
		with pytest.raises(IntegrityError):
			session.commit()
		session.rollback()


def test_user_response_never_includes_password_hash(engine):
	UserRow.__table__.create(engine)
	with Session(engine) as session:
		user = UserRow(username="alice", hashed_password="stored-hash", role="viewer")
		session.add(user)
		session.commit()
		response = UserResponse.model_validate(user)
		assert set(response.model_dump()) == {"id", "username", "role", "is_active", "created_at"}
		assert "stored-hash" not in response.model_dump_json()
		assert "hashed_password" not in UserResponse.model_json_schema()["properties"]
		assert "password" not in UserResponse.model_json_schema()["properties"]


def test_login_and_token_schemas():
	login = LoginRequest(username="alice", password="example-password")
	assert login.password.get_secret_value() == "example-password"
	assert "example-password" not in repr(login)
	assert "example-password" not in login.model_dump_json()
	with pytest.raises(ValidationError):
		LoginRequest(username="alice", password="")
	with pytest.raises(ValidationError):
		LoginRequest(username="", password="example-password")
	assert json.loads(TokenResponse(access_token="example-token").model_dump_json()) == {
		"access_token": "example-token", "token_type": "bearer",
	}
	with pytest.raises(ValidationError):
		TokenResponse(access_token="example-token", token_type="other")
