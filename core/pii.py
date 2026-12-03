"""Deterministic PII masking utilities for prompts, requests, and audit payloads."""

from __future__ import annotations

import re
from typing import Any

_PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("CARD", re.compile(r"\b(?:\d{4}[-\s]){3}\d{4}\b|\b\d{13,19}\b")),
    (
        "BANK_ACCOUNT",
        re.compile(r"\bACCT-[A-Za-z0-9-]{4,}\b|\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b|\b\d{9,18}\b"),
    ),
    (
        "PHONE",
        re.compile(r"(?<!\w)(?:\+?\d{1,3}[-.\s])?(?:\(?\d{3}\)?[-.\s])\d{3}[-.\s]\d{4}\b"),
    ),
)


def mask_pii(text: str) -> tuple[str, list[str]]:
    """Mask PII entities in text and return (masked_text, detected_entity_types)."""
    masked = text
    detected: list[str] = []
    for entity_type, pattern in _PII_PATTERNS:
        if pattern.search(masked):
            detected.append(entity_type)
            masked = pattern.sub(f"[REDACTED:{entity_type}]", masked)
    return masked, detected


def mask_payload(obj: Any) -> Any:
    """Recursively mask all string values in nested dicts and lists."""
    if isinstance(obj, str):
        masked, _ = mask_pii(obj)
        return masked
    if isinstance(obj, list):
        return [mask_payload(item) for item in obj]
    if isinstance(obj, tuple):
        return [mask_payload(item) for item in obj]
    if isinstance(obj, dict):
        return {key: mask_payload(val) for key, val in obj.items()}
    return obj
