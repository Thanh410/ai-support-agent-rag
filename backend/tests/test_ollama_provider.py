from __future__ import annotations

import json
import logging
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_DEMO_AUTH_SIGNING_SECRET, Settings
from app.main import create_app
from app.schemas.documents import SearchChunkResult
from app.services.llm import LLMProviderError, LLMService


def _make_ollama_settings(
    tmp_path: Path,
    *,
    base_url: str = "http://ollama-internal.corp.local:11434",
    model: str = "llama3.2",
    embedding_model: str = "nomic-embed-text",
    timeout_seconds: float = 5.0,
) -> Settings:
    return Settings(
        _env_file=None,
        DEMO_MODE=True,
        AUTH_SIGNING_SECRET=DEFAULT_DEMO_AUTH_SIGNING_SECRET,
        LLM_PROVIDER="ollama",
        OLLAMA_BASE_URL=base_url,
        OLLAMA_MODEL=model,
        OLLAMA_EMBEDDING_MODEL=embedding_model,
        OLLAMA_TIMEOUT_SECONDS=timeout_seconds,
        DATABASE_PATH=str(tmp_path / "ollama_test.db"),
    )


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


def _authenticated_ollama_client(
    tmp_path: Path,
    transport: httpx.MockTransport,
    *,
    base_url: str = "http://ollama-internal.corp.local:11434",
    auto_seed: bool = False,
) -> TestClient:
    settings = _make_ollama_settings(tmp_path, base_url=base_url)
    app = create_app(
        settings=settings,
        auto_seed=auto_seed,
        llm_http_transport=transport,
    )
    test_client = TestClient(app)
    auth_resp = test_client.post("/api/auth/session")
    assert auth_resp.status_code == 200
    token = auth_resp.json()["token"]
    test_client.headers.update({"Authorization": f"Bearer {token}"})
    return test_client


def test_ollama_settings_defaults_and_overrides(tmp_path: Path):
    default_cfg = Settings(
        _env_file=None,
        LLM_PROVIDER="ollama",
        DATABASE_PATH=str(tmp_path / "defaults.db"),
    )
    assert default_cfg.llm_provider == "ollama"
    assert default_cfg.ollama_base_url == "http://localhost:11434"
    assert default_cfg.ollama_model == "llama3.2"
    assert default_cfg.ollama_embedding_model == "nomic-embed-text"
    assert default_cfg.ollama_timeout_seconds == 15.0

    custom_cfg = _make_ollama_settings(
        tmp_path,
        base_url="http://127.0.0.1:11435",
        model="qwen2.5:7b",
        embedding_model="mxbai-embed-large",
        timeout_seconds=12.5,
    )
    assert custom_cfg.ollama_base_url == "http://127.0.0.1:11435"
    assert custom_cfg.ollama_model == "qwen2.5:7b"
    assert custom_cfg.ollama_embedding_model == "mxbai-embed-large"
    assert custom_cfg.ollama_timeout_seconds == 12.5


def test_ollama_chat_completion_success(tmp_path: Path):
    captured: list[tuple[str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured.append((str(request.url), body))
        assert request.method == "POST"
        assert request.url.path == "/api/chat"
        assert body["model"] == "llama3.2"
        assert body["stream"] is False
        assert len(body["messages"]) == 2
        assert body["messages"][0]["role"] == "system"
        assert body["messages"][1]["role"] == "user"
        assert "30-day return" in body["messages"][1]["content"]
        assert "[return_refund_policy.md #0]" in body["messages"][1]["content"]
        return httpx.Response(
            200,
            json={
                "model": "llama3.2",
                "message": {
                    "role": "assistant",
                    "content": "  You can return unused items within 30 days [return_refund_policy.md #0].  ",
                },
                "done": True,
            },
        )

    settings = _make_ollama_settings(tmp_path)
    llm = LLMService(settings, http_transport=httpx.MockTransport(handler))
    answer = llm.generate_rag_answer(
        "What is the 30-day return policy?",
        [_sample_chunk()],
    )

    assert (
        answer
        == "You can return unused items within 30 days [return_refund_policy.md #0]."
    )
    assert len(captured) == 1
    assert captured[0][0] == "http://ollama-internal.corp.local:11434/api/chat"


def test_ollama_embeddings_success(tmp_path: Path):
    prompts_seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        assert request.method == "POST"
        assert request.url.path == "/api/embeddings"
        assert body["model"] == "nomic-embed-text"
        prompts_seen.append(body["prompt"])
        if "return" in body["prompt"].lower():
            vec = [0.9, 0.1, 0.0, 0.0]
        else:
            vec = [0.0, 0.1, 0.9, 0.0]
        return httpx.Response(200, json={"embedding": vec})

    settings = _make_ollama_settings(tmp_path)
    llm = LLMService(settings, http_transport=httpx.MockTransport(handler))
    vectors = llm.embed_texts(["30-day return policy", "shipping timeline"])

    assert prompts_seen == ["30-day return policy", "shipping timeline"]
    assert vectors == [[0.9, 0.1, 0.0, 0.0], [0.0, 0.1, 0.9, 0.0]]


def test_ollama_end_to_end_rag_and_chat_flow(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if request.url.path == "/api/embeddings":
            prompt = body["prompt"].lower()
            if "return" in prompt or "refund" in prompt:
                return httpx.Response(200, json={"embedding": [1.0, 0.0, 0.0, 0.0]})
            return httpx.Response(200, json={"embedding": [0.0, 1.0, 0.0, 0.0]})
        if request.url.path == "/api/chat":
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": "Returns are accepted within 30 days of delivery [ollama_policy.md #0].",
                    }
                },
            )
        return httpx.Response(404, json={"error": "not found"})

    client = _authenticated_ollama_client(
        tmp_path, httpx.MockTransport(handler), auto_seed=False
    )

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["llm_provider"] == "ollama"

    upload = client.post(
        "/api/documents/upload",
        files={
            "file": (
                "ollama_policy.md",
                b"# Return Policy\nUnused items may be returned within 30 days for a full refund.",
                "text/markdown",
            )
        },
    )
    assert upload.status_code == 200

    chat = client.post(
        "/api/chat",
        json={"message": "What is the return and refund policy?"},
    )
    assert chat.status_code == 200
    chat_body = chat.json()
    assert chat_body["insufficient_evidence"] is False
    assert "30 days" in chat_body["reply"]
    assert len(chat_body["citations"]) == 1
    assert chat_body["citations"][0]["filename"] == "ollama_policy.md"


def test_ollama_timeout_sanitized_no_leakage(tmp_path: Path, caplog):
    secret_host = "http://ollama-internal.corp.local:11434"

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(
            f"Timed out reading from {secret_host}/api/embeddings?secret=OLLAMA_KEY_777",
            request=request,
        )

    settings = _make_ollama_settings(tmp_path, base_url=secret_host)
    llm = LLMService(settings, http_transport=httpx.MockTransport(timeout_handler))

    with caplog.at_level(logging.WARNING, logger="support_agent.llm"):
        with pytest.raises(LLMProviderError) as exc_info:
            llm.embed_text("return policy")

    assert exc_info.value.error_code == "LLM_TIMEOUT"
    assert secret_host not in str(exc_info.value)
    assert "11434" not in str(exc_info.value)
    assert "OLLAMA_KEY_777" not in str(exc_info.value)

    # Verify HTTP API endpoints and chat tool path do not leak internal host/exception
    client = _authenticated_ollama_client(
        tmp_path, httpx.MockTransport(timeout_handler), base_url=secret_host
    )
    search_resp = client.post("/api/documents/search", json={"query": "return policy"})
    assert search_resp.status_code == 503
    assert search_resp.json()["error_code"] == "LLM_TIMEOUT"

    chat_resp = client.post("/api/chat", json={"message": "What is the return policy?"})
    assert chat_resp.status_code == 200
    logs_resp = client.get("/api/logs")
    assert logs_resp.status_code == 200

    for resp in (search_resp, chat_resp, logs_resp):
        raw = resp.text
        assert "ollama-internal.corp.local" not in raw
        assert "11434" not in raw
        assert "OLLAMA_KEY_777" not in raw
        assert "ReadTimeout" not in raw
        assert "internal_error" not in raw

    server_logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "ollama-internal.corp.local" in server_logs


def test_ollama_http_error_and_connection_error_sanitized_no_leakage(
    tmp_path: Path, caplog
):
    secret_host = "http://private-gpu-node.internal:11434"

    # 1. HTTP 500 error during chat generation with sensitive internal body
    def http_500_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/embeddings":
            return httpx.Response(200, json={"embedding": [1.0, 0.0, 0.0, 0.0]})
        return httpx.Response(
            500,
            text="CUDA OOM at /srv/ollama/runner.go host=private-gpu-node.internal token=SECRET_999",
            request=request,
        )

    client_500 = _authenticated_ollama_client(
        tmp_path, httpx.MockTransport(http_500_handler), base_url=secret_host
    )
    assert (
        client_500.post(
            "/api/documents/upload",
            files={"file": ("policy.md", b"Return policy within 30 days.", "text/markdown")},
        ).status_code
        == 200
    )

    with caplog.at_level(logging.ERROR, logger="support_agent.llm"):
        rag_resp = client_500.post("/api/rag/query", json={"query": "return policy"})
        chat_resp = client_500.post("/api/chat", json={"message": "return policy"})

    assert rag_resp.status_code == 503
    assert rag_resp.json()["error_code"] == "LLM_UPSTREAM_ERROR"
    assert chat_resp.status_code == 200
    assert chat_resp.json()["tool_calls"][0]["status"] == "error"

    for resp in (rag_resp, chat_resp):
        raw = resp.text
        assert "private-gpu-node.internal" not in raw
        assert "11434" not in raw
        assert "CUDA OOM" not in raw
        assert "SECRET_999" not in raw
        assert "/srv/ollama" not in raw

    # 2. Connection error (daemon unreachable)
    def connect_err_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            f"[Errno 111] Connection refused to {secret_host}/api/embeddings",
            request=request,
        )

    client_conn = _authenticated_ollama_client(
        tmp_path / "conn",
        httpx.MockTransport(connect_err_handler),
        base_url=secret_host,
    )
    resp_conn = client_conn.post("/api/documents/search", json={"query": "warranty"})
    assert resp_conn.status_code == 503
    assert resp_conn.json()["error_code"] == "LLM_UNAVAILABLE"
    assert "private-gpu-node.internal" not in resp_conn.text
    assert "11434" not in resp_conn.text
    assert "Errno 111" not in resp_conn.text
    assert "Connection refused" not in resp_conn.text


def test_ollama_sends_bearer_api_key_and_ngrok_header(tmp_path: Path):
    seen_headers: list[tuple[str, str | None, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(
            (
                request.url.path,
                request.headers.get("authorization"),
                request.headers.get("ngrok-skip-browser-warning"),
            )
        )
        if request.url.path == "/api/embeddings":
            return httpx.Response(200, json={"embedding": [0.5, 0.5, 0.0, 0.0]})
        if request.url.path == "/api/chat":
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": "Verified reply [doc.md #0]."}},
            )
        return httpx.Response(404)

    settings = _make_ollama_settings(tmp_path)
    settings.ollama_api_key = "super-secret-minipc-key-1234567890"
    llm = LLMService(settings, http_transport=httpx.MockTransport(handler))

    vec = llm.embed_text("hello")
    assert vec == [0.5, 0.5, 0.0, 0.0]

    chunk = SearchChunkResult(
        chunk_id="c1",
        doc_id="d1",
        filename="doc.md",
        chunk_index=0,
        char_start=0,
        char_end=20,
        content="Return policy is 30 days.",
        excerpt="Return policy is 30 days.",
        score=0.95,
    )
    reply = llm.generate_rag_answer("return?", [chunk])
    assert "Verified reply" in reply
    assert seen_headers == [
        ("/api/embeddings", "Bearer super-secret-minipc-key-1234567890", "true"),
        ("/api/chat", "Bearer super-secret-minipc-key-1234567890", "true"),
    ]


def test_ollama_local_embedding_fallback(tmp_path: Path):
    def fail_if_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected HTTP call: {request.url}")

    settings = _make_ollama_settings(tmp_path)
    settings.ollama_embedding_model = "local"
    llm = LLMService(settings, http_transport=httpx.MockTransport(fail_if_called))

    vec = llm.embed_text("30-day return and refund policy")
    assert len(vec) == 512
    assert any(v != 0.0 for v in vec)

