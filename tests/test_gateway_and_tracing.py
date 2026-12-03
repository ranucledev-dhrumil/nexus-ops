"""Unit tests for LLMGateway and Tracer using a fake OpenAI client."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.config import Settings
from core.gateway import BudgetExceededError, LLMGateway
from core.tracing import Tracer


class FakeChatCompletions:
    """Fake OpenAI chat.completions interface."""

    def __init__(self, *, fail_models: set[str] | None = None) -> None:
        self.fail_models = fail_models or set()
        self.calls: list[dict[str, object]] = []

    def create(self, *, model: str, messages: list[dict[str, str]], temperature: float = 0.0):
        self.calls.append({"model": model, "messages": messages, "temperature": temperature})
        if model in self.fail_models:
            raise RuntimeError(f"Simulated failure for {model}")
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=f"reply from {model}"))],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=50, total_tokens=150),
        )


class FakeEmbeddings:
    """Fake OpenAI embeddings interface."""

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def create(self, *, model: str, input: list[str]):
        self.calls.append({"model": model, "input": input})
        return SimpleNamespace(
            data=[SimpleNamespace(embedding=[0.1, 0.2, 0.3]) for _ in input],
            usage=SimpleNamespace(prompt_tokens=20, total_tokens=20),
        )


class FakeOpenAIClient:
    """Minimal fake OpenAI client."""

    def __init__(self, *, fail_models: set[str] | None = None) -> None:
        self.chat = SimpleNamespace(completions=FakeChatCompletions(fail_models=fail_models))
        self.embeddings = FakeEmbeddings()


def test_tier_routing() -> None:
    """tier='fast' routes to nexus-fast and tier='reasoning' routes to nexus-reasoning."""
    settings = Settings(_env_file=None)
    client = FakeOpenAIClient()
    gateway = LLMGateway(settings=settings, client=client)

    fast_resp = gateway.chat([{"role": "user", "content": "hi"}], tier="fast")
    reasoning_resp = gateway.chat([{"role": "user", "content": "analyze"}], tier="reasoning")

    assert fast_resp.model == "nexus-fast"
    assert fast_resp.fallback_used is False
    assert reasoning_resp.model == "nexus-reasoning"
    assert reasoning_resp.fallback_used is False
    assert [c["model"] for c in client.chat.completions.calls] == [
        "nexus-fast",
        "nexus-reasoning",
    ]


def test_reasoning_fallback_to_fast() -> None:
    """When reasoning fails, LLMGateway falls back to nexus-fast and records spend."""
    settings = Settings(_env_file=None)
    client = FakeOpenAIClient(fail_models={"nexus-reasoning"})
    gateway = LLMGateway(settings=settings, client=client)

    resp = gateway.chat(
        [{"role": "user", "content": "policy check"}],
        tier="reasoning",
        department="finance",
    )

    assert resp.model == "nexus-fast"
    assert resp.fallback_used is True
    assert resp.content == "reply from nexus-fast"
    assert gateway.get_department_spend("finance") > 0.0


def test_department_spend_and_budget_enforcement() -> None:
    """Department spend accumulates and raises BudgetExceededError once budget is exhausted."""
    settings = Settings(_env_file=None)
    client = FakeOpenAIClient()
    # One fast call with 100 prompt + 50 completion tokens costs 0.0001 USD.
    gateway = LLMGateway(
        settings=settings,
        client=client,
        department_budgets_usd={"procurement": 0.00015},
    )

    gateway.chat([{"role": "user", "content": "first"}], tier="fast", department="procurement")
    first_spend = gateway.get_department_spend("procurement")
    assert first_spend > 0.0

    gateway.chat([{"role": "user", "content": "second"}], tier="fast", department="procurement")
    assert gateway.get_department_spend("procurement") > first_spend
    assert "procurement" in gateway.all_department_spend()

    with pytest.raises(BudgetExceededError):
        gateway.chat([{"role": "user", "content": "third"}], tier="fast", department="procurement")


def test_embed_uses_configured_model() -> None:
    """LLMGateway.embed calls embeddings.create with settings.embedding_model."""
    settings = Settings(_env_file=None)
    client = FakeOpenAIClient()
    gateway = LLMGateway(settings=settings, client=client)

    vectors = gateway.embed(["alpha", "beta"], department="it")

    assert vectors == [[0.1, 0.2, 0.3], [0.1, 0.2, 0.3]]
    assert client.embeddings.calls == [{"model": "nexus-embed", "input": ["alpha", "beta"]}]


def test_tracer_records_model_retrieval_and_tool_spans_without_langfuse() -> None:
    """Tracer safely records model, retrieval, and tool spans locally when Langfuse is unset."""
    settings = Settings(_env_file=None, langfuse_public_key=None, langfuse_secret_key=None)
    tracer = Tracer(settings)
    gateway = LLMGateway(settings=settings, client=FakeOpenAIClient())

    with tracer.start_trace(
        "procurement-check",
        workflow="procurement",
        department="finance",
    ) as trace:
        with trace.span("rag.retrieve", "retrieval", metadata={"top_k": 4}):
            pass
        with trace.span("erp.lookup_vendor", "tool", metadata={"vendor_id": "V-100"}):
            pass
        gateway.chat(
            [{"role": "user", "content": "summarize"}],
            tier="fast",
            department="finance",
            workflow="procurement",
            trace=trace,
        )

    assert [span.kind for span in trace.spans] == ["retrieval", "tool", "model"]
    assert all(span.latency_ms >= 0.0 for span in trace.spans)
    assert trace.spans[2].tokens == 150
    assert trace.spans[2].cost_usd is not None and trace.spans[2].cost_usd > 0.0
