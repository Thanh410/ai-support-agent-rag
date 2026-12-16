from __future__ import annotations

from pydantic import BaseModel, Field


class AuthSessionResponse(BaseModel):
    token: str = Field(..., description="HMAC-SHA256 signed principal bearer token")
    principal_id: str = Field(..., description="Server-issued principal UUID")
    expires_at: str = Field(..., description="Token expiration timestamp in ISO-8601 UTC")
