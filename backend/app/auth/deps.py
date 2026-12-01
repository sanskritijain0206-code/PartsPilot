"""FastAPI dependencies for authenticated routes."""

from datetime import datetime, timezone
from typing import Any, Dict

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import decode_access_token
from app.db.database import get_db
from app.db.models import RevokedToken, User

bearer_scheme = HTTPBearer(auto_error=False)

CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not signed in or session expired. Please sign in again.",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_token_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise CREDENTIALS_ERROR
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        raise CREDENTIALS_ERROR

    revoked = await db.get(RevokedToken, payload["jti"])
    if revoked is not None:
        raise CREDENTIALS_ERROR
    return payload


async def get_current_user(
    payload: Dict[str, Any] = Depends(get_token_payload),
    db: AsyncSession = Depends(get_db),
) -> User:
    user = await db.get(User, payload["sub"])
    if user is None:
        raise CREDENTIALS_ERROR
    return user


async def revoke_token(db: AsyncSession, payload: Dict[str, Any]) -> None:
    expires_at = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    existing = await db.execute(select(RevokedToken).where(RevokedToken.jti == payload["jti"]))
    if existing.scalar_one_or_none() is None:
        db.add(RevokedToken(jti=payload["jti"], expires_at=expires_at))
        await db.commit()
