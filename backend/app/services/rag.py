from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import uuid
from pathlib import Path
from typing import Any, Protocol, Sequence

from pypdf import PdfReader

from app.config import DEFAULT_MAX_UPLOAD_BYTES, Settings
from app.db import Database, utc_now_iso
from app.schemas.documents import (
    Citation,
    DocumentChunkItem,
    DocumentChunksResponse,
    DocumentDeleteResponse,
    DocumentInfo,
    DocumentListResponse,
    RagQueryResponse,
    SearchChunkResult,
    SearchResponse,
)
from app.services.llm import (
    LLMProviderError,
    LLMService,
    cosine_similarity,
    deterministic_embed,
    is_vietnamese_text,
)

logger = logging.getLogger("support_agent.rag")

ALLOWED_EXTENSIONS: frozenset[str] = frozenset({".md", ".txt", ".pdf"})
MAX_FILE_SIZE_BYTES = DEFAULT_MAX_UPLOAD_BYTES  # 2 MB
UPLOAD_READ_CHUNK_SIZE = 65536  # 64 KB
SYSTEM_DOCUMENT_OWNER = "system"


class DocumentValidationError(Exception):
    """Raised when an uploaded document fails format or extraction validation."""


class DocumentTooLargeError(Exception):
    """Raised when an uploaded document exceeds the configured MAX_UPLOAD_BYTES limit."""


class DocumentNotFoundError(Exception):
    """Raised when a referenced document does not exist."""


class DocumentAccessDeniedError(Exception):
    """Raised when a caller attempts to read or delete a document they are not permitted to access."""


class _AsyncChunkReadable(Protocol):
    async def read(self, size: int = -1) -> bytes: ...


async def read_upload_bounded(
    file: _AsyncChunkReadable,
    max_bytes: int = MAX_FILE_SIZE_BYTES,
    chunk_size: int = UPLOAD_READ_CHUNK_SIZE,
) -> bytes:
    """Stream-read an uploaded file in chunks and abort immediately if it exceeds max_bytes."""
    buffer = bytearray()
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise DocumentTooLargeError(
                f"Uploaded file exceeds maximum allowed size of {max_bytes} bytes."
            )
    return bytes(buffer)


def extract_text_from_bytes(
    filename: str,
    raw_bytes: bytes,
    max_file_size_bytes: int = MAX_FILE_SIZE_BYTES,
) -> str:
    if not filename or not filename.strip():
        raise DocumentValidationError("Filename is required.")

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentValidationError(
            f"Unsupported file extension '{ext or '(none)'}'. "
            f"Allowed extensions: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )

    if not raw_bytes:
        raise DocumentValidationError("Uploaded file is empty (0 bytes).")

    if len(raw_bytes) > max_file_size_bytes:
        raise DocumentTooLargeError(
            f"Uploaded file exceeds maximum allowed size of {max_file_size_bytes} bytes."
        )

    if ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages_text: list[str] = []
            for page in reader.pages:
                extracted = page.extract_text() or ""
                if extracted.strip():
                    pages_text.append(extracted.strip())
            text = "\n\n".join(pages_text)
        except Exception as exc:
            logger.warning(
                "PDF extraction failed for filename=%s: %s: %s",
                filename,
                type(exc).__name__,
                exc,
            )
            raise DocumentValidationError("Corrupt or unreadable PDF file.") from exc
    else:
        if b"\x00" in raw_bytes:
            raise DocumentValidationError(
                "File appears to contain binary data rather than UTF-8 text."
            )
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DocumentValidationError(
                "Text/Markdown file must be valid UTF-8 encoded text."
            ) from exc

    normalized = _normalize_text(text)
    if not normalized:
        raise DocumentValidationError(
            "Document contains no readable text after extraction."
        )
    return normalized


def _normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_into_overlapping_chunks(
    text: str, chunk_size: int = 420, overlap: int = 80
) -> list[dict[str, int | str]]:
    """Split text into overlapping chunks with exact char_start and char_end offsets."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and < chunk_size")

    n = len(text)
    if n <= chunk_size:
        return [
            {
                "chunk_index": 0,
                "char_start": 0,
                "char_end": n,
                "content": text,
            }
        ]

    chunks: list[dict[str, int | str]] = []
    start = 0
    chunk_idx = 0

    while start < n:
        ideal_end = min(start + chunk_size, n)
        end = ideal_end

        if end < n:
            # Prefer splitting on paragraph boundary, then newline, then sentence, then space
            window = text[start:end]
            min_split = int(chunk_size * 0.55)

            para_pos = window.rfind("\n\n")
            line_pos = window.rfind("\n")
            sent_pos = max(window.rfind(". "), window.rfind("! "), window.rfind("? "))
            space_pos = window.rfind(" ")

            if para_pos >= min_split:
                end = start + para_pos
            elif line_pos >= min_split:
                end = start + line_pos
            elif sent_pos >= min_split:
                end = start + sent_pos + 1
            elif space_pos >= min_split:
                end = start + space_pos

        segment = text[start:end].strip()
        if segment:
            actual_start = text.find(segment, start, end)
            if actual_start == -1:
                actual_start = start
            actual_end = actual_start + len(segment)
            chunks.append(
                {
                    "chunk_index": chunk_idx,
                    "char_start": actual_start,
                    "char_end": actual_end,
                    "content": segment,
                }
            )
            chunk_idx += 1

        if end >= n:
            break

        next_start = max(end - overlap, start + 1)
        # Advance next_start cleanly to word boundary when mid-word
        if next_start < n and next_start > 0 and text[next_start - 1].isalnum():
            space_after = text.find(" ", next_start, min(next_start + 30, n))
            if space_after != -1:
                next_start = space_after + 1
        start = next_start

    return chunks


def build_excerpt(content: str, max_len: int = 240) -> str:
    compact = re.sub(r"\s+", " ", content).strip()
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 3].rstrip() + "..."


class RAGService:
    """Document ingestion, overlapping chunking, vector indexing, semantic search, and grounded QA."""

    def __init__(self, db: Database, llm: LLMService, settings: Settings) -> None:
        self.db = db
        self.llm = llm
        self.settings = settings

    def seed_sample_documents_if_empty(self) -> int:
        sample_dir = self.settings.resolved_sample_data_dir()
        if not sample_dir.exists():
            return 0

        seeded = 0
        seed_groups: list[tuple[str, list[Path]]] = [
            (
                "ecommerce",
                [
                    p
                    for p in sorted(sample_dir.iterdir())
                    if p.is_file() and p.suffix.lower() in ALLOWED_EXTENSIONS
                ],
            )
        ]
        for industry in ("healthcare", "b2b_saas"):
            ind_dir = sample_dir / industry
            if ind_dir.exists() and ind_dir.is_dir():
                seed_groups.append(
                    (
                        industry,
                        [
                            p
                            for p in sorted(ind_dir.iterdir())
                            if p.is_file() and p.suffix.lower() in ALLOWED_EXTENSIONS
                        ],
                    )
                )

        for industry, files in seed_groups:
            with self.db.connection() as conn:
                existing_rows = conn.execute(
                    """
                    SELECT id, filename, content_hash
                    FROM documents
                    WHERE industry = ? AND owner_id = ?
                    """,
                    (industry, SYSTEM_DOCUMENT_OWNER),
                ).fetchall()
            existing_by_name = {r["filename"]: r for r in existing_rows}

            for file_path in files:
                raw_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()
                existing = existing_by_name.get(file_path.name)
                if existing is not None:
                    if existing["content_hash"] == raw_hash:
                        continue
                    # Refresh updated system seed document while preserving all user-uploaded docs
                    with self.db.connection() as conn:
                        conn.execute(
                            "DELETE FROM documents WHERE id = ? AND owner_id = ?",
                            (existing["id"], SYSTEM_DOCUMENT_OWNER),
                        )
                self._ingest_sample_path(file_path, industry=industry)
                seeded += 1
        return seeded

    def _ingest_sample_path(self, file_path: Path, *, industry: str) -> None:
        raw = file_path.read_bytes()
        ctype = (
            "text/markdown"
            if file_path.suffix.lower() == ".md"
            else "application/pdf"
            if file_path.suffix.lower() == ".pdf"
            else "text/plain"
        )
        try:
            self.ingest_file(
                file_path.name,
                raw,
                content_type=ctype,
                industry=industry,
                enforce_upload_limit=False,
            )
        except LLMProviderError as exc:
            logger.warning(
                "Sample seed embedding fell back to deterministic vectors for %s (%s): %s",
                file_path.name,
                industry,
                exc.error_code,
            )
            self.ingest_file(
                file_path.name,
                raw,
                content_type=ctype,
                industry=industry,
                enforce_upload_limit=False,
                use_deterministic_embeddings=True,
            )

    def ingest_file(
        self,
        filename: str,
        raw_bytes: bytes,
        content_type: str = "application/octet-stream",
        *,
        industry: str = "ecommerce",
        owner_id: str = SYSTEM_DOCUMENT_OWNER,
        enforce_upload_limit: bool = True,
        use_deterministic_embeddings: bool = False,
    ) -> DocumentInfo:
        safe_filename = re.split(r"[\\/]", (filename or "").strip())[-1]
        normalized_owner = (owner_id or SYSTEM_DOCUMENT_OWNER).strip() or SYSTEM_DOCUMENT_OWNER
        normalized_industry = (industry or "ecommerce").strip().lower()
        if normalized_industry not in {"ecommerce", "healthcare", "b2b_saas"}:
            normalized_industry = "ecommerce"
        text = extract_text_from_bytes(
            safe_filename,
            raw_bytes,
            max_file_size_bytes=(
                self.settings.max_upload_bytes
                if enforce_upload_limit
                else MAX_FILE_SIZE_BYTES
            ),
        )
        chunks = split_into_overlapping_chunks(
            text,
            chunk_size=self.settings.rag_chunk_size,
            overlap=self.settings.rag_chunk_overlap,
        )
        chunk_texts = [str(c["content"]) for c in chunks]
        embeddings = (
            [deterministic_embed(t) for t in chunk_texts]
            if use_deterministic_embeddings
            else self.llm.embed_texts(chunk_texts)
        )

        doc_id = f"doc_{uuid.uuid4().hex[:10]}"
        now = utc_now_iso()
        content_hash = hashlib.sha256(raw_bytes).hexdigest()

        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, filename, content_type, file_size, chunk_count, content_hash, industry, owner_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    safe_filename,
                    content_type or "application/octet-stream",
                    len(raw_bytes),
                    len(chunks),
                    content_hash,
                    normalized_industry,
                    normalized_owner,
                    now,
                ),
            )
            for chunk, embedding in zip(chunks, embeddings):
                chunk_id = f"chk_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    """
                    INSERT INTO chunks (
                        id, doc_id, filename, chunk_index, char_start, char_end,
                        content, embedding_json, industry, owner_id, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        chunk_id,
                        doc_id,
                        safe_filename,
                        int(chunk["chunk_index"]),
                        int(chunk["char_start"]),
                        int(chunk["char_end"]),
                        str(chunk["content"]),
                        json.dumps(embedding),
                        normalized_industry,
                        normalized_owner,
                        now,
                    ),
                )

        return DocumentInfo(
            id=doc_id,
            filename=safe_filename,
            content_type=content_type or "application/octet-stream",
            file_size=len(raw_bytes),
            chunk_count=len(chunks),
            industry=normalized_industry,
            is_custom=normalized_owner != SYSTEM_DOCUMENT_OWNER,
            created_at=now,
        )

    def list_documents(
        self,
        *,
        industry: str | None = None,
        owner_id: str | None = None,
    ) -> DocumentListResponse:
        normalized = (industry or "ecommerce").strip().lower()
        scoped_owner = owner_id.strip() if owner_id and owner_id.strip() else None
        with self.db.connection() as conn:
            if normalized == "all":
                if scoped_owner and scoped_owner != SYSTEM_DOCUMENT_OWNER:
                    rows = conn.execute(
                        """
                        SELECT id, filename, content_type, file_size, chunk_count, industry, owner_id, created_at
                        FROM documents
                        WHERE owner_id IN (?, ?)
                        ORDER BY created_at DESC, filename ASC
                        """,
                        (SYSTEM_DOCUMENT_OWNER, scoped_owner),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT id, filename, content_type, file_size, chunk_count, industry, owner_id, created_at
                        FROM documents
                        WHERE owner_id = ?
                        ORDER BY created_at DESC, filename ASC
                        """,
                        (SYSTEM_DOCUMENT_OWNER,),
                    ).fetchall()
            else:
                if scoped_owner and scoped_owner != SYSTEM_DOCUMENT_OWNER:
                    rows = conn.execute(
                        """
                        SELECT id, filename, content_type, file_size, chunk_count, industry, owner_id, created_at
                        FROM documents
                        WHERE industry = ? AND owner_id IN (?, ?)
                        ORDER BY created_at DESC, filename ASC
                        """,
                        (normalized, SYSTEM_DOCUMENT_OWNER, scoped_owner),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT id, filename, content_type, file_size, chunk_count, industry, owner_id, created_at
                        FROM documents
                        WHERE industry = ? AND owner_id = ?
                        ORDER BY created_at DESC, filename ASC
                        """,
                        (normalized, SYSTEM_DOCUMENT_OWNER),
                    ).fetchall()

        docs = [
            DocumentInfo(
                id=r["id"],
                filename=r["filename"],
                content_type=r["content_type"],
                file_size=r["file_size"],
                chunk_count=r["chunk_count"],
                industry=r["industry"],
                is_custom=r["owner_id"] != SYSTEM_DOCUMENT_OWNER,
                created_at=r["created_at"],
            )
            for r in rows
        ]
        return DocumentListResponse(
            documents=docs,
            total_documents=len(docs),
            total_chunks=sum(d.chunk_count for d in docs),
        )

    def get_document_chunks(
        self, doc_id: str, *, owner_id: str
    ) -> DocumentChunksResponse:
        with self.db.connection() as conn:
            doc_row = conn.execute(
                """
                SELECT id, filename, content_type, file_size, chunk_count, industry, owner_id, created_at
                FROM documents
                WHERE id = ?
                """,
                (doc_id,),
            ).fetchone()
            if doc_row is None:
                raise DocumentNotFoundError(f"Document '{doc_id}' not found.")
            doc_owner = doc_row["owner_id"]
            if doc_owner != SYSTEM_DOCUMENT_OWNER and doc_owner != owner_id:
                raise DocumentAccessDeniedError(
                    f"Access denied to document '{doc_id}'."
                )

            chunk_rows = conn.execute(
                """
                SELECT id, doc_id, chunk_index, char_start, char_end, content
                FROM chunks
                WHERE doc_id = ?
                ORDER BY chunk_index ASC
                """,
                (doc_id,),
            ).fetchall()

        doc_info = DocumentInfo(
            id=doc_row["id"],
            filename=doc_row["filename"],
            content_type=doc_row["content_type"],
            file_size=doc_row["file_size"],
            chunk_count=doc_row["chunk_count"],
            industry=doc_row["industry"],
            is_custom=doc_row["owner_id"] != SYSTEM_DOCUMENT_OWNER,
            created_at=doc_row["created_at"],
        )
        chunks = [
            DocumentChunkItem(
                id=r["id"],
                doc_id=r["doc_id"],
                chunk_index=r["chunk_index"],
                char_start=r["char_start"],
                char_end=r["char_end"],
                content=r["content"],
            )
            for r in chunk_rows
        ]
        return DocumentChunksResponse(
            document=doc_info,
            chunks=chunks,
            total_chunks=len(chunks),
        )

    def delete_document(
        self, doc_id: str, *, owner_id: str
    ) -> DocumentDeleteResponse:
        with self.db.connection() as conn:
            doc_row = conn.execute(
                """
                SELECT id, filename, chunk_count, owner_id
                FROM documents
                WHERE id = ?
                """,
                (doc_id,),
            ).fetchone()
            if doc_row is None:
                raise DocumentNotFoundError(f"Document '{doc_id}' not found.")
            doc_owner = doc_row["owner_id"]
            if doc_owner == SYSTEM_DOCUMENT_OWNER:
                raise DocumentAccessDeniedError(
                    "Seed system documents are read-only and cannot be deleted."
                )
            if doc_owner != owner_id:
                raise DocumentAccessDeniedError(
                    f"Access denied: you do not have permission to delete document '{doc_id}'."
                )

            chunk_cursor = conn.execute(
                "DELETE FROM chunks WHERE doc_id = ?", (doc_id,)
            )
            conn.execute(
                "DELETE FROM documents WHERE id = ? AND owner_id = ?",
                (doc_id, owner_id),
            )
            deleted_chunks = (
                chunk_cursor.rowcount
                if chunk_cursor.rowcount >= 0
                else int(doc_row["chunk_count"])
            )

        return DocumentDeleteResponse(
            deleted=True,
            doc_id=doc_row["id"],
            filename=doc_row["filename"],
            deleted_chunks=deleted_chunks,
            message=f"Deleted '{doc_row['filename']}' and {deleted_chunks} chunks.",
        )

    def search(
        self,
        query: str,
        top_k: int | None = None,
        *,
        industry: str | None = None,
        owner_id: str | None = None,
    ) -> SearchResponse:
        k = top_k or self.settings.rag_top_k
        threshold = self.settings.rag_similarity_threshold
        query_vec = self.llm.embed_text(query)
        normalized_ind = (industry or "").strip().lower()
        scoped_owner = owner_id.strip() if owner_id and owner_id.strip() else None

        with self.db.connection() as conn:
            if normalized_ind and normalized_ind != "all":
                if scoped_owner and scoped_owner != SYSTEM_DOCUMENT_OWNER:
                    rows = conn.execute(
                        """
                        SELECT doc_id, filename, chunk_index, char_start, char_end, content, embedding_json
                        FROM chunks
                        WHERE industry = ? AND owner_id IN (?, ?)
                        """,
                        (normalized_ind, SYSTEM_DOCUMENT_OWNER, scoped_owner),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT doc_id, filename, chunk_index, char_start, char_end, content, embedding_json
                        FROM chunks
                        WHERE industry = ? AND owner_id = ?
                        """,
                        (normalized_ind, SYSTEM_DOCUMENT_OWNER),
                    ).fetchall()
            else:
                if scoped_owner and scoped_owner != SYSTEM_DOCUMENT_OWNER:
                    rows = conn.execute(
                        """
                        SELECT doc_id, filename, chunk_index, char_start, char_end, content, embedding_json
                        FROM chunks
                        WHERE owner_id IN (?, ?)
                        """,
                        (SYSTEM_DOCUMENT_OWNER, scoped_owner),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT doc_id, filename, chunk_index, char_start, char_end, content, embedding_json
                        FROM chunks
                        WHERE owner_id = ?
                        """,
                        (SYSTEM_DOCUMENT_OWNER,),
                    ).fetchall()

        scored: list[SearchChunkResult] = []
        for row in rows:
            chunk_vec = json.loads(row["embedding_json"])
            score = round(cosine_similarity(query_vec, chunk_vec), 4)
            scored.append(
                SearchChunkResult(
                    doc_id=row["doc_id"],
                    filename=row["filename"],
                    chunk_index=row["chunk_index"],
                    char_start=row["char_start"],
                    char_end=row["char_end"],
                    score=score,
                    content=row["content"],
                    excerpt=build_excerpt(row["content"]),
                )
            )

        scored.sort(key=lambda item: item.score, reverse=True)
        top_results = scored[:k]
        top_score = top_results[0].score if top_results else 0.0
        insufficient = (len(top_results) == 0) or (top_score < threshold)

        return SearchResponse(
            query=query,
            top_k=k,
            threshold=threshold,
            insufficient_evidence=insufficient,
            results=top_results,
        )

    def query(
        self,
        query: str,
        top_k: int | None = None,
        *,
        industry: str | None = None,
        owner_id: str | None = None,
        retrieval_query: str | None = None,
        conversation_history: Sequence[dict[str, str]] | None = None,
        active_record_context: str | None = None,
    ) -> RagQueryResponse:
        effective_search_query = (
            retrieval_query.strip()
            if retrieval_query and retrieval_query.strip()
            else query
        )
        search_res = self.search(
            query=effective_search_query,
            top_k=top_k,
            industry=industry,
            owner_id=owner_id,
        )
        top_score = search_res.results[0].score if search_res.results else 0.0

        if search_res.insufficient_evidence:
            refusal_answer = (
                (
                    "Hiện chưa có đủ bằng chứng trong kho tri thức để trả lời chính xác "
                    "câu hỏi này. Bạn vui lòng tải lên tài liệu liên quan hoặc yêu cầu "
                    "kết nối với nhân viên hỗ trợ."
                )
                if is_vietnamese_text(query)
                else (
                    "There is insufficient evidence in the indexed knowledge base to answer "
                    "that question reliably. Please upload relevant documentation or ask to be "
                    "connected with a human support specialist."
                )
            )
            return RagQueryResponse(
                query=query,
                answer=refusal_answer,
                insufficient_evidence=True,
                citations=[],
                top_score=top_score,
                threshold=search_res.threshold,
                provider_used=self.llm.provider,
            )

        # Keep citations that are meaningfully relevant relative to threshold
        min_cite_score = max(search_res.threshold * 0.75, 0.14)
        relevant_chunks = [
            c for c in search_res.results if c.score >= min_cite_score
        ] or [search_res.results[0]]

        gen_result = self.llm.generate_rag_answer_with_metadata(
            query,
            relevant_chunks,
            conversation_history=conversation_history,
            active_record_context=active_record_context,
        )
        citations = [
            Citation(
                doc_id=c.doc_id,
                filename=c.filename,
                chunk_index=c.chunk_index,
                char_start=c.char_start,
                char_end=c.char_end,
                score=c.score,
                excerpt=c.excerpt,
            )
            for c in relevant_chunks
        ]

        return RagQueryResponse(
            query=query,
            answer=gen_result.text,
            insufficient_evidence=False,
            citations=citations,
            top_score=top_score,
            threshold=search_res.threshold,
            provider_used=gen_result.provider_used,
            fallback_from=gen_result.fallback_from,
            fallback_reason=gen_result.fallback_reason,
        )
