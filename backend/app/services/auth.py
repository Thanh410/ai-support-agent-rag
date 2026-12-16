from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from app.schemas.auth import AuthSessionResponse


class AuthTokenError(Exception):
    """Raised when a bearer token is missing, malformed, forged, or expired."""


@dataclass(frozen=True)
class AuthPrincipal:
    principal_id: str
    iat: int
    exp: int


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    if not segment or not segment.isascii():
        raise AuthTokenError("Malformed authentication token.")
    padding = "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode((segment + padding).encode("ascii"))
    except (binascii.Error, ValueError) as exc:
        raise AuthTokenError("Malformed authentication token encoding.") from exc


def extract_bearer_token(authorization: str | None) -> str:
    if not authorization or not authorization.strip():
        raise AuthTokenError("Missing Authorization Bearer token.")
    parts = authorization.strip().split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        raise AuthTokenError(
            "Invalid Authorization header format. Expected 'Bearer <token>'."
        )
    return parts[1]


class AuthService:
    """Issues and verifies HMAC-SHA256 signed principal session tokens."""

    def __init__(self, *, signing_secret: str, token_ttl_seconds: int = 86400) -> None:
        if not signing_secret:
            raise ValueError("signing_secret must be non-empty.")
        if token_ttl_seconds < 1:
            raise ValueError("token_ttl_seconds must be positive.")
        self._secret_bytes = signing_secret.encode("utf-8")
        self.token_ttl_seconds = token_ttl_seconds

    def _sign(self, payload_b64: str) -> str:
        digest = hmac.new(
            self._secret_bytes,
            payload_b64.encode("ascii"),
            hashlib.sha256,
        ).digest()
        return _b64url_encode(digest)

    def create_token(
        self,
        *,
        principal_id: str | None = None,
        now: datetime | None = None,
        ttl_seconds: int | None = None,
    ) -> tuple[str, AuthPrincipal, str]:
        pid = (principal_id or str(uuid.uuid4())).strip()
        if not pid or len(pid) > 128:
            raise ValueError("principal_id must be between 1 and 128 characters.")
        issued_at = (
            now.astimezone(timezone.utc)
            if now is not None
            else datetime.now(timezone.utc)
        )
        ttl = self.token_ttl_seconds if ttl_seconds is None else ttl_seconds
        iat = int(issued_at.timestamp())
        exp = iat + ttl

        payload = {"sub": pid, "iat": iat, "exp": exp}
        payload_bytes = json.dumps(
            payload, separators=(",", ":"), sort_keys=True
        ).encode("utf-8")
        payload_b64 = _b64url_encode(payload_bytes)
        sig_b64 = self._sign(payload_b64)
        token = f"{payload_b64}.{sig_b64}"
        expires_at = (
            datetime.fromtimestamp(exp, tz=timezone.utc)
            .isoformat()
            .replace("+00:00", "Z")
        )
        return token, AuthPrincipal(principal_id=pid, iat=iat, exp=exp), expires_at

    def issue_session(
        self,
        *,
        now: datetime | None = None,
        ttl_seconds: int | None = None,
    ) -> AuthSessionResponse:
        token, principal, expires_at = self.create_token(
            now=now, ttl_seconds=ttl_seconds
        )
        return AuthSessionResponse(
            token=token,
            principal_id=principal.principal_id,
            expires_at=expires_at,
        )

    def verify_token(
        self, token: str, *, now: datetime | None = None
    ) -> AuthPrincipal:
        if not token or not isinstance(token, str):
            raise AuthTokenError("Missing authentication token.")
        parts = token.split(".")
        if len(parts) != 2 or not parts[0] or not parts[1]:
            raise AuthTokenError("Malformed authentication token.")

        payload_b64, provided_sig = parts
        if not payload_b64.isascii() or not provided_sig.isascii():
            raise AuthTokenError("Malformed authentication token.")

        expected_sig = self._sign(payload_b64)
        if not hmac.compare_digest(provided_sig, expected_sig):
            raise AuthTokenError("Invalid authentication token signature.")

        raw_payload = _b64url_decode(payload_b64)
        try:
            payload = json.loads(raw_payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AuthTokenError("Invalid authentication token payload.") from exc

        if not isinstance(payload, dict):
            raise AuthTokenError("Invalid authentication token payload.")

        sub = payload.get("sub")
        iat = payload.get("iat")
        exp = payload.get("exp")

        if not isinstance(sub, str) or not sub.strip() or len(sub.strip()) > 128:
            raise AuthTokenError("Invalid subject claim in authentication token.")
        if (
            isinstance(iat, bool)
            or not isinstance(iat, int)
            or isinstance(exp, bool)
            or not isinstance(exp, int)
        ):
            raise AuthTokenError("Invalid timestamp claims in authentication token.")

        current_ts = int(
            (
                now.astimezone(timezone.utc)
                if now is not None
                else datetime.now(timezone.utc)
            ).timestamp()
        )
        if exp <= current_ts:
            raise AuthTokenError("Authentication token has expired.")

        return AuthPrincipal(principal_id=sub.strip(), iat=iat, exp=exp)

    def verify_authorization_header(
        self, authorization: str | None, *, now: datetime | None = None
    ) -> AuthPrincipal:
        token = extract_bearer_token(authorization)
        return self.verify_token(token, now=now)
