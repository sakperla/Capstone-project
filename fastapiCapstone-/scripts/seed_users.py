from contextlib import contextmanager
from pathlib import Path

from dotenv import dotenv_values


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
DEMO_USERS = (
	("demo-admin", "admin", "DEMO_ADMIN_PASSWORD"),
	("demo-viewer", "viewer", "DEMO_VIEWER_PASSWORD"),
)
PLACEHOLDERS = {"replace-with-a-local-admin-password", "replace-with-a-local-viewer-password"}


def main() -> None:
	if not ENV_FILE.is_file():
		raise SystemExit("Set the demo passwords in the backend .env file before running this script.")
	values = dotenv_values(ENV_FILE, interpolate=False)
	passwords = []
	for _, _, key in DEMO_USERS:
		password = values.get(key)
		if password is None or not 12 <= len(password) <= 1024 or not password.strip() or password in PLACEHOLDERS:
			raise SystemExit(f"{key} must be set locally to a non-placeholder password of 12-1024 characters.")
		passwords.append(password)
	if passwords[0] == passwords[1]:
		raise SystemExit("Use different passwords for the demo admin and viewer.")

	from sqlalchemy import select
	from sqlalchemy.dialects.sqlite import insert

	from app.db.database import Base, engine, get_session
	from app.db.models import UserRow
	from app.security import hash_password

	Base.metadata.create_all(bind=engine)
	inserted = 0
	with contextmanager(get_session)() as session:
		for (username, role, _), password in zip(DEMO_USERS, passwords, strict=True):
			if session.scalar(select(UserRow.id).where(UserRow.username == username)) is not None:
				continue
			result = session.execute(
				insert(UserRow).values(
					username=username, hashed_password=hash_password(password),
					role=role, is_active=True,
				).on_conflict_do_nothing(index_elements=["username"])
			)
			inserted += result.rowcount
	print(f"Inserted: {inserted}; skipped: {len(DEMO_USERS) - inserted}")


if __name__ == "__main__":
	main()
