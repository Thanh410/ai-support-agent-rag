from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def make_client(tmp_path: Path) -> Callable[..., TestClient]:
    def _factory(
        *,
        auto_seed: bool = True,
        order_lookup_override=None,
        tool_timeout_seconds: float = 1.5,
    ) -> TestClient:
        db_file = tmp_path / f"test_{id(order_lookup_override)}_{auto_seed}.db"
        settings = Settings(
            LLM_PROVIDER="mock",
            DATABASE_PATH=str(db_file),
            TOOL_TIMEOUT_SECONDS=tool_timeout_seconds,
        )
        app = create_app(
            settings=settings,
            auto_seed=auto_seed,
            order_lookup_override=order_lookup_override,
        )
        return TestClient(app)

    return _factory


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client(auto_seed=True)
