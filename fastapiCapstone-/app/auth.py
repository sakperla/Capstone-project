import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db.database import get_session
from app.db.models import UserRow
from app.security import decode_access_token


bearer = HTTPBearer(auto_error=False)


def unauthorized() -> HTTPException:
	return HTTPException(
		status_code=status.HTTP_401_UNAUTHORIZED,
		detail="Invalid credentials",
		headers={"WWW-Authenticate": "Bearer"},
	)


def get_current_user(
	credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
	session: Session = Depends(get_session, scope="function"),
) -> UserRow:
	if credentials is None:
		raise unauthorized()
	try:
		user_id, created_at = decode_access_token(credentials.credentials)
	except jwt.InvalidTokenError:
		raise unauthorized() from None
	user = session.get(UserRow, user_id)
	if user is None or not user.is_active or user.created_at.isoformat() != created_at:
		raise unauthorized()
	return user


def require_admin(user: UserRow = Depends(get_current_user)) -> UserRow:
	if user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
	return user
