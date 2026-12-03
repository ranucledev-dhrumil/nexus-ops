"""Scored evaluation suite for RAG faithfulness and hallucination detection."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from core.rag import ChunkRecord, HybridRetriever
from core.tracing import Tracer, TraceSession

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_INSUFFICIENT_MARKERS = (
    "insufficient",
    "not found",
    "no policy",
    "no authorized",
    "cannot verify",
    "not available",
    "do not have",
    "no relevant",
)


@dataclass
class GoldenCase:
    """Single evaluation case from a golden dataset."""

    case_id: str
    question: str
    role: str
    department: str
    expected_facts: list[str]
    forbidden_claims: list[str]
    min_faithfulness: float = 0.7


@dataclass
class CaseEvalResult:
    """Evaluation outcome for one GoldenCase."""

    case_id: str
    faithfulness: float
    hallucination_detected: bool
    passed: bool
    reason: str


@dataclass
class EvalReport:
    """Aggregated evaluation report across a golden dataset."""

    results: list[CaseEvalResult]
    mean_faithfulness: float
    pass_rate: float
    passed: bool


def load_golden_dataset(path: Path) -> list[GoldenCase]:
    """Load GoldenCase entries from a JSON file."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [GoldenCase(**item) for item in raw]


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def _acknowledges_insufficient_context(answer: str) -> bool:
    lower = answer.lower()
    return any(marker in lower for marker in _INSUFFICIENT_MARKERS)


def score_faithfulness(
    answer: str,
    contexts: list[ChunkRecord],
    expected_facts: list[str],
) -> float:
    """Compute a deterministic groundedness score in [0.0, 1.0]."""
    cleaned_answer = answer.strip()
    if not cleaned_answer:
        return 0.0

    answer_lower = cleaned_answer.lower()
    answer_tokens = _tokenize(cleaned_answer)
    context_text = " ".join(c.content for c in contexts)
    context_lower = context_text.lower()
    context_tokens = _tokenize(context_text)

    if not expected_facts:
        if not contexts:
            return 1.0 if _acknowledges_insufficient_context(cleaned_answer) else 0.0
        if not answer_tokens:
            return 0.0
        return min(1.0, len(answer_tokens & context_tokens) / len(answer_tokens))

    if not contexts:
        return 0.0

    matched = 0
    for fact in expected_facts:
        fact_lower = fact.strip().lower()
        if not fact_lower:
            continue
        if fact_lower in answer_lower and fact_lower in context_lower:
            matched += 1
            continue
        fact_tokens = _tokenize(fact_lower)
        if fact_tokens:
            supported_tokens = fact_tokens & answer_tokens & context_tokens
            if len(supported_tokens) / len(fact_tokens) >= 0.5:
                matched += 1

    return min(1.0, matched / len(expected_facts))


def detect_hallucination(
    answer: str,
    contexts: list[ChunkRecord],
    forbidden_claims: list[str],
) -> bool:
    """Return True if answer has forbidden claims or ungrounded claims without context."""
    answer_lower = answer.lower()
    for claim in forbidden_claims:
        if claim.strip().lower() in answer_lower:
            return True

    if not contexts and not _acknowledges_insufficient_context(answer_lower):
        return True

    return False


def evaluate_dataset(
    cases: list[GoldenCase],
    *,
    retriever: HybridRetriever,
    answer_fn: Callable[[GoldenCase, list[ChunkRecord], TraceSession | None], str],
    min_mean_faithfulness: float = 0.75,
    tracer: Tracer | None = None,
) -> EvalReport:
    """Run retrieval and answer generation across cases and score faithfulness/hallucinations."""
    results: list[CaseEvalResult] = []

    for case in cases:
        if tracer is not None:
            with tracer.start_trace(
                f"eval.{case.case_id}",
                workflow="evaluation",
                department=case.department,
            ) as trace:
                result = _evaluate_single_case(case, retriever, answer_fn, trace)
        else:
            result = _evaluate_single_case(case, retriever, answer_fn, None)
        results.append(result)

    if not results:
        return EvalReport(results=[], mean_faithfulness=0.0, pass_rate=0.0, passed=False)

    mean_faithfulness = sum(r.faithfulness for r in results) / len(results)
    pass_rate = sum(1 for r in results if r.passed) / len(results)
    passed = all(r.passed for r in results) and mean_faithfulness >= min_mean_faithfulness
    return EvalReport(
        results=results,
        mean_faithfulness=mean_faithfulness,
        pass_rate=pass_rate,
        passed=passed,
    )


def _evaluate_single_case(
    case: GoldenCase,
    retriever: HybridRetriever,
    answer_fn: Callable[[GoldenCase, list[ChunkRecord], TraceSession | None], str],
    trace: TraceSession | None,
) -> CaseEvalResult:
    contexts = retriever.retrieve(
        case.question,
        role=case.role,
        department=case.department,
        trace=trace,
    )
    answer = answer_fn(case, contexts, trace)
    faithfulness = score_faithfulness(answer, contexts, case.expected_facts)
    hallucinated = detect_hallucination(answer, contexts, case.forbidden_claims)

    passed = (not hallucinated) and (faithfulness >= case.min_faithfulness)
    if hallucinated:
        reason = "Hallucination or forbidden claim detected"
    elif faithfulness < case.min_faithfulness:
        reason = f"Faithfulness {faithfulness:.2f} below threshold {case.min_faithfulness:.2f}"
    else:
        reason = "Passed faithfulness and hallucination checks"

    return CaseEvalResult(
        case_id=case.case_id,
        faithfulness=faithfulness,
        hallucination_detected=hallucinated,
        passed=passed,
        reason=reason,
    )
