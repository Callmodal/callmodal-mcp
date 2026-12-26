"""Where a tool call gets its SDK client from (specs/26 §5).

The stdio transport runs with one configured API key, so one client serves every call
(:class:`StaticClient`). The streamable HTTP transport (P18-T05b) builds a client per request from the
caller's ``Authorization`` header, which is why a provider receives the request
:class:`~mcp.server.mcpserver.Context`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any, Protocol

from mcp.server.mcpserver import Context

from callmodal import AsyncCallModal

__all__ = ["ClientProvider", "StaticClient"]


class ClientProvider(Protocol):
    """Opens the SDK client that serves one tool call, resource read, or prompt."""

    def __call__(self, ctx: Context[Any, Any]) -> AbstractAsyncContextManager[AsyncCallModal]: ...


class StaticClient:
    """Hands out one long-lived client; the owner closes it (it is not closed per call)."""

    def __init__(self, client: AsyncCallModal) -> None:
        self._client = client

    @asynccontextmanager
    async def __call__(self, ctx: Context[Any, Any]) -> AsyncIterator[AsyncCallModal]:
        del ctx
        yield self._client
