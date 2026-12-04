"""Role-tagged hybrid RAG: ingestion, header-aware chunking, RRF retrieval, and reranking."""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from pypdf import PdfReader
from sqlalchemy import cast, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session, sessionmaker

from core.gateway import LLMGateway
from core.models import DocumentChunk
from core.tracing import TraceSession

_HEADER_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_LOGGER = logging.getLogger(__name__)


@dataclass
class ChunkRecord:
    """In-memory representation of a document chunk and its retrieval score."""

    id: int | None = None
    source: str = ""
    department: str = ""
    allowed_roles: list[str] = field(default_factory=list)
    chunk_index: int = 0
    section: str = ""
    content: str = ""
    embedding: list[float] | None = None
    score: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


def load_document_text(path: Path) -> str:
    """Load plain text from .md, .txt, or .pdf files."""
    suffix = path.suffix.lower()
    if suffix in {".md", ".txt"}:
        return path.read_text(encoding="utf-8")
    if suffix == ".pdf":
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip()
    raise ValueError(f"Unsupported document extension: {suffix}")


def _split_with_overlap(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split text into chunks of at most max_chars with overlap."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    step = max(1, max_chars - overlap)
    parts: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + max_chars)
        parts.append(cleaned[start:end].strip())
        if end >= len(cleaned):
            break
        start += step
    return [part for part in parts if part]


def chunk_text(
    text: str,
    *,
    source: str,
    department: str,
    allowed_roles: list[str],
    max_chars: int = 800,
    overlap: int = 100,
) -> list[ChunkRecord]:
    """Split markdown or plain text into header-aware, role-tagged ChunkRecords."""
    sections: list[tuple[str, str]] = []
    current_header = ""
    buffer: list[str] = []

    for line in text.splitlines():
        match = _HEADER_RE.match(line)
        if match:
            if buffer:
                sections.append((current_header, "\n".join(buffer)))
                buffer = []
            current_header = match.group(2).strip()
        else:
            buffer.append(line)

    if buffer:
        sections.append((current_header, "\n".join(buffer)))

    chunks: list[ChunkRecord] = []
    chunk_idx = 0
    for section, body in sections:
        for part in _split_with_overlap(body, max_chars=max_chars, overlap=overlap):
            chunks.append(
                ChunkRecord(
                    source=source,
                    department=department,
                    allowed_roles=list(allowed_roles),
                    chunk_index=chunk_idx,
                    section=section,
                    content=part,
                )
            )
            chunk_idx += 1
    return chunks


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _is_role_allowed(allowed_roles: list[str], role: str) -> bool:
    return "*" in allowed_roles or role in allowed_roles


class ChunkStore(Protocol):
    """Storage backend interface for document chunks."""

    def add_chunks(self, chunks: list[ChunkRecord]) -> list[int]:
        """Persist chunks and return their assigned IDs."""

    def search_candidates(
        self,
        query: str,
        query_embedding: list[float],
        *,
        role: str,
        department: str | None = None,
        limit: int = 20,
    ) -> tuple[list[ChunkRecord], list[ChunkRecord]]:
        """Return (vector_ranked, keyword_ranked) candidates permitted for role."""


class InMemoryChunkStore:
    """In-memory ChunkStore implementation for unit tests and local evaluation."""

    def __init__(self) -> None:
        self._chunks: list[ChunkRecord] = []
        self._next_id = 1

    def add_chunks(self, chunks: list[ChunkRecord]) -> list[int]:
        ids: list[int] = []
        for chunk in chunks:
            assigned_id = chunk.id if chunk.id is not None else self._next_id
            self._next_id = max(self._next_id + 1, assigned_id + 1)
            stored = ChunkRecord(
                id=assigned_id,
                source=chunk.source,
                department=chunk.department,
                allowed_roles=list(chunk.allowed_roles),
                chunk_index=chunk.chunk_index,
                section=chunk.section,
                content=chunk.content,
                embedding=list(chunk.embedding) if chunk.embedding is not None else None,
                score=chunk.score,
                metadata=dict(chunk.metadata),
            )
            self._chunks.append(stored)
            ids.append(assigned_id)
        return ids

    def search_candidates(
        self,
        query: str,
        query_embedding: list[float],
        *,
        role: str,
        department: str | None = None,
        limit: int = 20,
    ) -> tuple[list[ChunkRecord], list[ChunkRecord]]:
        permitted = [
            c
            for c in self._chunks
            if _is_role_allowed(c.allowed_roles, role)
            and (department is None or c.department == department)
        ]

        vector_ranked = sorted(
            [c for c in permitted if c.embedding is not None],
            key=lambda c: _cosine_similarity(query_embedding, c.embedding or []),
            reverse=True,
        )[:limit]

        query_tokens = set(_tokenize(query))
        keyword_scored: list[tuple[int, ChunkRecord]] = []
        for chunk in permitted:
            chunk_tokens = set(_tokenize(f"{chunk.section} {chunk.content}"))
            overlap = len(query_tokens & chunk_tokens)
            if overlap > 0:
                keyword_scored.append((overlap, chunk))
        keyword_scored.sort(key=lambda pair: pair[0], reverse=True)
        keyword_ranked = [pair[1] for pair in keyword_scored[:limit]]

        return vector_ranked, keyword_ranked


class PgVectorChunkStore:
    """PostgreSQL + pgvector ChunkStore implementation."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    @staticmethod
    def _to_record(row: DocumentChunk) -> ChunkRecord:
        return ChunkRecord(
            id=row.id,
            source=row.source,
            department=row.department,
            allowed_roles=list(row.allowed_roles),
            chunk_index=row.chunk_index,
            section=row.section,
            content=row.content,
            embedding=list(row.embedding) if row.embedding is not None else None,
            metadata=dict(row.metadata_json),
        )

    def add_chunks(self, chunks: list[ChunkRecord]) -> list[int]:
        with self._session_factory() as session:
            rows = [
                DocumentChunk(
                    source=c.source,
                    department=c.department,
                    allowed_roles=list(c.allowed_roles),
                    chunk_index=c.chunk_index,
                    section=c.section,
                    content=c.content,
                    metadata_json=dict(c.metadata),
                    embedding=c.embedding,
                )
                for c in chunks
            ]
            session.add_all(rows)
            session.commit()
            return [row.id for row in rows]

    def search_candidates(
        self,
        query: str,
        query_embedding: list[float],
        *,
        role: str,
        department: str | None = None,
        limit: int = 20,
    ) -> tuple[list[ChunkRecord], list[ChunkRecord]]:
        roles_col = cast(DocumentChunk.allowed_roles, JSONB)
        role_filter = or_(
            roles_col.contains([role]),
            roles_col.contains(["*"]),
        )
        filters = [role_filter]
        if department is not None:
            filters.append(DocumentChunk.department == department)

        with self._session_factory() as session:
            if query_embedding:
                vec_stmt = (
                    select(DocumentChunk)
                    .where(*filters, DocumentChunk.embedding.is_not(None))
                    .order_by(DocumentChunk.embedding.cosine_distance(query_embedding))
                    .limit(limit)
                )
                vector_rows = session.scalars(vec_stmt).all()
            else:
                vector_rows = []

            tokens = _tokenize(query)
            if tokens:
                keyword_filters = [DocumentChunk.content.ilike(f"%{tok}%") for tok in tokens]
                kw_stmt = (
                    select(DocumentChunk)
                    .where(*filters, or_(*keyword_filters))
                    .limit(limit)
                )
                keyword_rows = session.scalars(kw_stmt).all()
            else:
                keyword_rows = []

        return [self._to_record(r) for r in vector_rows], [
            self._to_record(r) for r in keyword_rows
        ]


class HybridRetriever:
    """Coordinates document ingestion, role-filtered RRF retrieval, and reranking."""

    def __init__(
        self,
        gateway: LLMGateway,
        store: ChunkStore,
        *,
        keyword_fallback_on_embed_error: bool | None = None,
    ) -> None:
        self.gateway = gateway
        self.store = store
        self.keyword_fallback_on_embed_error = (
            gateway.settings.rag_keyword_fallback_on_embed_error
            if keyword_fallback_on_embed_error is None
            else keyword_fallback_on_embed_error
        )

    def ingest(
        self,
        path: Path,
        *,
        department: str,
        allowed_roles: list[str],
        trace: TraceSession | None = None,
    ) -> int:
        """Load, chunk, embed, and persist a document into the chunk store."""
        text = load_document_text(path)
        chunks = chunk_text(
            text,
            source=path.name,
            department=department,
            allowed_roles=allowed_roles,
        )
        if not chunks:
            return 0

        embeddings = self.gateway.embed(
            [c.content for c in chunks],
            department=department,
            workflow="rag_ingest",
            trace=trace,
        )
        for chunk, emb in zip(chunks, embeddings, strict=True):
            chunk.embedding = emb

        self.store.add_chunks(chunks)
        return len(chunks)

    def retrieve(
        self,
        query: str,
        *,
        role: str,
        department: str | None = None,
        top_k: int = 5,
        trace: TraceSession | None = None,
    ) -> list[ChunkRecord]:
        """Retrieve role-authorized chunks using RRF hybrid fusion and lightweight reranking."""

        def _run() -> list[ChunkRecord]:
            try:
                query_embedding = self.gateway.embed(
                    [query],
                    department=department or "general",
                    workflow="rag_retrieve",
                    trace=trace,
                )[0]
            except Exception as exc:
                if not self.keyword_fallback_on_embed_error:
                    raise
                _LOGGER.warning(
                    "Embedding failed during retrieval; falling back to keyword-only search "
                    "(role=%s, department=%s, error=%s: %s)",
                    role,
                    department,
                    type(exc).__name__,
                    exc,
                )
                query_embedding = []

            vector_hits, keyword_hits = self.store.search_candidates(
                query,
                query_embedding,
                role=role,
                department=department,
                limit=max(top_k * 4, 20),
            )

            rrf_scores: dict[int, float] = {}
            by_id: dict[int, ChunkRecord] = {}
            for rank, chunk in enumerate(vector_hits, start=1):
                if not _is_role_allowed(chunk.allowed_roles, role) or chunk.id is None:
                    continue
                by_id[chunk.id] = chunk
                rrf_scores[chunk.id] = rrf_scores.get(chunk.id, 0.0) + 1.0 / (60 + rank)

            for rank, chunk in enumerate(keyword_hits, start=1):
                if not _is_role_allowed(chunk.allowed_roles, role) or chunk.id is None:
                    continue
                by_id[chunk.id] = chunk
                rrf_scores[chunk.id] = rrf_scores.get(chunk.id, 0.0) + 1.0 / (60 + rank)

            reranked = self._rerank(query, list(by_id.values()), rrf_scores)
            return reranked[:top_k]

        if trace is not None:
            with trace.span(
                "rag.retrieve",
                "retrieval",
                metadata={"role": role, "department": department, "top_k": top_k},
            ) as span:
                results = _run()
                span.metadata["returned_count"] = len(results)
                return results

        return _run()

    @staticmethod
    def _rerank(
        query: str,
        candidates: list[ChunkRecord],
        rrf_scores: dict[int, float],
    ) -> list[ChunkRecord]:
        """Combine RRF score with token-overlap ratio and exact-phrase boost."""
        query_lower = query.strip().lower()
        query_tokens = set(_tokenize(query))

        scored: list[ChunkRecord] = []
        for chunk in candidates:
            assert chunk.id is not None
            base_rrf = rrf_scores.get(chunk.id, 0.0)
            chunk_tokens = set(_tokenize(f"{chunk.section} {chunk.content}"))
            overlap_ratio = (
                len(query_tokens & chunk_tokens) / len(query_tokens) if query_tokens else 0.0
            )
            phrase_boost = 0.05 if query_lower and query_lower in chunk.content.lower() else 0.0
            combined = base_rrf + 0.02 * overlap_ratio + phrase_boost
            scored.append(
                ChunkRecord(
                    id=chunk.id,
                    source=chunk.source,
                    department=chunk.department,
                    allowed_roles=list(chunk.allowed_roles),
                    chunk_index=chunk.chunk_index,
                    section=chunk.section,
                    content=chunk.content,
                    embedding=chunk.embedding,
                    score=combined,
                    metadata=dict(chunk.metadata),
                )
            )

        scored.sort(key=lambda c: c.score, reverse=True)
        return scored
