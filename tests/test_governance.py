"""Unit tests for PII masking, gateway redaction, JWT RBAC, and AuditLogger."""

from __future__ import annotations

from types import SimpleNamespace

import jwt
import pytest
from sqlalchemy import create_engine

from core.config import Settings
from core.db import Base, get_session_factory
from core.gateway import LLMGateway
from core.pii import mask_payload, mask_pii
from core.tracing import Tracer
from services.governance import (
    AuditLogger,
    authorize_tool,
    issue_token,
    verify_token,
)


class CapturingOpenAIClient:
    """Captures outbound messages sent to chat.completions.create."""

    def __init__(self) -> None:
        self.captured_messages: list[dict[str, str]] = []
        self.chat = SimpleNamespace(completions=self)

    def create(self, *, model: str, messages: list[dict[str, str]], temperature: float = 0.0):
        self.captured_messages = messages
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        )


def test_mask_pii_and_mask_payload() -> None:
    """Bank accounts, emails, and SSNs are masked deterministically."""
    text = (
        "Pay ACCT-9012-3401 or 123456789012 for alice@example.com "
        "(SSN 123-45-6789)."
    )
    masked, entities = mask_pii(text)

    assert "ACCT-9012-3401" not in masked
    assert "123456789012" not in masked
    assert "alice@example.com" not in masked
    assert "123-45-6789" not in masked
    assert {"SSN", "EMAIL", "BANK_ACCOUNT"} <= set(entities)

    nested = mask_payload({"account": "ACCT-9012-3401", "items": ["bob@corp.io"]})
    assert nested["account"] == "[REDACTED:BANK_ACCOUNT]"
    assert nested["items"] == ["[REDACTED:EMAIL]"]


def test_gateway_masks_pii_before_outbound_call() -> None:
    """LLMGateway.chat masks bank account numbers before calling the model client."""
    settings = Settings(_env_file=None)
    client = CapturingOpenAIClient()
    gateway = LLMGateway(settings=settings, client=client)
    tracer = Tracer(settings)

    with tracer.start_trace("pii-test", workflow="procurement", department="finance") as trace:
        gateway.chat(
            [{"role": "user", "content": "Verify vendor bank ACCT-9012-3401"}],
            tier="fast",
            department="finance",
            trace=trace,
        )

    sent = client.captured_messages[0]["content"]
    assert "ACCT-9012-3401" not in sent
    assert "[REDACTED:BANK_ACCOUNT]" in sent
    assert "BANK_ACCOUNT" in trace.spans[0].metadata["pii_masked_types"]


def test_jwt_issue_verify_and_tamper_rejection() -> None:
    """issue_token + verify_token round-trips TokenClaims and rejects tampered tokens."""
    settings = Settings(_env_file=None)
    token = issue_token("u-101", "FINANCE", "finance", settings=settings)
    claims = verify_token(token, settings=settings)

    assert claims.sub == "u-101"
    assert claims.role == "FINANCE"
    assert claims.department == "finance"

    with pytest.raises(jwt.PyJWTError):
        verify_token(token + "tampered", settings=settings)


def test_authorize_tool_rbac() -> None:
    """authorize_tool blocks GUEST and restricts DEVELOPER from procurement write tools."""
    with pytest.raises(PermissionError):
        authorize_tool("GUEST", "lookup_vendor")
    with pytest.raises(PermissionError):
        authorize_tool("GUEST", "create_draft_order")
    with pytest.raises(PermissionError):
        authorize_tool("DEVELOPER", "create_draft_order")

    authorize_tool("DEVELOPER", "lookup_system_dependencies")
    authorize_tool("FINANCE", "create_draft_order")
    authorize_tool("ADMIN", "create_draft_order")


def test_audit_logger_persists_masked_payloads() -> None:
    """AuditLogger.record_event masks bank account numbers before saving to AuditLog."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    logger = AuditLogger(get_session_factory(engine))

    logger.record_event(
        run_id="run-audit-1",
        workflow_id="procurement",
        actor_sub="u-101",
        actor_role="FINANCE",
        department="finance",
        action="workflow.start",
        status="AWAITING_APPROVAL",
        payload={"bank_account": "ACCT-9012-3401", "amount": 150000.0},
    )

    events = logger.list_events(limit=10)
    assert len(events) == 1
    assert events[0]["payload_json"]["bank_account"] == "[REDACTED:BANK_ACCOUNT]"
    assert events[0]["payload_json"]["amount"] == 150000.0
