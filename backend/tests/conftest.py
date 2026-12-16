from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_DEMO_API_KEY, DEFAULT_MAX_UPLOAD_BYTES, Settings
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
        app_api_key: str = DEFAULT_DEMO_API_KEY,
        max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
        default_api_key: str | None = None,
        default_client_id: str | None = "test-client-default",
    ) -> TestClient:
        counter["n"] += 1
        db_file = tmp_path / f"test_{counter['n']}_{auto_seed}.db"
        settings = Settings(
            _env_file=None,
            DEMO_MODE=demo_mode,
            APP_API_KEY=app_api_key,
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
        headers: dict[str, str] = {}
        effective_key = settings.app_api_key if default_api_key is None else default_api_key
        if effective_key:
            headers["X-API-Key"] = effective_key
        if default_client_id:
            headers["X-Client-Id"] = default_client_id
        return TestClient(app, headers=headers)

    return _factory


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client(auto_seed=True)
