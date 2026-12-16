from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest
from fastapi.testclient import TestClient

from app.config import (
    DEFAULT_AUTH_TOKEN_TTL_SECONDS,
    DEFAULT_DEMO_AUTH_SIGNING_SECRET,
    DEFAULT_MAX_UPLOAD_BYTES,
    Settings,
)
from app.main import create_app


@pytest.fixture
def make_client(tmp_path: Path) -> Callable[..., TestClient]:
    counter = {"n": 0}

    def _factory(
        *,
        auto_seed: bool = True,
        order_lookup_override=None,
        tool_timeout_seconds: float = 1.5,
        demo_mode: bool = True,
        auth_signing_secret: str = DEFAULT_DEMO_AUTH_SIGNING_SECRET,
        auth_token_ttl_seconds: int = DEFAULT_AUTH_TOKEN_TTL_SECONDS,
        max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
        authenticate: bool = True,
    ) -> TestClient:
        counter["n"] += 1
        db_file = tmp_path / f"test_{counter['n']}_{auto_seed}.db"
        settings = Settings(
            _env_file=None,
            DEMO_MODE=demo_mode,
            AUTH_SIGNING_SECRET=auth_signing_secret,
            AUTH_TOKEN_TTL_SECONDS=auth_token_ttl_seconds,
            MAX_UPLOAD_BYTES=max_upload_bytes,
            LLM_PROVIDER="mock",
            DATABASE_PATH=str(db_file),
            TOOL_TIMEOUT_SECONDS=tool_timeout_seconds,
        )
        app = create_app(
            settings=settings,
            auto_seed=auto_seed,
            order_lookup_override=order_lookup_override,
        )
        test_client = TestClient(app)
        if authenticate:
            auth_resp = test_client.post("/api/auth/session")
            assert auth_resp.status_code == 200
            token = auth_resp.json()["token"]
            test_client.headers.update({"Authorization": f"Bearer {token}"})
        return test_client

    return _factory


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client(auto_seed=True)
