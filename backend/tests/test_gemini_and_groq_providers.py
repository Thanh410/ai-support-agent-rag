from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_DEMO_AUTH_SIGNING_SECRET, Settings
from app.main import create_app
from app.schemas.documents import SearchChunkResult
from app.services import llm as llm_module
from app.services.llm import EMBEDDING_DIM, LLMService, deterministic_embed


def _sample_chunk() -> SearchChunkResult:
    return SearchChunkResult(
        doc_id="doc_return",
        filename="return_refund_policy.md",
        chunk_index=0,
        char_start=0,
        char_end=120,
        score=0.88,
        content="Customers can return unused items within 30 days of delivery for a full refund.",
        excerpt="Customers can return unused items within 30 days of delivery for a full refund.",
    )


@pytest.mark.parametrize("embedding_model", ["local", "LOCAL", " Local ", "", "   "])
def test_gemini_local_or_empty_embedding_uses_deterministic_without_network(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    embedding_model: str,
):
    def fail_if_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected network call to {request.url}")

    calls: list[str] = []
    real_deterministic_embed = deterministic_embed

    def spy_deterministic_embed(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
        calls.append(text)
        return real_deterministic_embed(text, dim=dim)

    monkeypatch.setattr(llm_module, "deterministic_embed", spy_deterministic_embed)

    settings = Settings(
        _env_file=None,
        DEMO_MODE=True,
        AUTH_SIGNING_SECRET=DEFAULT_DEMO_AUTH_SIGNING_SECRET,
        LLM_PROVIDER="gemini",
        GEMINI_API_KEY="",
        GEMINI_EMBEDDING_MODEL=embedding_model,
        DATABASE_PATH=str(tmp_path / "gemini_local.db"),
    )
    service = LLMService(settings, http_transport=httpx.MockTransport(fail_if_called))

    texts = ["30-day return policy", "shipping tracking timeline"]
    vectors = service.embed_texts(texts)

    assert calls == texts
    assert vectors == [real_deterministic_embed(t) for t in texts]
    assert all(len(v) == EMBEDDING_DIM for v in vectors)


def test_gemini_remote_embedding_requires_key_and_calls_embed_content(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    missing_key_settings = Settings(
        _env_file=None,
        LLM_PROVIDER="gemini",
        GEMINI_API_KEY="",
        GEMINI_EMBEDDING_MODEL="text-embedding-004",
        DATABASE_PATH=str(tmp_path / "gemini_missing_key.db"),
    )
    missing_key_service = LLMService(missing_key_settings)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        missing_key_service.embed_text("return policy")

    captured_urls: list[str] = []
    placeholder_token = f"unit-test-token-{tmp_path.name}"
    monkeypatch.setenv("GEMINI_API_KEY", placeholder_token)

    def handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        assert request.method == "POST"
        assert request.url.path.endswith("/models/text-embedding-004:embedContent")
        assert request.url.params.get("key") == placeholder_token
        body = json.loads(request.content.decode("utf-8"))
        assert body["content"]["parts"][0]["text"] == "return policy"
        return httpx.Response(200, json={"embedding": {"values": [0.25, 0.75, 0.0]}})

    remote_settings = Settings(
        _env_file=None,
        LLM_PROVIDER="gemini",
        GEMINI_EMBEDDING_MODEL="text-embedding-004",
        DATABASE_PATH=str(tmp_path / "gemini_remote.db"),
    )
    remote_service = LLMService(
        remote_settings, http_transport=httpx.MockTransport(handler)
    )
    vec = remote_service.embed_text("return policy")

    assert vec == [0.25, 0.75, 0.0]
    assert len(captured_urls) == 1
    assert ":embedContent" in captured_urls[0]


def test_groq_settings_defaults_and_overrides(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)

    default_cfg = Settings(
        _env_file=None,
        LLM_PROVIDER="groq",
        DATABASE_PATH=str(tmp_path / "groq_defaults.db"),
    )
    assert default_cfg.llm_provider == "groq"
    assert default_cfg.groq_api_key == ""
    assert default_cfg.groq_model == "llama-3.3-70b-versatile"

    placeholder_token = f"unit-test-token-{tmp_path.name}"
    monkeypatch.setenv("GROQ_API_KEY", placeholder_token)
    monkeypatch.setenv("GROQ_MODEL", "llama-3.1-8b-instant")

    override_cfg = Settings(
        _env_file=None,
        LLM_PROVIDER="groq",
        DATABASE_PATH=str(tmp_path / "groq_override.db"),
    )
    assert override_cfg.groq_api_key == placeholder_token
    assert override_cfg.groq_model == "llama-3.1-8b-instant"


def test_groq_embeddings_use_deterministic_without_network(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    def fail_if_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected network call to {request.url}")

    calls: list[str] = []
    real_deterministic_embed = deterministic_embed

    def spy_deterministic_embed(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
        calls.append(text)
        return real_deterministic_embed(text, dim=dim)

    monkeypatch.setattr(llm_module, "deterministic_embed", spy_deterministic_embed)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    settings = Settings(
        _env_file=None,
        LLM_PROVIDER="groq",
        DATABASE_PATH=str(tmp_path / "groq_embed.db"),
    )
    service = LLMService(settings, http_transport=httpx.MockTransport(fail_if_called))

    texts = ["warranty coverage", "return window"]
    vectors = service.embed_texts(texts)

    assert calls == texts
    assert vectors == [real_deterministic_embed(t) for t in texts]


def test_groq_chat_completion_routing_and_missing_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    missing_key_settings = Settings(
        _env_file=None,
        LLM_PROVIDER="groq",
        DATABASE_PATH=str(tmp_path / "groq_missing_key.db"),
    )
    missing_key_service = LLMService(missing_key_settings)
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        missing_key_service.generate_rag_answer("What is the return policy?", [_sample_chunk()])

    captured: list[tuple[str, str | None, dict]] = []
    placeholder_token = f"unit-test-token-{tmp_path.name}"
    monkeypatch.setenv("GROQ_API_KEY", placeholder_token)

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured.append(
            (str(request.url), request.headers.get("authorization"), body)
        )
        assert request.method == "POST"
        assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
        assert request.headers.get("authorization") == f"Bearer {placeholder_token}"
        assert body["model"] == "llama-3.3-70b-versatile"
        assert len(body["messages"]) == 2
        assert body["messages"][0]["role"] == "system"
        assert body["messages"][1]["role"] == "user"
        assert "[return_refund_policy.md #0]" in body["messages"][1]["content"]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "  Unused items can be returned within 30 days [return_refund_policy.md #0].  ",
                        }
                    }
                ]
            },
        )

    settings = Settings(
        _env_file=None,
        LLM_PROVIDER="groq",
        GROQ_MODEL="llama-3.3-70b-versatile",
        DATABASE_PATH=str(tmp_path / "groq_chat.db"),
    )
    service = LLMService(settings, http_transport=httpx.MockTransport(handler))
    answer = service.generate_rag_answer(
        "What is the return policy?",
        [_sample_chunk()],
    )

    assert (
        answer
        == "Unused items can be returned within 30 days [return_refund_policy.md #0]."
    )
    assert len(captured) == 1
    assert captured[0][0] == "https://api.groq.com/openai/v1/chat/completions"


def test_groq_end_to_end_rag_and_chat_flow(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    placeholder_token = f"unit-test-token-{tmp_path.name}"
    monkeypatch.setenv("GROQ_API_KEY", placeholder_token)
    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "Returns are accepted within 30 days of delivery [groq_policy.md #0].",
                        }
                    }
                ]
            },
        )

    settings = Settings(
        _env_file=None,
        DEMO_MODE=True,
        AUTH_SIGNING_SECRET=DEFAULT_DEMO_AUTH_SIGNING_SECRET,
        LLM_PROVIDER="groq",
        DATABASE_PATH=str(tmp_path / "groq_e2e.db"),
    )
    app = create_app(
        settings=settings,
        auto_seed=False,
        llm_http_transport=httpx.MockTransport(handler),
    )
    client = TestClient(app)
    auth_resp = client.post("/api/auth/session")
    assert auth_resp.status_code == 200
    token = auth_resp.json()["token"]
    client.headers.update({"Authorization": f"Bearer {token}"})

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["llm_provider"] == "groq"

    # Uploading uses deterministic_embed locally -> zero HTTP calls
    upload = client.post(
        "/api/documents/upload",
        files={
            "file": (
                "groq_policy.md",
                b"# Return Policy\nUnused items may be returned within 30 days of delivery for a full refund.",
                "text/markdown",
            )
        },
    )
    assert upload.status_code == 200
    assert seen_urls == []

    # Chat retrieves via deterministic_embed and generates via Groq endpoint
    chat = client.post(
        "/api/chat",
        json={"message": "What is the return and refund policy?"},
    )
    assert chat.status_code == 200
    body = chat.json()
    assert body["insufficient_evidence"] is False
    assert "30 days" in body["reply"]
    assert len(body["citations"]) == 1
    assert body["citations"][0]["filename"] == "groq_policy.md"
    assert seen_urls == ["https://api.groq.com/openai/v1/chat/completions"]
