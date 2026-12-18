from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DEMO_AUTH_SIGNING_SECRET = "dev-demo-hmac-signing-secret-change-me"
MIN_AUTH_SIGNING_SECRET_LENGTH = 32
DEFAULT_AUTH_TOKEN_TTL_SECONDS = 86400
DEFAULT_MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    demo_mode: bool = Field(default=True, alias="DEMO_MODE")
    auth_signing_secret: str = Field(default="", alias="AUTH_SIGNING_SECRET")
    auth_token_ttl_seconds: int = Field(
        default=DEFAULT_AUTH_TOKEN_TTL_SECONDS, ge=1, alias="AUTH_TOKEN_TTL_SECONDS"
    )
    max_upload_bytes: int = Field(
        default=DEFAULT_MAX_UPLOAD_BYTES, ge=1, alias="MAX_UPLOAD_BYTES"
    )

    llm_provider: Literal["mock", "gemini", "openai", "ollama", "groq"] = Field(
        default="mock", alias="LLM_PROVIDER"
    )
    llm_fallback_providers: str | None = Field(
        default=None, alias="LLM_FALLBACK_PROVIDERS"
    )
    chat_rate_limit_per_minute: int = Field(
        default=60, ge=0, alias="CHAT_RATE_LIMIT_PER_MINUTE"
    )
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")
    openai_embedding_model: str = Field(
        default="text-embedding-3-small", alias="OPENAI_EMBEDDING_MODEL"
    )

    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.0-flash", alias="GEMINI_MODEL")
    gemini_embedding_model: str = Field(
        default="text-embedding-004", alias="GEMINI_EMBEDDING_MODEL"
    )

    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(
        default="llama-3.1-8b-instant", alias="GROQ_MODEL"
    )

    ollama_base_url: str = Field(
        default="http://localhost:11434", alias="OLLAMA_BASE_URL"
    )
    ollama_api_key: str = Field(default="", alias="OLLAMA_API_KEY")
    ollama_model: str = Field(default="llama3.2", alias="OLLAMA_MODEL")
    ollama_embedding_model: str = Field(
        default="nomic-embed-text", alias="OLLAMA_EMBEDDING_MODEL"
    )
    ollama_timeout_seconds: float = Field(
        default=15.0, gt=0, alias="OLLAMA_TIMEOUT_SECONDS"
    )

    database_path: str = Field(
        default=str(BACKEND_ROOT / "data" / "support_agent.db"),
        alias="DATABASE_PATH",
    )
    sample_data_dir: str = Field(
        default=str(BACKEND_ROOT / "sample_data"),
        alias="SAMPLE_DATA_DIR",
    )
    eval_report_path: str = Field(
        default=str(BACKEND_ROOT / "eval" / "eval_report.json"),
        alias="EVAL_REPORT_PATH",
    )

    rag_chunk_size: int = Field(default=420, alias="RAG_CHUNK_SIZE")
    rag_chunk_overlap: int = Field(default=80, alias="RAG_CHUNK_OVERLAP")
    rag_similarity_threshold: float = Field(
        default=0.22, alias="RAG_SIMILARITY_THRESHOLD"
    )
    rag_top_k: int = Field(default=3, alias="RAG_TOP_K")
    tool_timeout_seconds: float = Field(default=3.0, alias="TOOL_TIMEOUT_SECONDS")
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="CORS_ORIGINS",
    )

    def resolved_db_path(self) -> Path:
        path = Path(self.database_path)
        if not path.is_absolute():
            path = BACKEND_ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def resolved_sample_data_dir(self) -> Path:
        path = Path(self.sample_data_dir)
        if not path.is_absolute():
            path = BACKEND_ROOT / path
        return path

    def resolved_eval_report_path(self) -> Path:
        path = Path(self.eval_report_path)
        if not path.is_absolute():
            path = BACKEND_ROOT / path
        return path

    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def resolved_fallback_providers(self) -> list[str]:
        raw = self.llm_fallback_providers
        if raw is None:
            raw = "groq,mock" if self.llm_provider == "gemini" else ""
        valid_providers = {"mock", "gemini", "openai", "ollama", "groq"}
        resolved: list[str] = []
        seen: set[str] = {self.llm_provider}
        for token in raw.split(","):
            candidate = token.strip().lower()
            if not candidate or candidate in seen or candidate not in valid_providers:
                continue
            if candidate == "groq" and not self.groq_api_key.strip():
                continue
            if candidate == "openai" and not self.openai_api_key.strip():
                continue
            if candidate == "gemini" and not self.gemini_api_key.strip():
                continue
            if candidate == "ollama" and not self.ollama_base_url.strip():
                continue
            seen.add(candidate)
            resolved.append(candidate)
        return resolved

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        cleaned_secret = self.auth_signing_secret.strip()
        if not self.demo_mode:
            if not cleaned_secret:
                raise ValueError(
                    "AUTH_SIGNING_SECRET must be configured when DEMO_MODE=false."
                )
            if cleaned_secret == DEFAULT_DEMO_AUTH_SIGNING_SECRET:
                raise ValueError(
                    "AUTH_SIGNING_SECRET must not use the default demo secret when DEMO_MODE=false."
                )
            if len(cleaned_secret) < MIN_AUTH_SIGNING_SECRET_LENGTH:
                raise ValueError(
                    f"AUTH_SIGNING_SECRET must be at least {MIN_AUTH_SIGNING_SECRET_LENGTH} "
                    "characters when DEMO_MODE=false."
                )
            self.auth_signing_secret = cleaned_secret
        else:
            self.auth_signing_secret = cleaned_secret or DEFAULT_DEMO_AUTH_SIGNING_SECRET
        return self


def get_settings() -> Settings:
    return Settings()
