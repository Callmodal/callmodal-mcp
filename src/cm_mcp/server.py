"""The CallModal MCP server definition (specs/26 §5), independent of the transport that serves it."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, Final, Literal

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.tools import Tool
from mcp.server.mcpserver.utilities.func_metadata import FuncMetadata
from mcp_types import CallToolResult, ToolAnnotations

from callmodal import CallModalError

from .clients import ClientProvider
from .prompts import register_prompts
from .resources import register_resources
from .results import error_result, tool_result
from .tools import TOOL_SPECS, ToolArguments, ToolContext, ToolSpec

__all__ = ["INSTRUCTIONS", "SERVER_NAME", "ToolCallObserver", "build_server"]

SERVER_NAME: Final = "callmodal"
INSTRUCTIONS: Final = (
    "CallModal places and manages AI phone calls. Use send_call to start an outbound call (a task "
    "prompt, a pathway, a persona or an agent), get_call and list_calls to follow calls and read "
    "transcripts, stop_call to hang up, and create_batch for many calls at once. Build conversation "
    "flows with list_pathways, get_pathway, update_pathway and publish_pathway (the design_pathway "
    "prompt walks through it). list_voices, list_numbers, create_tool and search_knowledge cover "
    "voices, phone numbers, custom tools and knowledge bases; get_usage reports metered usage. "
    "Resources: callmodal://pathways/{id} (pathway JSON) and callmodal://calls/{id}/transcript "
    "(transcript text). Every tool acts with the API key's scopes; an error result carries the API "
    "error code and message."
)

type ToolStatus = Literal["ok", "error"]
type ToolCallObserver = Callable[[str, ToolStatus], None]
"""Told ``(tool name, status)`` after every tool call (the api counts ``cm_mcp_tool_calls_total``)."""


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _tool(
    spec: ToolSpec,
    clients: ClientProvider,
    now: Callable[[], datetime],
    observe: ToolCallObserver | None,
) -> Tool:
    async def run(arguments: ToolArguments, ctx: Context[Any, Any]) -> CallToolResult:
        status: ToolStatus = "error"
        try:
            async with clients(ctx) as client:
                payload = await spec.body(ToolContext(client=client, now=now), arguments)
            status = "ok"
            return tool_result(payload)
        except CallModalError as exc:
            return error_result(exc)
        finally:
            if observe is not None:
                observe(spec.name, status)

    return Tool(
        fn=run,
        name=spec.name,
        title=None,
        description=spec.description,
        parameters=spec.arguments.model_json_schema(by_alias=True),
        fn_metadata=FuncMetadata(arg_model=spec.arguments),
        is_async=True,
        context_kwarg="ctx",
        annotations=ToolAnnotations(read_only_hint=spec.read_only, open_world_hint=True),
    )


@contextmanager
def _host_logging_kept() -> Iterator[None]:
    """Undo what ``MCPServer.__init__`` does to the root logger.

    It calls ``logging.basicConfig`` (a Rich handler on stderr, level INFO) whenever the root logger has no
    handler yet; a library must not reconfigure its host's logging (the api configures its own JSON logs).
    """
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    try:
        yield
    finally:
        for handler in [h for h in root.handlers if h not in handlers]:
            root.removeHandler(handler)
            handler.close()
        root.setLevel(level)


def build_server(
    clients: ClientProvider,
    *,
    version: str,
    on_tool_call: ToolCallObserver | None = None,
    now: Callable[[], datetime] = _utcnow,
) -> MCPServer[Any]:
    """The ``callmodal`` server: the 14 tools, both resources, and the ``design_pathway`` prompt.

    ``version`` is the API version the server reports; ``clients`` opens the SDK client of each request;
    ``now`` dates ``get_usage``'s default window.
    """
    with _host_logging_kept():
        server: MCPServer[Any] = MCPServer(
            name=SERVER_NAME,
            version=version,
            instructions=INSTRUCTIONS,
            tools=[_tool(spec, clients, now, on_tool_call) for spec in TOOL_SPECS],
        )
    register_resources(server, clients)
    register_prompts(server)
    return server
