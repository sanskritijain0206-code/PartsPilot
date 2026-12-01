from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UTCDateTime


class ApiKeyCreate(BaseModel):
    name: str = Field("n8n", min_length=1, max_length=100)


class ApiKeyResponse(BaseModel):
    id: str
    name: str
    prefix: str
    created_at: UTCDateTime
    last_used_at: Optional[UTCDateTime] = None

    model_config = ConfigDict(from_attributes=True)


class ApiKeyCreated(ApiKeyResponse):
    key: str  # shown once


class IntegrationStatus(BaseModel):
    n8n_webhook_configured: bool
    n8n_webhook_url: Optional[str] = None
    webhook_token_configured: bool
    app_base_url: str


class TestResult(BaseModel):
    ok: bool
    message: str
