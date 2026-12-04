from contextlib import contextmanager
from uuid import uuid4

from app.db.database import Base, engine, get_session
from app.models import DeviceCreate, DeviceStatus, DeviceType
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService


SEED_DEVICES: tuple[tuple[str, DeviceType, str, DeviceStatus], ...] = (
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
)


def main() -> None:
	Base.metadata.create_all(bind=engine)
	inserted = 0
	skipped = 0
	with contextmanager(get_session)() as session:
		service = DeviceService(SQLAlchemyDeviceRepository(session))
		existing_devices = service.list()
		names = {device.name for device in existing_devices}
		addresses = {str(device.ip_address) for device in existing_devices}
		for name, device_type, ip_address, status in SEED_DEVICES:
			if name in names or ip_address in addresses:
				skipped += 1
				continue
			service.register(DeviceCreate(
				device_id=f"seed-{uuid4().hex}",
				name=name,
				device_type=device_type,
				ip_address=ip_address,
				status=status,
			))
			names.add(name)
			addresses.add(ip_address)
			inserted += 1
	print(f"Inserted: {inserted}; skipped: {skipped}")


if __name__ == "__main__":
	main()
