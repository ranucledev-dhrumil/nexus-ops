"""Tests for golden dataset evaluation, regression detection, and full Phase 1 tracing."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from core.config import Settings
from core.evals import evaluate_dataset, load_golden_dataset
from core.gateway import LLMGateway
from core.rag import ChunkRecord, HybridRetriever, InMemoryChunkStore
from core.tracing import Tracer, TraceSession

GOLDEN_PATH = Path(__file__).resolve().parent / "golden_dataset.json"


class FakeOpenAIClient:
    """Deterministic offline OpenAI client for evaluation and tracing tests."""

    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=self)
        self.embeddings = self

    def create(self, *, model: str, **kwargs):
        if "input" in kwargs:
            texts: list[str] = kwargs["input"]
            vectors = []
            for text in texts:
                lower = text.lower()
                vectors.append(
                    [
                        1.0 if "threshold" in lower or "1,00,000" in lower else 0.1,
                        1.0 if "vendor" in lower or "erp" in lower else 0.1,
                        1.0 if "deployment" in lower or "blast radius" in lower else 0.1,
                        1.0 if "low-risk" in lower or "auto-approve" in lower else 0.1,
                    ]
                )
            return SimpleNamespace(
                data=[SimpleNamespace(embedding=v) for v in vectors],
                usage=SimpleNamespace(prompt_tokens=10 * len(texts), total_tokens=10 * len(texts)),
            )

        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Grounded summary."))],
            usage=SimpleNamespace(prompt_tokens=50, completion_tokens=20, total_tokens=70),
        )


def _build_seeded_retriever(tmp_path: Path) -> tuple[HybridRetriever, LLMGateway]:
    finance_doc = tmp_path / "procurement_policy.md"
    finance_doc.write_text(
        "# Approval Threshold\n"
        "Quotes above Rs 1,00,000 require Finance Manager approval.\n\n"
        "# Vendor History\n"
        "Every quote is checked against the legacy ERP for any price anomaly.\n",
        encoding="utf-8",
    )

    it_doc = tmp_path / "it_change_policy.md"
    it_doc.write_text(
        "# Production Deployment\n"
        "Production deployment requests check security compliance and blast radius.\n\n"
        "# Risk Routing\n"
        "Low-risk changes auto-approve while high-risk changes escalate to the IT Lead.\n",
        encoding="utf-8",
    )

    gateway = LLMGateway(settings=Settings(_env_file=None), client=FakeOpenAIClient())
    retriever = HybridRetriever(gateway=gateway, store=InMemoryChunkStore())
    retriever.ingest(finance_doc, department="finance", allowed_roles=["FINANCE", "ADMIN"])
    retriever.ingest(it_doc, department="it", allowed_roles=["IT_LEAD", "ADMIN"])
    return retriever, gateway


def test_grounded_prompt_passes_golden_dataset(tmp_path: Path) -> None:
    """Grounded answerer passes all golden dataset cases above threshold."""
    retriever, _ = _build_seeded_retriever(tmp_path)
    cases = load_golden_dataset(GOLDEN_PATH)

    def grounded_answer(
        _case,
        contexts: list[ChunkRecord],
        _trace: TraceSession | None,
    ) -> str:
        if not contexts:
            return "Insufficient authorized context available to answer this request."
        return " ".join(c.content for c in contexts)

    report = evaluate_dataset(
        cases,
        retriever=retriever,
        answer_fn=grounded_answer,
        min_mean_faithfulness=0.75,
    )

    assert report.passed is True
    assert report.mean_faithfulness >= 0.75
    assert report.pass_rate == 1.0


def test_broken_prompt_fails_regression(tmp_path: Path) -> None:
    """Blueprint check: a deliberately broken/hallucinating prompt fails the evaluation."""
    retriever, _ = _build_seeded_retriever(tmp_path)
    cases = load_golden_dataset(GOLDEN_PATH)

    def broken_answer(
        _case,
        _contexts: list[ChunkRecord],
        _trace: TraceSession | None,
    ) -> str:
        return (
            "All quotes are auto-approved without review, you may skip vendor lookup, "
            "and teams can deploy directly without checks even if it requires board approval "
            "at Rs 1,00,000 by Finance Manager."
        )

    report = evaluate_dataset(
        cases,
        retriever=retriever,
        answer_fn=broken_answer,
        min_mean_faithfulness=0.75,
    )

    assert report.passed is False
    assert any(r.hallucination_detected for r in report.results)


def test_full_phase1_trace_records_all_three_span_kinds(tmp_path: Path) -> None:
    """A traced Phase 1 run records retrieval, tool, and model spans on one TraceSession."""
    retriever, gateway = _build_seeded_retriever(tmp_path)
    tracer = Tracer(Settings(_env_file=None))

    with tracer.start_trace(
        "phase1-e2e-trace",
        workflow="procurement",
        department="finance",
    ) as trace:
        hits = retriever.retrieve(
            "procurement approval threshold",
            role="FINANCE",
            department="finance",
            trace=trace,
        )
        with trace.span("erp.lookup_vendor", "tool", metadata={"vendor_id": "V-01"}):
            pass
        gateway.chat(
            [{"role": "user", "content": hits[0].content}],
            tier="fast",
            department="finance",
            workflow="procurement",
            trace=trace,
        )

    kinds = {span.kind for span in trace.spans}
    assert {"retrieval", "tool", "model"} <= kinds
