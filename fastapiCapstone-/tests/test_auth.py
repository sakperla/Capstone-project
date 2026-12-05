from datetime import datetime, timedelta, timezone
import os
import stat

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app import config
from app.db.database import Base, get_session
from app.db.models import AlertRow, DeviceRow, UserRow
from app.logging_config import redact_sensitive_fields
from app.main import app
from app.security import DUMMY_HASH, create_access_token, hash_password, verify_password


@pytest.fixture(scope="module")
def password_hash():
	return hash_password("example-test-password")


@pytest.fixture
def auth_db(tmp_path, password_hash):
	engine = create_engine(f"sqlite:///{tmp_path / 'auth.db'}", connect_args={"check_same_thread": False})
	Base.metadata.create_all(engine)
	factory = sessionmaker(bind=engine)
	with factory() as session:
		session.add_all([
			UserRow(username="admin", hashed_password=password_hash, role="admin"),
			UserRow(username="viewer", hashed_password=password_hash, role="viewer"),
			UserRow(username="inactive", hashed_password=password_hash, role="viewer", is_active=False),
			UserRow(username="broken", hashed_password="invalid-hash", role="viewer"),
			DeviceRow(device_id="existing", name="Existing", device_type="router", ip_address="192.0.2.1", status="online"),
		])
		session.commit()

	def override_session():
		with factory() as session:
			try:
				yield session
				session.commit()
			except BaseException:
				session.rollback()
				raise

	app.dependency_overrides[get_session] = override_session
	try:
		yield engine
	finally:
		app.dependency_overrides.pop(get_session, None)
		engine.dispose()


@pytest.fixture
def client(auth_db):
	return TestClient(app)


def login(client, username, password="example-test-password"):
	return client.post("/auth/login", json={"username": username, "password": password})


def authorization(client, username):
	response = login(client, username)
	assert response.status_code == 200
	return {"Authorization": f"Bearer {response.json()['access_token']}"}


def assert_unauthorized(response):
	assert response.status_code == 401
	assert response.json() == {"detail": "Invalid credentials"}
	assert response.headers["WWW-Authenticate"] == "Bearer"


def test_login_and_profile_are_safe(client):
	response = login(client, "admin")
	assert response.status_code == 200
	assert response.json()["token_type"] == "bearer"
	token = response.json()["access_token"]
	claims = jwt.decode(token, config.JWT_SECRET_KEY, algorithms=["HS256"], options={"require": ["sub", "iat", "exp"]})
	assert claims["exp"] - claims["iat"] == 1800
	profile = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
	assert profile.status_code == 200
	assert set(profile.json()) == {"id", "username", "role", "is_active", "created_at"}
	assert profile.json()["username"] == "admin"
	assert "password" not in profile.text


@pytest.mark.parametrize(("username", "password"), [
	("missing", "example-test-password"), ("admin", "wrong"),
	("inactive", "example-test-password"), ("broken", "example-test-password"),
])
def test_invalid_login_is_generic(client, username, password):
	assert_unauthorized(login(client, username, password))


def test_malformed_hash_and_dummy_verification(monkeypatch, client):
	assert not verify_password("password", "invalid-hash")
	assert not verify_password("password", "$argon2id$broken")
	from app.routes import auth
	calls = []
	original = auth.verify_password
	def track(password, password_hash):
		calls.append(password_hash)
		return original(password, password_hash)
	monkeypatch.setattr(auth, "verify_password", track)
	assert_unauthorized(login(client, "missing"))
	assert calls == [DUMMY_HASH]


def test_token_failures(client, auth_db):
	now = datetime.now(timezone.utc)
	with Session(auth_db) as session:
		user = session.scalar(select(UserRow).where(UserRow.username == "viewer"))
		user_id, created_at = user.id, user.created_at
	valid = create_access_token(user_id, created_at)
	claims = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=5), "user_created_at": created_at.isoformat()}
	tokens = [
		"not-a-token",
		jwt.encode({**claims, "exp": now - timedelta(seconds=1)}, config.JWT_SECRET_KEY, algorithm="HS256"),
		jwt.encode(claims, "different-test-secret-that-is-long-enough", algorithm="HS256"),
		jwt.encode({"sub": str(user_id), "iat": now}, config.JWT_SECRET_KEY, algorithm="HS256"),
		jwt.encode({key: value for key, value in claims.items() if key != "iat"}, config.JWT_SECRET_KEY, algorithm="HS256"),
		jwt.encode({key: value for key, value in claims.items() if key != "sub"}, config.JWT_SECRET_KEY, algorithm="HS256"),
		jwt.encode({**claims, "iat": None}, config.JWT_SECRET_KEY, algorithm="HS256"),
		jwt.encode({key: value for key, value in claims.items() if key != "user_created_at"}, config.JWT_SECRET_KEY, algorithm="HS256"),
		jwt.encode({**claims, "sub": "not-an-id"}, config.JWT_SECRET_KEY, algorithm="HS256"),
		jwt.encode(claims, config.JWT_SECRET_KEY, algorithm="HS384"),
		valid + "tampered",
	]
	assert_unauthorized(client.get("/auth/me"))
	assert_unauthorized(client.get("/auth/me", headers={"Authorization": "Basic abc"}))
	for token in tokens:
		assert_unauthorized(client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}))


def test_deleted_user_token_cannot_authenticate_replacement(client, auth_db, password_hash):
	headers = authorization(client, "admin")
	with Session(auth_db) as session:
		user = session.scalar(select(UserRow).where(UserRow.username == "admin"))
		user_id = user.id
		session.delete(user)
		session.commit()
		session.add(UserRow(
			id=user_id, username="replacement", hashed_password=password_hash, role="admin",
			created_at=datetime.now(timezone.utc) + timedelta(seconds=1),
		))
		session.commit()
	assert_unauthorized(client.get("/auth/me", headers=headers))


@pytest.mark.parametrize("change", ["inactive", "deleted", "role"])
def test_current_user_and_role_are_looked_up_each_request(client, auth_db, change):
	headers = authorization(client, "admin")
	with Session(auth_db) as session:
		user = session.scalar(select(UserRow).where(UserRow.username == "admin"))
		if change == "inactive":
			user.is_active = False
		elif change == "deleted":
			session.delete(user)
		else:
			user.role = "viewer"
		session.commit()
	if change == "role":
		assert client.get("/auth/me", headers=headers).json()["role"] == "viewer"
		assert client.patch("/devices/existing/status", headers=headers, json={"status": "offline"}).status_code == 403
	else:
		assert_unauthorized(client.get("/auth/me", headers=headers))


def test_route_permissions_and_probe_are_read_only(client, auth_db):
	admin = authorization(client, "admin")
	viewer = authorization(client, "viewer")
	device = {"device_id": "new-1", "name": "New", "device_type": "switch", "ip_address": "192.0.2.2"}
	for path in ("/devices", "/devices/summary", "/devices/existing", "/devices/existing/probe", "/alerts", "/analytics/devices"):
		assert_unauthorized(client.get(path))
		assert client.get(path, headers=viewer).status_code == 200
		assert client.get(path, headers=admin).status_code == 200
	assert client.post("/devices", json=device, headers=viewer).status_code == 403
	assert client.patch("/devices/existing/status", json={"status": "offline"}, headers=viewer).status_code == 403
	assert_unauthorized(client.post("/devices", json=device))
	assert_unauthorized(client.patch("/devices/existing/status", json={"status": "offline"}))
	with Session(auth_db) as session:
		assert session.get(DeviceRow, "existing").status == "online"
		assert session.scalars(select(AlertRow)).all() == []
	assert client.post("/devices", json=device, headers=admin).status_code == 201
	assert client.patch("/devices/existing/status", json={"status": "offline"}, headers=admin).status_code == 200
	with Session(auth_db) as session:
		assert session.get(DeviceRow, "existing").status == "offline"
		assert len(session.scalars(select(AlertRow)).all()) == 1
	assert client.get("/health").status_code == 200
	assert client.get("/docs").status_code == 200
	assert client.get("/openapi.json").status_code == 200


@pytest.mark.parametrize(("field", "value"), [
	("device_id", ""), ("device_id", "x" * 65), ("device_id", "invalid/name"),
	("name", "x" * 129),
])
def test_validation_bounds(client, field, value):
	device = {"device_id": "valid", "name": "Router", "device_type": "router", "ip_address": "192.0.2.1"}
	device[field] = value
	assert client.post("/devices", json=device, headers=authorization(client, "admin")).status_code == 422
	assert client.get("/devices", params={"search": "x" * 129}, headers=authorization(client, "viewer")).status_code == 422


def test_login_validation_never_echoes_password(client, caplog):
	password = "sensitive-password-" * 100
	response = client.post("/auth/login", json={"username": "", "password": password})
	assert response.status_code == 422
	assert password not in response.text
	assert password not in caplog.text
	assert_unauthorized(login(client, "admin", "unique-wrong-password"))
	assert "unique-wrong-password" not in caplog.text
	assert redact_sensitive_fields(None, "", {"hashed_password": "hash", "access_token": "token"}) == {
		"hashed_password": "***", "access_token": "***",
	}


def test_security_headers_and_cors(client):
	for path in ("/health", "/devices", "/auth/me", "/docs"):
		response = client.get(path)
		assert response.headers["X-Content-Type-Options"] == "nosniff"
		assert response.headers["X-Frame-Options"] == "DENY"
		assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
	for origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
		response = client.options("/devices", headers={
			"Origin": origin, "Access-Control-Request-Method": "POST",
			"Access-Control-Request-Headers": "authorization,content-type,x-request-id",
		})
		assert response.status_code == 200
		assert response.headers["access-control-allow-origin"] == origin
	assert client.options("/devices", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"}).status_code == 400
	assert client.options("/devices", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "DELETE"}).status_code == 400


def test_local_secret_generation_is_persistent_and_private(tmp_path, monkeypatch):
	monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
	monkeypatch.delenv("CORS_ORIGINS", raising=False)
	path = tmp_path / ".env"
	secret, origins = config.load_settings(path)
	assert len(secret) >= 32
	assert stat.S_IMODE(path.stat().st_mode) == 0o600
	assert config.load_settings(path) == (secret, origins)
	assert origins == ["http://localhost:5173", "http://127.0.0.1:5173"]
	assert os.environ.get("JWT_SECRET_KEY") is None


def test_configuration_rejects_bad_secret_and_origin(tmp_path, monkeypatch):
	monkeypatch.setenv("JWT_SECRET_KEY", "short")
	with pytest.raises(ValueError):
		config.load_settings(tmp_path / ".env")
	monkeypatch.setenv("JWT_SECRET_KEY", "x" * 48)
	monkeypatch.setenv("CORS_ORIGINS", "*")
	with pytest.raises(ValueError):
		config.load_settings(tmp_path / ".env")
