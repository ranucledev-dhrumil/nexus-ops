"""Multi-model LLM gateway client with tier routing, fallback, and budget tracking."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Literal

from openai import OpenAI

from core.config import Settings, get_settings
from core.pii import mask_pii
from core.tracing import TraceSession


class BudgetExceededError(Exception):
    """Raised when a department's accumulated spend reaches or exceeds its budget."""


@dataclass
class GatewayResponse:
    """Normalized response returned by LLMGateway.chat."""

    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    latency_ms: float
    fallback_used: bool


class LLMGateway:
    """Gateway client targeting the LiteLLM proxy with routing, fallback, and spend limits."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: Any | None = None,
        department_budgets_usd: dict[str, float] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client = (
            client
            if client is not None
            else OpenAI(
                base_url=self.settings.litellm_base_url,
                api_key=self.settings.litellm_api_key,
            )
        )
        self.department_budgets_usd: dict[str, float] = dict(department_budgets_usd or {})
        self._spend_by_department: dict[str, float] = {}

    def get_department_spend(self, department: str) -> float:
        """Return total recorded USD spend for a department."""
        return self._spend_by_department.get(department, 0.0)

    def all_department_spend(self) -> dict[str, float]:
        """Return a copy of recorded USD spend across all departments."""
        return dict(self._spend_by_department)

    def _check_budget(self, department: str) -> None:
        budget = self.department_budgets_usd.get(department)
        if budget is not None and self.get_department_spend(department) >= budget:
            raise BudgetExceededError(
                f"Department '{department}' has exhausted its USD budget ({budget:.6f})."
            )

    def _estimate_cost(self, model: str, prompt_tokens: int, completion_tokens: int) -> float:
        if model == self.settings.reasoning_model:
            return prompt_tokens * 0.000003 + completion_tokens * 0.000006
        return prompt_tokens * 0.0000005 + completion_tokens * 0.000001

    def _record_spend(self, department: str, cost_usd: float) -> None:
        self._spend_by_department[department] = self.get_department_spend(department) + cost_usd

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        tier: Literal["fast", "reasoning"] = "fast",
        department: str = "general",
        workflow: str = "unknown",
        trace: TraceSession | None = None,
        temperature: float = 0.0,
        mask_pii_enabled: bool = True,
    ) -> GatewayResponse:
        """Send a chat completion request with tier routing and automatic reasoning fallback."""
        self._check_budget(department)

        masked_types: list[str] = []
        outbound_messages: list[dict[str, str]] = []
        for msg in messages:
            content = msg.get("content", "")
            if mask_pii_enabled and isinstance(content, str):
                masked_content, found = mask_pii(content)
                for entity in found:
                    if entity not in masked_types:
                        masked_types.append(entity)
                outbound_messages.append({**msg, "content": masked_content})
            else:
                outbound_messages.append(dict(msg))

        target_model = self.settings.fast_model if tier == "fast" else self.settings.reasoning_model
        fallback_used = False

        def _invoke() -> tuple[Any, str, bool, float]:
            start = time.perf_counter()
            try:
                raw = self.client.chat.completions.create(
                    model=target_model,
                    messages=outbound_messages,
                    temperature=temperature,
                )
                return raw, target_model, False, (time.perf_counter() - start) * 1000.0
            except Exception:
                if tier != "reasoning":
                    raise
                raw = self.client.chat.completions.create(
                    model=self.settings.fast_model,
                    messages=outbound_messages,
                    temperature=temperature,
                )
                return raw, self.settings.fast_model, True, (time.perf_counter() - start) * 1000.0

        if trace is not None:
            with trace.span(
                "llm.chat",
                "model",
                metadata={
                    "tier": tier,
                    "workflow": workflow,
                    "department": department,
                    "pii_masked_types": masked_types,
                },
            ) as span:
                raw, used_model, fallback_used, latency_ms = _invoke()
                gateway_resp = self._build_chat_response(
                    raw, used_model, fallback_used, latency_ms, department
                )
                span.tokens = gateway_resp.total_tokens
                span.cost_usd = gateway_resp.cost_usd
                span.metadata.update({"model": used_model, "fallback_used": fallback_used})
                return gateway_resp

        raw, used_model, fallback_used, latency_ms = _invoke()
        return self._build_chat_response(raw, used_model, fallback_used, latency_ms, department)

    def _build_chat_response(
        self,
        raw: Any,
        used_model: str,
        fallback_used: bool,
        latency_ms: float,
        department: str,
    ) -> GatewayResponse:
        usage = getattr(raw, "usage", None)
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        total_tokens = int(
            getattr(usage, "total_tokens", prompt_tokens + completion_tokens)
            or (prompt_tokens + completion_tokens)
        )
        cost_usd = self._estimate_cost(used_model, prompt_tokens, completion_tokens)
        self._record_spend(department, cost_usd)

        content = raw.choices[0].message.content or ""
        return GatewayResponse(
            content=content,
            model=used_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
            fallback_used=fallback_used,
        )

    def embed(
        self,
        texts: list[str],
        *,
        department: str = "general",
        workflow: str = "unknown",
        trace: TraceSession | None = None,
    ) -> list[list[float]]:
        """Generate embedding vectors via the configured embedding model."""
        self._check_budget(department)

        def _invoke() -> list[list[float]]:
            raw = self.client.embeddings.create(
                model=self.settings.embedding_model,
                input=texts,
            )
            usage = getattr(raw, "usage", None)
            prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
            total_tokens = int(getattr(usage, "total_tokens", prompt_tokens) or prompt_tokens)
            cost_usd = self._estimate_cost(self.settings.embedding_model, total_tokens, 0)
            self._record_spend(department, cost_usd)
            return [list(item.embedding) for item in raw.data]

        if trace is not None:
            with trace.span(
                "llm.embed",
                "model",
                metadata={
                    "model": self.settings.embedding_model,
                    "workflow": workflow,
                    "department": department,
                    "count": len(texts),
                },
            ) as span:
                vectors = _invoke()
                span.metadata["dimensions"] = len(vectors[0]) if vectors else 0
                return vectors

        return _invoke()
