"""Thin FastMCP client wrapper with tool discovery and tracing."""

from __future__ import annotations

import json
from typing import Any

from fastmcp import Client

from core.tracing import TraceSession


def _extract_result_data(result: Any) -> Any:
    """Normalize FastMCP CallToolResult across FastMCP versions."""
    data = getattr(result, "data", None)
    if data is not None:
        return data

    content = getattr(result, "content", None)
    if content is None and isinstance(result, list):
        content = result

    if content:
        first = content[0]
        text = getattr(first, "text", None)
        if isinstance(text, str):
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text
    return result


class MCPToolClient:
    """Async wrapper around fastmcp.Client with structured 'tool' span tracing."""

    def __init__(self, server_or_url: Any) -> None:
        self._target = server_or_url

    async def list_tools(self) -> list[dict[str, Any]]:
        """Discover available tools from the target FastMCP server."""
        async with Client(self._target) as client:
            tools = await client.list_tools()
            return [
                {
                    "name": tool.name,
                    "description": tool.description or "",
                    "input_schema": getattr(tool, "input_schema", {}) or {},
                }
                for tool in tools
            ]

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        trace: TraceSession | None = None,
    ) -> Any:
        """Invoke an MCP tool by name, recording a 'tool' span when trace is provided."""
        args = dict(arguments or {})

        async def _invoke() -> Any:
            async with Client(self._target) as client:
                raw = await client.call_tool(name, args)
                return _extract_result_data(raw)

        if trace is not None:
            with trace.span(
                f"mcp.{name}",
                "tool",
                metadata={"tool_name": name, "arguments": args},
            ):
                return await _invoke()

        return await _invoke()
