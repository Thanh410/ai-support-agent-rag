from __future__ import annotations

from pydantic import BaseModel, Field


class DocumentInfo(BaseModel):
    id: str
    filename: str
    content_type: str
    file_size: int
    chunk_count: int
    industry: str = "ecommerce"
    is_custom: bool = False
    created_at: str


class DocumentUploadResponse(BaseModel):
    document: DocumentInfo
    message: str


class DocumentListResponse(BaseModel):
    documents: list[DocumentInfo]
    total_documents: int
    total_chunks: int


class DocumentChunkItem(BaseModel):
    id: str
    doc_id: str
    chunk_index: int
    char_start: int
    char_end: int
    content: str


class DocumentChunksResponse(BaseModel):
    document: DocumentInfo
    chunks: list[DocumentChunkItem]
    total_chunks: int


class DocumentDeleteResponse(BaseModel):
    deleted: bool = True
    doc_id: str
    filename: str
    deleted_chunks: int
    message: str


class Citation(BaseModel):
    doc_id: str
    filename: str
    chunk_index: int
    char_start: int
    char_end: int
    score: float
    excerpt: str


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=10)
    industry: str | None = None


class SearchChunkResult(BaseModel):
    doc_id: str
    filename: str
    chunk_index: int
    char_start: int
    char_end: int
    score: float
    content: str
    excerpt: str


class SearchResponse(BaseModel):
    query: str
    top_k: int
    threshold: float
    insufficient_evidence: bool
    results: list[SearchChunkResult]


class RagQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=3, ge=1, le=10)
    industry: str | None = None


class RagQueryResponse(BaseModel):
    query: str
    answer: str
    insufficient_evidence: bool
    citations: list[Citation]
    top_score: float
    threshold: float
    provider_used: str | None = None
    fallback_from: str | None = None
    fallback_reason: str | None = None
