from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.db import database
from app.auth import get_current_user
from app.db.models import AlertRow, DeviceRow, UserRow
from app.main import app
from app.repositories.analytics_repository import SQLAlchemyAnalyticsRepository


@pytest.fixture
def analytics_engine(tmp_path, monkeypatch):
	engine = create_engine(
		f"sqlite:///{(tmp_path / 'analytics.db').as_posix()}",
		connect_args={"check_same_thread": False},
	)
	database.Base.metadata.create_all(bind=engine)
	monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
	monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: UserRow(username="test-viewer", hashed_password="unused", role="viewer", is_active=True))
	yield engine
	engine.dispose()


def test_empty_analytics_repository_and_endpoint(analytics_engine):
	with Session(analytics_engine) as session:
		result = SQLAlchemyAnalyticsRepository(session).get_device_analytics()
		assert result.model_dump() == {
			"total_devices": 0,
			"online_devices": 0,
			"offline_devices": 0,
			"online_network_devices": 0,
			"counts_by_type_and_status": [],
			"total_alerts": 0,
			"alert_counts_per_device": [],
			"repeated_alert_devices": [],
			"latest_alerts": [],
		}

	response = TestClient(app).get("/analytics/devices", headers={"X-Request-ID": "analytics-empty"})
	assert response.status_code == 200
	assert response.headers["X-Request-ID"] == "analytics-empty"
	assert response.json() == result.model_dump(mode="json")


def test_analytics_grouping_joins_and_latest_are_read_only(analytics_engine):
	with Session(analytics_engine) as session:
		session.add_all([
			DeviceRow(device_id="r1", name="Router", device_type="router", ip_address="192.0.2.1", status="online"),
			DeviceRow(device_id="r2", name="Router 2", device_type="router", ip_address="192.0.2.2", status="offline"),
			DeviceRow(device_id="s1", name="Switch", device_type="switch", ip_address="192.0.2.3", status="online"),
			DeviceRow(device_id="srv", name="Server", device_type="server", ip_address="192.0.2.4", status="online"),
		])
		session.add_all([
			AlertRow(device_id="r1", message="old", timestamp=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)),
			AlertRow(device_id="r1", message="latest", timestamp=datetime(2026, 1, 1, 14, 0, tzinfo=timezone.utc)),
			AlertRow(device_id="r1", message="same instant later id", timestamp=datetime(2026, 1, 1, 16, 0, tzinfo=timezone(timedelta(hours=2)))),
			AlertRow(device_id="r2", message="other", timestamp=datetime(2026, 1, 2, 0, 0)),
			AlertRow(device_id="orphan", message="orphan", timestamp=datetime(2026, 1, 3, 0, 0, tzinfo=timezone.utc)),
		])
		session.commit()

	statements = []

	def track_sql(connection, cursor, statement, parameters, context, executemany):
		statements.append(statement.strip().upper())

	event.listen(analytics_engine, "before_cursor_execute", track_sql)
	try:
		response = TestClient(app).get("/analytics/devices", headers={"X-Request-ID": "analytics-check"})
	finally:
		event.remove(analytics_engine, "before_cursor_execute", track_sql)

	assert response.status_code == 200
	assert response.headers["X-Request-ID"] == "analytics-check"
	assert statements and all(statement.startswith("SELECT") for statement in statements)
	body = response.json()
	assert body["total_devices"] == 4
	assert body["online_devices"] == 3
	assert body["offline_devices"] == 1
	assert body["online_network_devices"] == 2
	assert body["counts_by_type_and_status"] == [
		{"device_type": "router", "status": "offline", "count": 1},
		{"device_type": "router", "status": "online", "count": 1},
		{"device_type": "server", "status": "online", "count": 1},
		{"device_type": "switch", "status": "online", "count": 1},
	]
	assert body["total_alerts"] == 5
	assert body["alert_counts_per_device"] == [
		{"device_id": "r1", "alert_count": 3},
		{"device_id": "r2", "alert_count": 1},
		{"device_id": "s1", "alert_count": 0},
		{"device_id": "srv", "alert_count": 0},
	]
	assert body["repeated_alert_devices"] == [{"device_id": "r1", "alert_count": 3}]
	assert [(item["device_id"], item["message"]) for item in body["latest_alerts"]] == [
		("r2", "other"),
		("r1", "same instant later id"),
	]

	with Session(analytics_engine) as session:
		assert len(session.scalars(select(DeviceRow)).all()) == 4
		assert len(session.scalars(select(AlertRow)).all()) == 5


def test_latest_alert_preserves_submillisecond_timestamp_order(analytics_engine):
	with Session(analytics_engine) as session:
		session.add(DeviceRow(device_id="r1", name="Router", device_type="router", ip_address="192.0.2.1", status="online"))
		session.add_all([
			AlertRow(device_id="r1", message="newer", timestamp=datetime(2026, 1, 1, 12, 0, 0, 200, tzinfo=timezone.utc)),
			AlertRow(device_id="r1", message="older", timestamp=datetime(2026, 1, 1, 12, 0, 0, 100, tzinfo=timezone.utc)),
		])
		session.commit()
		result = SQLAlchemyAnalyticsRepository(session).get_device_analytics()
		assert [alert.message for alert in result.latest_alerts] == ["newer"]
