from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.config import ACCESS_TOKEN_EXPIRE_MINUTES, JWT_ALGORITHM, JWT_SECRET_KEY


password_hasher = PasswordHash((Argon2Hasher(),))
DUMMY_HASH = password_hasher.hash("netpulse-dummy-verification-value")


def hash_password(password: str) -> str:
	return password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
	try:
		return password_hasher.verify(password, hashed_password)
	except (UnknownHashError, HashVerificationError):
		password_hasher.verify(password, DUMMY_HASH)
		return False


def create_access_token(user_id: int, created_at: datetime) -> str:
	now = datetime.now(timezone.utc)
	return jwt.encode(
		{"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
		 "user_created_at": created_at.isoformat()},
		JWT_SECRET_KEY,
		algorithm=JWT_ALGORITHM,
	)


def decode_access_token(token: str) -> tuple[int, str]:
	claims = jwt.decode(
		token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM],
		options={"require": ["sub", "iat", "exp", "user_created_at"]},
	)
	subject = claims["sub"]
	if not isinstance(subject, str) or not subject.isascii() or not subject.isdecimal() or len(subject) > 18:
		raise jwt.InvalidTokenError("Invalid subject")
	user_id = int(subject)
	if user_id < 1:
		raise jwt.InvalidTokenError("Invalid subject")
	created_at = claims["user_created_at"]
	if not isinstance(created_at, str):
		raise jwt.InvalidTokenError("Invalid user identity")
	return user_id, created_at
