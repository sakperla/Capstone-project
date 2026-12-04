import os
from pathlib import Path
import subprocess
import sys

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.database import Base
from app.db.models import AlertRow, DeviceRow


EXPECTED_DEVICES = {
	("Cisco-Core-Router-01", "router", "192.168.60.11", "online"),
	("Branch-Router-02", "router", "192.168.60.12", "offline"),
	("Office-Router-03", "router", "192.168.60.13", "online"),
	("Edge-Router-04", "router", "192.168.60.14", "online"),
	("Lab-Router-05", "router", "192.168.60.15", "offline"),
	("Cisco-Edge-Switch-01", "switch", "10.20.60.21", "online"),
	("Floor-Switch-02", "switch", "10.20.60.22", "online"),
	("Branch-Switch-03", "switch", "10.20.60.23", "offline"),
	("Lab-Switch-04", "switch", "10.20.60.24", "online"),
	("Access-Switch-05", "switch", "10.20.60.25", "online"),
	("App-Server-01", "server", "172.16.60.31", "online"),
	("Database-Server-02", "server", "172.16.60.32", "online"),
	("Backup-Server-03", "server", "172.16.60.33", "offline"),
	("File-Server-04", "server", "172.16.60.34", "online"),
	("Monitoring-Server-05", "server", "172.16.60.35", "online"),
}


def run_seed(directory: Path) -> str:
	environment = os.environ.copy()
	environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
	environment["PYTHONDONTWRITEBYTECODE"] = "1"
	result = subprocess.run(
		[sys.executable, "-m", "scripts.seed_devices"],
		cwd=directory,
		env=environment,
		capture_output=True,
		text=True,
		check=True,
	)
	return result.stdout


def test_seed_exact_dataset_and_repeat_run(tmp_path):
	assert "Inserted: 15; skipped: 0" in run_seed(tmp_path)
	engine = create_engine(f"sqlite:///{tmp_path / 'netpulse.db'}")
	try:
		with Session(engine) as session:
			devices = session.scalars(select(DeviceRow)).all()
			assert {(d.name, d.device_type, d.ip_address, d.status) for d in devices} == EXPECTED_DEVICES
			assert len({d.device_id for d in devices}) == 15
			assert session.scalars(select(AlertRow)).all() == []
			original_ids = {d.name: d.device_id for d in devices}

		assert "Inserted: 0; skipped: 15" in run_seed(tmp_path)
		with Session(engine) as session:
			devices = session.scalars(select(DeviceRow)).all()
			assert len(devices) == 15
			assert {d.name: d.device_id for d in devices} == original_ids
	finally:
		engine.dispose()


def test_seed_skips_existing_name_or_ip_without_changing_records(tmp_path):
	engine = create_engine(f"sqlite:///{tmp_path / 'netpulse.db'}")
	try:
		Base.metadata.create_all(bind=engine)
		with Session(engine) as session:
			session.add_all([
				DeviceRow(device_id="existing-name", name="Cisco-Core-Router-01", device_type="server", ip_address="203.0.113.1", status="offline"),
				DeviceRow(device_id="existing-ip", name="Other device", device_type="server", ip_address="192.168.60.12", status="online"),
			])
			session.commit()

		assert "Inserted: 13; skipped: 2" in run_seed(tmp_path)
		assert "Inserted: 0; skipped: 15" in run_seed(tmp_path)
		with Session(engine) as session:
			devices = session.scalars(select(DeviceRow)).all()
			assert len(devices) == 15
			existing_name = session.get(DeviceRow, "existing-name")
			existing_ip = session.get(DeviceRow, "existing-ip")
			assert (existing_name.name, existing_name.device_type, existing_name.ip_address, existing_name.status) == (
				"Cisco-Core-Router-01", "server", "203.0.113.1", "offline",
			)
			assert (existing_ip.name, existing_ip.device_type, existing_ip.ip_address, existing_ip.status) == (
				"Other device", "server", "192.168.60.12", "online",
			)
			assert session.scalars(select(AlertRow)).all() == []
	finally:
		engine.dispose()
