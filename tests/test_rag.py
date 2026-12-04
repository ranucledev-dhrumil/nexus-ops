"""Unit tests for role-tagged hybrid RAG and document chunking."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from core.config import Settings
from core.gateway import LLMGateway
from core.rag import ChunkRecord, HybridRetriever, InMemoryChunkStore, chunk_text
from core.tracing import Tracer


class DeterministicEmbedClient:
    """Fake OpenAI client producing deterministic keyword-sensitive embeddings."""

    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=None)
        self.embeddings = self

    def create(self, *, model: str, input: list[str]):
        vectors: list[list[float]] = []
        for text in input:
            lower = text.lower()
            vectors.append(
                [
                    1.0 if "procurement" in lower or "quote" in lower else 0.1,
                    1.0 if "approval" in lower or "threshold" in lower else 0.1,
                    1.0 if "security" in lower or "deployment" in lower else 0.1,
                ]
            )
        return SimpleNamespace(
            data=[SimpleNamespace(embedding=vec) for vec in vectors],
            usage=SimpleNamespace(prompt_tokens=10 * len(input), total_tokens=10 * len(input)),
        )


def test_markdown_chunking_preserves_headers_and_tags() -> None:
    """Header-aware chunking preserves section titles, department, and allowed_roles."""
    doc = (
        "# Procurement Policy\n"
        "All vendor quotes must be logged.\n\n"
        "## Approval Threshold\n"
        "Quotes above Rs 1,00,000 require Finance Manager approval.\n"
    )
    chunks = chunk_text(
        doc,
        source="procurement_policy.md",
        department="finance",
        allowed_roles=["FINANCE", "ADMIN"],
    )

    assert len(chunks) == 2
    assert chunks[0].section == "Procurement Policy"
    assert chunks[1].section == "Approval Threshold"
    assert all(c.department == "finance" for c in chunks)
    assert all(c.allowed_roles == ["FINANCE", "ADMIN"] for c in chunks)


def test_pdf_ingestion_stores_chunks(tmp_path: Path, monkeypatch) -> None:
    """PDF documents are loaded via PdfReader, chunked, embedded, and stored."""
    pdf_path = tmp_path / "vendor_contract.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n%fake-pdf-bytes\n")

    fake_reader = SimpleNamespace(
        pages=[SimpleNamespace(extract_text=lambda: "Vendor quote pricing and approval rules.")]
    )
    monkeypatch.setattr("core.rag.PdfReader", lambda _path: fake_reader)

    gateway = LLMGateway(settings=Settings(_env_file=None), client=DeterministicEmbedClient())
    store = InMemoryChunkStore()
    retriever = HybridRetriever(gateway=gateway, store=store)

    count = retriever.ingest(pdf_path, department="finance", allowed_roles=["FINANCE"])

    assert count == 1
    results = retriever.retrieve("vendor quote", role="FINANCE")
    assert len(results) == 1
    assert results[0].source == "vendor_contract.pdf"


def test_hybrid_retrieval_ranks_relevant_chunks(tmp_path: Path) -> None:
    """Hybrid retrieval combines vector and keyword signals to rank the best match first."""
    policy_path = tmp_path / "policies.md"
    policy_path.write_text(
        "# IT Security\n"
        "Production deployment requires security review.\n\n"
        "# Procurement\n"
        "Vendor quote approval threshold is Rs 1,00,000.\n",
        encoding="utf-8",
    )

    gateway = LLMGateway(settings=Settings(_env_file=None), client=DeterministicEmbedClient())
    retriever = HybridRetriever(gateway=gateway, store=InMemoryChunkStore())
    retriever.ingest(policy_path, department="general", allowed_roles=["*"])

    hits = retriever.retrieve("quote approval threshold", role="GUEST", top_k=2)

    assert len(hits) == 2
    assert hits[0].section == "Procurement"
    assert hits[0].score >= hits[1].score


def test_restricted_role_isolation_blocks_guest_from_finance(tmp_path: Path) -> None:
    """Blueprint check: GUEST role querying FINANCE material receives zero chunks."""
    finance_doc = tmp_path / "finance_policy.txt"
    finance_doc.write_text(
        "Confidential FINANCE procurement approval threshold and vendor bank rules.",
        encoding="utf-8",
    )

    gateway = LLMGateway(settings=Settings(_env_file=None), client=DeterministicEmbedClient())
    retriever = HybridRetriever(gateway=gateway, store=InMemoryChunkStore())
    retriever.ingest(finance_doc, department="finance", allowed_roles=["FINANCE", "ADMIN"])

    guest_hits = retriever.retrieve("procurement approval threshold", role="GUEST")
    finance_hits = retriever.retrieve("procurement approval threshold", role="FINANCE")

    assert guest_hits == []
    assert len(finance_hits) == 1
    assert "Confidential FINANCE" in finance_hits[0].content


def test_retrieve_records_retrieval_span(tmp_path: Path) -> None:
    """HybridRetriever.retrieve records a 'retrieval' span on TraceSession."""
    doc = tmp_path / "it_policy.md"
    doc.write_text("# Security\nDeployment compliance checklist.", encoding="utf-8")

    settings = Settings(_env_file=None)
    tracer = Tracer(settings)
    gateway = LLMGateway(settings=settings, client=DeterministicEmbedClient())
    retriever = HybridRetriever(gateway=gateway, store=InMemoryChunkStore())
    retriever.ingest(doc, department="it", allowed_roles=["IT_LEAD"])

    with tracer.start_trace("it-change", workflow="it_change", department="it") as trace:
        hits = retriever.retrieve(
            "deployment compliance",
            role="IT_LEAD",
            department="it",
            top_k=3,
            trace=trace,
        )

    assert len(hits) == 1
    retrieval_spans = [s for s in trace.spans if s.kind == "retrieval"]
    assert len(retrieval_spans) == 1
    assert retrieval_spans[0].metadata["role"] == "IT_LEAD"
    assert retrieval_spans[0].metadata["returned_count"] == 1


def test_keyword_fallback_logs_warning_and_blocks_guest_role(caplog) -> None:
    """When embed() raises, keyword fallback logs a WARNING, blocks GUEST, and respects toggle."""

    class FailingEmbedClient:
        def __init__(self) -> None:
            self.chat = SimpleNamespace(completions=None)
            self.embeddings = self

        def create(self, *, model: str, input: list[str]):
            raise RuntimeError("embed service unavailable")

    settings = Settings(_env_file=None)
    gateway = LLMGateway(settings=settings, client=FailingEmbedClient())
    store = InMemoryChunkStore()
    store.add_chunks(
        [
            ChunkRecord(
                source="finance_policy.md",
                department="finance",
                allowed_roles=["FINANCE", "ADMIN"],
                chunk_index=0,
                section="Approval",
                content="Procurement approval threshold is Rs 1,00,000.",
                embedding=[1.0, 0.0, 0.0],
            )
        ]
    )

    retriever = HybridRetriever(gateway=gateway, store=store)
    with caplog.at_level("WARNING", logger="core.rag"):
        guest_hits = retriever.retrieve("approval threshold", role="GUEST", department="finance")
        finance_hits = retriever.retrieve(
            "approval threshold", role="FINANCE", department="finance"
        )

    assert guest_hits == []
    assert len(finance_hits) == 1
    assert any("falling back to keyword-only search" in rec.message for rec in caplog.records)

    strict_retriever = HybridRetriever(
        gateway=gateway,
        store=store,
        keyword_fallback_on_embed_error=False,
    )
    with pytest.raises(RuntimeError, match="embed service unavailable"):
        strict_retriever.retrieve("approval threshold", role="FINANCE", department="finance")
