from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DEMO_API_KEY = "demo-support-agent-key-2026"
DEFAULT_MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    demo_mode: bool = Field(default=True, alias="DEMO_MODE")
    app_api_key: str = Field(default="", alias="APP_API_KEY")
    max_upload_bytes: int = Field(
        default=DEFAULT_MAX_UPLOAD_BYTES, ge=1, alias="MAX_UPLOAD_BYTES"
    )

    llm_provider: Literal["mock", "gemini", "openai"] = Field(
        default="mock", alias="LLM_PROVIDER"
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

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        cleaned_key = self.app_api_key.strip()
        if not self.demo_mode:
            if not cleaned_key:
                raise ValueError(
                    "APP_API_KEY must be configured when DEMO_MODE=false."
                )
            self.app_api_key = cleaned_key
        else:
            self.app_api_key = cleaned_key or DEFAULT_DEMO_API_KEY
        return self


def get_settings() -> Settings:
    return Settings()
