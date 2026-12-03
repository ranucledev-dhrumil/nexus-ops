"""Observability and structured span tracing around Langfuse."""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Literal

from core.config import Settings

SpanKind = Literal["model", "retrieval", "tool"]


@dataclass
class SpanRecord:
    """In-memory record of a single traced operation."""

    name: str
    kind: SpanKind
    latency_ms: float
    tokens: int | None = None
    cost_usd: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class TraceSession:
    """Tracks spans for a single workflow execution, optionally forwarding to Langfuse."""

    def __init__(
        self,
        name: str,
        *,
        workflow: str = "unknown",
        department: str = "general",
        metadata: dict[str, Any] | None = None,
        langfuse_trace: Any | None = None,
    ) -> None:
        self.name = name
        self.workflow = workflow
        self.department = department
        self.metadata = dict(metadata or {})
        self.spans: list[SpanRecord] = []
        self._langfuse_trace = langfuse_trace

    def __enter__(self) -> TraceSession:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        return None

    @contextmanager
    def span(
        self,
        name: str,
        kind: SpanKind,
        metadata: dict[str, Any] | None = None,
    ) -> Iterator[SpanRecord]:
        """Time a block and record a SpanRecord on this session."""
        record = SpanRecord(
            name=name,
            kind=kind,
            latency_ms=0.0,
            metadata=dict(metadata or {}),
        )
        start = time.perf_counter()
        try:
            yield record
        finally:
            record.latency_ms = (time.perf_counter() - start) * 1000.0
            self.spans.append(record)
            self._emit_langfuse_span(record)

    def _emit_langfuse_span(self, record: SpanRecord) -> None:
        """Forward a span to Langfuse if a trace handle is active; never raise."""
        if self._langfuse_trace is None:
            return
        try:
            self._langfuse_trace.span(
                name=record.name,
                metadata={
                    "kind": record.kind,
                    "latency_ms": record.latency_ms,
                    "tokens": record.tokens,
                    "cost_usd": record.cost_usd,
                    **record.metadata,
                },
            )
        except Exception:
            pass


class Tracer:
    """Factory for TraceSession instances backed by Langfuse when configured."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = self._build_client(settings)

    @staticmethod
    def _build_client(settings: Settings) -> Any | None:
        if not (settings.langfuse_public_key and settings.langfuse_secret_key):
            return None
        try:
            from langfuse import Langfuse

            return Langfuse(
                public_key=settings.langfuse_public_key,
                secret_key=settings.langfuse_secret_key,
                host=settings.langfuse_host,
            )
        except Exception:
            return None

    def start_trace(
        self,
        name: str,
        *,
        workflow: str = "unknown",
        department: str = "general",
        metadata: dict[str, Any] | None = None,
    ) -> TraceSession:
        """Start a new TraceSession for a request or workflow run."""
        merged_metadata = {"workflow": workflow, "department": department, **(metadata or {})}
        langfuse_trace = None
        if self._client is not None:
            try:
                langfuse_trace = self._client.trace(name=name, metadata=merged_metadata)
            except Exception:
                langfuse_trace = None

        return TraceSession(
            name=name,
            workflow=workflow,
            department=department,
            metadata=merged_metadata,
            langfuse_trace=langfuse_trace,
        )
