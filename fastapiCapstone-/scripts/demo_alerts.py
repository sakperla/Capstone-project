import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from uuid import uuid4

from sqlalchemy import select

from app.db.database import SessionLocal, engine
from app.db.models import AlertRow, DeviceRow


DEMO_MESSAGES = (
	"[NetPulse DEMO alert analytics 1] First simulated alert",
	"[NetPulse DEMO alert analytics 2] Repeated simulated alert",
	"[NetPulse DEMO alert analytics 3] Additional simulated alert",
)


def backup_database() -> Path:
	database = engine.url.database
	if engine.dialect.name != "sqlite" or not database or database == ":memory:":
		raise RuntimeError("Demo alerts require the existing file-based SQLite database.")
	path = Path(database).resolve()
	if not path.is_file():
		raise FileNotFoundError(f"Database does not exist: {path}")
	backup_path = path.with_name(f"{path.name}-demo-backup-{uuid4().hex}")
	with backup_path.open("xb"):
		pass
	with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as source:
		with sqlite3.connect(backup_path) as backup:
			source.backup(backup)
			if backup.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
				raise RuntimeError(f"Backup integrity check failed: {backup_path}")
	return backup_path


def main() -> None:
	parser = argparse.ArgumentParser(description="Seed or clean up marked demo analytics alerts.")
	commands = parser.add_subparsers(dest="command", required=True)
	seed = commands.add_parser("seed")
	seed.add_argument("--device-id", required=True, help="Existing device to receive two demo alerts.")
	seed.add_argument("--other-device-id", help="Optional second existing device to receive one alert.")
	commands.add_parser("cleanup")
	args = parser.parse_args()

	backup_path = backup_database()
	print(f"Backup: {backup_path}", flush=True)
	with SessionLocal() as session:
		session.connection().exec_driver_sql("BEGIN IMMEDIATE")
		existing = session.scalars(
			select(AlertRow).where(AlertRow.message.in_(DEMO_MESSAGES)).order_by(AlertRow.id)
		).all()

		if args.command == "cleanup":
			ids = [alert.id for alert in existing]
			for alert in existing:
				session.delete(alert)
			session.commit()
			print(f"Removed {len(ids)} demo alerts; IDs: {ids}")
			return

		device_ids = [args.device_id] * 2
		if args.other_device_id:
			if args.other_device_id == args.device_id:
				raise ValueError("The second device must differ from the first.")
			device_ids.append(args.other_device_id)
		for device_id in set(device_ids):
			if session.get(DeviceRow, device_id) is None:
				raise ValueError(f"Device not found: {device_id}")

		by_message = {}
		for alert in existing:
			if alert.message in by_message:
				raise RuntimeError(f"Multiple alerts use the same demo marker: {alert.message}")
			by_message[alert.message] = alert

		now = datetime.now(timezone.utc)
		inserted = 0
		selected = []
		for index, device_id in enumerate(device_ids):
			message = DEMO_MESSAGES[index]
			alert = by_message.get(message)
			if alert is not None:
				if alert.device_id != device_id:
					raise ValueError(f"Demo marker already belongs to a different device: {message}")
			else:
				alert = AlertRow(device_id=device_id, message=message, timestamp=now - timedelta(minutes=len(device_ids) - index))
				session.add(alert)
				inserted += 1
			selected.append(alert)
		session.flush()
		ids = [alert.id for alert in selected]
		session.commit()
		print(f"Inserted: {inserted}; skipped: {len(selected) - inserted}; demo alert IDs: {ids}")


if __name__ == "__main__":
	main()
