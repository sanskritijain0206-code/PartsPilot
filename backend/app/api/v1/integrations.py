"""Integration endpoints: API keys for n8n and a test notification."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.auth.security import generate_api_key, hash_api_key
from app.config import settings
from app.db.database import get_db
from app.db.models import ApiKey, User
from app.schemas.integrations import ApiKeyCreate, ApiKeyCreated, ApiKeyResponse, IntegrationStatus, TestResult
from app.services import notify

router = APIRouter()


@router.get("/status", response_model=IntegrationStatus)
async def integration_status(user: User = Depends(get_current_user)):
    return IntegrationStatus(
        n8n_webhook_configured=settings.n8n_enabled,
        n8n_webhook_url=settings.N8N_WEBHOOK_URL,
        webhook_token_configured=bool(settings.N8N_WEBHOOK_TOKEN),
        app_base_url=settings.APP_BASE_URL,
    )


@router.get("/api-keys", response_model=List[ApiKeyResponse])
async def list_api_keys(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.created_at))).scalars()
    return list(rows)


@router.post("/api-keys", response_model=ApiKeyCreated, status_code=status.HTTP_201_CREATED)
async def create_api_key(payload: ApiKeyCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Creates a key for n8n. The full key is shown only once; only its hash is stored."""
    count = len(list((await db.execute(select(ApiKey.id).where(ApiKey.user_id == user.id))).scalars()))
    if count >= 10:
        raise HTTPException(status_code=400, detail="You already have 10 API keys. Delete one first.")
    key = generate_api_key()
    record = ApiKey(user_id=user.id, name=payload.name.strip(), prefix=key[:10], key_hash=hash_api_key(key))
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return ApiKeyCreated(**ApiKeyResponse.model_validate(record).model_dump(), key=key)


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_api_key(key_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    record = await db.get(ApiKey, key_id)
    if record is None or record.user_id != user.id:
        raise HTTPException(status_code=404, detail="API key not found.")
    await db.delete(record)
    await db.commit()
    return None


@router.post("/n8n/test", response_model=TestResult)
async def send_test_notification(user: User = Depends(get_current_user)):
    """Sends a 'test' event to n8n so you can check the workflow and email setup."""
    if not settings.n8n_enabled:
        raise HTTPException(status_code=400, detail="N8N_WEBHOOK_URL is not set in .env.")
    ok, message = await notify.post_event(notify.build_payload("test", None, user))
    return TestResult(ok=ok, message=message)
