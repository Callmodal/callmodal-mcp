"""MCP resources (specs/26 §5): a pathway as canonical JSON and a call transcript as text."""

from __future__ import annotations

import json
from typing import Any, Final

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ResourceError

from callmodal import CallModalError

from .clients import ClientProvider
from .results import jsonable, tool_failure

__all__ = ["PATHWAY_URI", "TRANSCRIPT_URI", "canonical_json", "register_resources"]

PATHWAY_URI: Final = "callmodal://pathways/{pathway_id}"
TRANSCRIPT_URI: Final = "callmodal://calls/{call_id}/transcript"


def canonical_json(value: dict[str, Any]) -> str:
    """Sorted keys, two-space indent, UTF-8 text: the same pathway always reads the same."""
    return json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False)


def _resource_error(exc: CallModalError) -> ResourceError:
    return ResourceError(tool_failure(exc).text)


def register_resources(server: MCPServer[Any], clients: ClientProvider) -> None:
    """Add both resource templates to ``server``; reads go through ``clients``."""

    @server.resource(
        PATHWAY_URI,
        name="pathway",
        description="A pathway with the graph of its draft version, as canonical JSON.",
        mime_type="application/json",
    )
    async def pathway(pathway_id: str, ctx: Context[Any, Any]) -> str:
        async with clients(ctx) as client:
            try:
                detail = await client.pathways.get(pathway_id)
            except CallModalError as exc:
                raise _resource_error(exc) from exc
        return canonical_json(jsonable(detail))

    @server.resource(
        TRANSCRIPT_URI,
        name="call_transcript",
        description="A call transcript, one line per utterance.",
        mime_type="text/plain",
    )
    async def transcript(call_id: str, ctx: Context[Any, Any]) -> str:
        async with clients(ctx) as client:
            try:
                return await client.calls.transcript(call_id, format="text")
            except CallModalError as exc:
                raise _resource_error(exc) from exc
