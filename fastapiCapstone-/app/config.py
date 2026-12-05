import fcntl
import os
from pathlib import Path
import secrets
from urllib.parse import urlsplit

from dotenv import dotenv_values


ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30


def load_settings(path: Path = ENV_FILE) -> tuple[str, list[str]]:
	environment_secret = os.environ.get("JWT_SECRET_KEY")
	if environment_secret is None:
		fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
		with os.fdopen(fd, "r+", encoding="utf-8") as file:
			fcntl.flock(file, fcntl.LOCK_EX)
			values = dotenv_values(stream=file)
			secret = values.get("JWT_SECRET_KEY")
			if secret is None:
				secret = secrets.token_urlsafe(48)
				file.seek(0, os.SEEK_END)
				if file.tell():
					file.seek(file.tell() - 1)
					if file.read(1) != "\n":
						file.write("\n")
				file.write(f"JWT_SECRET_KEY={secret}\n")
				file.flush()
	else:
		secret = environment_secret
		values = dotenv_values(path) if path.exists() else {}
	if not secret or len(secret.encode("utf-8")) < 32 or secret == "replace-with-a-random-secret":
		raise ValueError("JWT_SECRET_KEY must be a strong secret of at least 32 bytes")
	origins_value = os.environ.get("CORS_ORIGINS", values.get("CORS_ORIGINS"))
	if origins_value is None:
		origins_value = "http://localhost:5173,http://127.0.0.1:5173"
	origins = [origin.strip() for origin in origins_value.split(",") if origin.strip()]
	for origin in origins:
		parts = urlsplit(origin)
		if (parts.scheme not in ("http", "https") or not parts.netloc
			or parts.username is not None or parts.password is not None
			or parts.path or parts.query or parts.fragment or "*" in origin):
			raise ValueError("CORS_ORIGINS must contain explicit HTTP(S) origins")
	return secret, origins


JWT_SECRET_KEY, CORS_ORIGINS = load_settings()
