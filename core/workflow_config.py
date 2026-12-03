"""Pydantic v2 configuration models for reusable NexusOps workflows."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class ToolStepConfig(BaseModel):
    """Configuration for a single MCP tool invocation step."""

    server_key: str
    tool_name: str
    arg_mapping: dict[str, str] = Field(default_factory=dict)


class WorkflowConfig(BaseModel):
    """Declarative configuration for a business workflow running on WorkflowEngine."""

    workflow_id: str
    name: str
    department: str
    allowed_roles: list[str]
    policy_query_template: str
    lookup_tools: list[ToolStepConfig] = Field(default_factory=list)
    execute_tool: ToolStepConfig | None = None
    approval_amount_threshold: float | None = None
    escalate_risk_levels: list[str] = Field(default_factory=lambda: ["HIGH"])
    approver_role: str


def load_workflow_config(path: Path) -> WorkflowConfig:
    """Load and validate a WorkflowConfig from a YAML file."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return WorkflowConfig.model_validate(data)
