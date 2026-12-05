from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session, sessionmaker

from app.db import database
from app.db.database import Base
from app.db.models import AlertRow, DeviceRow, UserRow
from app.main import app
from app.security import verify_password
from scripts import seed_users


@pytest.fixture
def seed_setup(tmp_path, monkeypatch):
	engine = create_engine(f"sqlite:///{tmp_path / 'seed.db'}")
	monkeypatch.setattr(database, "engine", engine)
	monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
	monkeypatch.setattr(seed_users, "ENV_FILE", tmp_path / ".env")
	yield engine, tmp_path / ".env"
	engine.dispose()


def test_seed_twice_preserves_existing_users_and_inventory(seed_setup, capsys):
	engine, env_file = seed_setup
	Base.metadata.create_all(engine)
	with Session(engine) as session:
		session.add(DeviceRow(device_id="r1", name="Router", device_type="router", ip_address="192.0.2.1", status="offline"))
		session.add(AlertRow(device_id="r1", message="Offline", timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc)))
		session.commit()
	env_file.write_text("DEMO_ADMIN_PASSWORD=first-test-password\nDEMO_VIEWER_PASSWORD=second-test-password\n")
	seed_users.main()
	assert "Inserted: 2; skipped: 0" in capsys.readouterr().out
	with Session(engine) as session:
		users = session.scalars(select(UserRow).order_by(UserRow.username)).all()
		assert [(u.username, u.role, u.is_active) for u in users] == [
			("demo-admin", "admin", True), ("demo-viewer", "viewer", True),
		]
		assert verify_password("first-test-password", users[0].hashed_password)
		assert verify_password("second-test-password", users[1].hashed_password)
		initial = [(u.id, u.hashed_password, u.role, u.is_active, u.created_at) for u in users]
	env_file.write_text("DEMO_ADMIN_PASSWORD=changed-admin-password\nDEMO_VIEWER_PASSWORD=changed-viewer-password\n")
	seed_users.main()
	output = capsys.readouterr()
	assert "Inserted: 0; skipped: 2" in output.out
	assert "password" not in output.out.lower()
	assert not output.err
	with Session(engine) as session:
		users = session.scalars(select(UserRow).order_by(UserRow.username)).all()
		assert [(u.id, u.hashed_password, u.role, u.is_active, u.created_at) for u in users] == initial
		assert session.get(DeviceRow, "r1").status == "offline"
		assert session.scalar(select(AlertRow)).message == "Offline"


@pytest.mark.parametrize("content", [
	"", "DEMO_ADMIN_PASSWORD=short\nDEMO_VIEWER_PASSWORD=second-test-password\n",
	"DEMO_ADMIN_PASSWORD=replace-with-a-local-admin-password\nDEMO_VIEWER_PASSWORD=second-test-password\n",
	"DEMO_ADMIN_PASSWORD=first-test-password\nDEMO_VIEWER_PASSWORD=first-test-password\n",
])
def test_invalid_configuration_fails_before_database_writes(seed_setup, content):
	engine, env_file = seed_setup
	env_file.write_text(content)
	with pytest.raises(SystemExit) as error:
		seed_users.main()
	assert "first-test-password" not in str(error.value)
	assert "second-test-password" not in str(error.value)
	assert inspect(engine).get_table_names() == []


def test_missing_env_fails_before_database_writes(seed_setup):
	engine, _ = seed_setup
	with pytest.raises(SystemExit, match="Set the demo passwords"):
		seed_users.main()
	assert inspect(engine).get_table_names() == []


def test_existing_username_is_never_overwritten(seed_setup, capsys):
	engine, env_file = seed_setup
	Base.metadata.create_all(engine)
	with Session(engine) as session:
		session.add(UserRow(username="demo-admin", hashed_password="existing-hash", role="viewer", is_active=False))
		session.commit()
	env_file.write_text("DEMO_ADMIN_PASSWORD=first-test-password\nDEMO_VIEWER_PASSWORD=second-test-password\n")
	seed_users.main()
	assert "Inserted: 1; skipped: 1" in capsys.readouterr().out
	with Session(engine) as session:
		existing = session.scalar(select(UserRow).where(UserRow.username == "demo-admin"))
		assert (existing.hashed_password, existing.role, existing.is_active) == ("existing-hash", "viewer", False)


def test_seeded_users_can_login_and_enforce_roles(seed_setup):
	engine, env_file = seed_setup
	env_file.write_text("DEMO_ADMIN_PASSWORD=first-test-password\nDEMO_VIEWER_PASSWORD=second-test-password\n")
	seed_users.main()
	client = TestClient(app)
	headers = {}
	for username, password, role in (
		("demo-admin", "first-test-password", "admin"),
		("demo-viewer", "second-test-password", "viewer"),
	):
		login = client.post("/auth/login", json={"username": username, "password": password})
		assert login.status_code == 200
		headers[role] = {"Authorization": f"Bearer {login.json()['access_token']}"}
		profile = client.get("/auth/me", headers=headers[role])
		assert profile.status_code == 200
		assert profile.json()["username"] == username
		assert profile.json()["role"] == role
		assert set(profile.json()) == {"id", "username", "role", "is_active", "created_at"}
	assert client.get("/auth/me").status_code == 401
	assert client.get("/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
	device = {"device_id": "r1", "name": "Router", "device_type": "router", "ip_address": "192.0.2.1"}
	assert client.post("/devices", json=device, headers=headers["viewer"]).status_code == 403
	assert client.post("/devices", json=device, headers=headers["admin"]).status_code == 201
	assert client.patch("/devices/r1/status", json={"status": "offline"}, headers=headers["viewer"]).status_code == 403
	assert client.patch("/devices/r1/status", json={"status": "offline"}, headers=headers["admin"]).status_code == 200
	with Session(engine) as session:
		assert session.get(DeviceRow, "r1").status == "offline"
		assert len(session.scalars(select(AlertRow)).all()) == 1
