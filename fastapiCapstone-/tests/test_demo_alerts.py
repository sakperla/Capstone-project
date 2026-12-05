from datetime import datetime, timezone
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.database import Base, get_session
from app.auth import get_current_user
from app.db.models import AlertRow, DeviceRow, UserRow
from app.main import app
from scripts.demo_alerts import DEMO_MESSAGES


def run_demo(directory: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
	environment = os.environ.copy()
	environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
	environment["PYTHONDONTWRITEBYTECODE"] = "1"
	return subprocess.run(
		[sys.executable, "-m", "scripts.demo_alerts", *args],
		cwd=directory,
		env=environment,
		capture_output=True,
		text=True,
		check=check,
	)


def test_seed_repeat_cleanup_and_analytics(tmp_path):
	path = tmp_path / "netpulse.db"
	engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
	Base.metadata.create_all(engine)
	factory = sessionmaker(bind=engine)
	try:
		with factory() as session:
			session.add_all([
				DeviceRow(device_id="r1", name="Router", device_type="router", ip_address="192.0.2.1", status="online"),
				DeviceRow(device_id="s1", name="Switch", device_type="switch", ip_address="192.0.2.2", status="offline"),
				DeviceRow(device_id="s2", name="Server", device_type="server", ip_address="192.0.2.3", status="online"),
				AlertRow(device_id="r1", message="Existing alert", timestamp=datetime(2020, 1, 1, tzinfo=timezone.utc)),
				AlertRow(device_id="r1", message="[NetPulse DEMO alert analytics 1] unrelated", timestamp=datetime(2020, 1, 1, tzinfo=timezone.utc)),
			])
			session.commit()

		first = run_demo(tmp_path, "seed", "--device-id", "r1", "--other-device-id", "s1")
		assert "Inserted: 3; skipped: 0" in first.stdout
		assert re.search(r"demo alert IDs: \[\d+, \d+, \d+\]", first.stdout)
		backup = Path(first.stdout.splitlines()[0].removeprefix("Backup: "))
		with sqlite3.connect(backup) as db:
			assert db.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 2
		second = run_demo(tmp_path, "seed", "--device-id", "r1", "--other-device-id", "s1")
		assert "Inserted: 0; skipped: 3" in second.stdout
		assert first.stdout.split("demo alert IDs: ")[1] == second.stdout.split("demo alert IDs: ")[1]

		def override_session():
			with factory() as session:
				try:
					yield session
					session.commit()
				except BaseException:
					session.rollback()
					raise

		app.dependency_overrides[get_session] = override_session
		app.dependency_overrides[get_current_user] = lambda: UserRow(username="test-viewer", hashed_password="unused", role="viewer", is_active=True)
		try:
			response = TestClient(app).get("/analytics/devices", headers={"X-Request-ID": "demo-analytics"})
			assert response.status_code == 200
			assert response.headers["X-Request-ID"] == "demo-analytics"
			analytics = response.json()
			assert analytics["total_alerts"] == 5
			assert analytics["alert_counts_per_device"] == [
				{"device_id": "r1", "alert_count": 4},
				{"device_id": "s1", "alert_count": 1},
				{"device_id": "s2", "alert_count": 0},
			]
			assert analytics["repeated_alert_devices"] == [{"device_id": "r1", "alert_count": 4}]
			assert {alert["message"] for alert in analytics["latest_alerts"]} == {DEMO_MESSAGES[1], DEMO_MESSAGES[2]}
		finally:
			app.dependency_overrides.clear()

		conflict = run_demo(tmp_path, "seed", "--device-id", "s1", check=False)
		assert conflict.returncode != 0
		assert "different device" in conflict.stderr
		assert "Removed 3 demo alerts" in run_demo(tmp_path, "cleanup").stdout
		assert "Removed 0 demo alerts" in run_demo(tmp_path, "cleanup").stdout
		with factory() as session:
			assert [alert.message for alert in session.scalars(select(AlertRow).order_by(AlertRow.id))] == [
				"Existing alert", "[NetPulse DEMO alert analytics 1] unrelated",
			]
			devices = session.scalars(select(DeviceRow).order_by(DeviceRow.device_id)).all()
			assert [(d.device_id, d.status) for d in devices] == [("r1", "online"), ("s1", "offline"), ("s2", "online")]
	finally:
		engine.dispose()


def test_missing_device_and_database_fail_without_creating_data(tmp_path):
	missing = run_demo(tmp_path, "seed", "--device-id", "missing", check=False)
	assert missing.returncode != 0
	assert not (tmp_path / "netpulse.db").exists()
	engine = create_engine(f"sqlite:///{tmp_path / 'netpulse.db'}")
	try:
		Base.metadata.create_all(engine)
		missing = run_demo(tmp_path, "seed", "--device-id", "missing", check=False)
		assert missing.returncode != 0
		assert "Device not found" in missing.stderr
		with Session(engine) as session:
			assert session.scalars(select(AlertRow)).all() == []
	finally:
		engine.dispose()
