"""The standalone streamable HTTP transport of the CallModal MCP server (``cm-mcp http``).

The api serves the same server at ``/v1/mcp`` and re-enters itself in-process (``cm_api.mcp_mount``). This
module serves it from a process of its own, for teams that run the MCP endpoint apart from the API (a separate
host name, network boundary or scaling policy) or locally in a container.

The process holds no API key. Every MCP request must carry the caller's CallModal API key as
``Authorization: Bearer <key>`` (a request without one gets ``401`` before the MCP layer sees it); each tool
call, resource read and prompt opens an :class:`~callmodal.AsyncCallModal` with that key, the request's
``X-CM-Org-Id`` header, and the configured API base URL, so the API checks the key, its scopes, plan limits
and rate buckets on every call exactly as it does for direct API requests.

Like the api mount it runs stateless with JSON responses: no MCP session lives in the process, so any replica
answers any request and no sticky routing is needed. ``GET /healthz`` answers ``200`` without authentication
for load balancer and container health checks; it does not call the API.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from typing import Any, Final

import httpx
from mcp.server.mcpserver import Context
from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from callmodal import AsyncCallModal

from .server import build_server

__all__ = [
    "HEALTH_PATH",
    "MCP_PATH",
    "ForwardedKeyClients",
    "RequireBearer",
    "bearer_token",
    "build_http_app",
]

MCP_PATH: Final = "/mcp"
HEALTH_PATH: Final = "/healthz"
ORG_HEADER: Final = "x-cm-org-id"
_BEARER: Final = "bearer "

AUTH_CHALLENGE: Final = 'Bearer realm="callmodal"'
MISSING_KEY_MESSAGE: Final = "Send your CallModal API key as 'Authorization: Bearer <api key>'."

type HttpClientFactory = Callable[[], httpx.AsyncClient]


def bearer_token(authorization: str | None) -> str | None:
    """The token of an ``Authorization: Bearer <token>`` header (scheme case-insensitive), else ``None``."""
    if authorization is None or authorization[: len(_BEARER)].lower() != _BEARER:
        return None
    token = authorization[len(_BEARER) :].strip()
    return token or None


class ForwardedKeyClients:
    """Opens, per tool call, an SDK client that calls the API with the MCP request's own bearer key.

    ``base_url`` is the CallModal API to call (``None``: ``$CALLMODAL_BASE_URL``, else the SDK default).
    ``http_client`` builds the transport of each client (tests pass a mocked one); by default the SDK builds
    its own and closes it when the call ends.
    """

    def __init__(self, base_url: str | None, *, http_client: HttpClientFactory | None = None) -> None:
        self._base_url = base_url
        self._http_client = http_client

    @asynccontextmanager
    async def __call__(self, ctx: Context[Any, Any]) -> AsyncIterator[AsyncCallModal]:
        request = ctx.request_context.request
        if not isinstance(request, Request):
            msg = "the standalone MCP HTTP server serves only streamable HTTP requests"
            raise TypeError(msg)
        token = bearer_token(request.headers.get("authorization"))
        if token is None:
            # Unreachable behind RequireBearer; never fall back to a key from the process environment.
            msg = "the MCP request carries no bearer token"
            raise PermissionError(msg)
        org_id = request.headers.get(ORG_HEADER)
        if self._http_client is None:
            async with AsyncCallModal(api_key=token, base_url=self._base_url, org_id=org_id) as client:
                yield client
            return
        async with self._http_client() as http:
            yield AsyncCallModal(api_key=token, base_url=self._base_url, org_id=org_id, http_client=http)


class RequireBearer:
    """ASGI middleware: requests to the MCP path without a bearer token get ``401`` and a challenge.

    The key itself is checked by the API on each tool call (an invalid key comes back as an ``AUTH_FAILURE``
    tool error); this gate only keeps anonymous requests away from the MCP layer.
    """

    def __init__(self, app: ASGIApp, *, path: str) -> None:
        self._app = app
        self._path = path.rstrip("/") or "/"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and (scope["path"].rstrip("/") or "/") == self._path:
            authorization = Headers(scope=scope).get("authorization")
            if bearer_token(authorization) is None:
                response = JSONResponse(
                    {"error": {"code": "AUTH_FAILURE", "message": MISSING_KEY_MESSAGE}},
                    status_code=401,
                    headers={"WWW-Authenticate": AUTH_CHALLENGE},
                )
                await response(scope, receive, send)
                return
        await self._app(scope, receive, send)


def build_http_app(
    *,
    version: str,
    base_url: str | None = None,
    path: str = MCP_PATH,
    allowed_hosts: Sequence[str] = (),
    http_client: HttpClientFactory | None = None,
) -> ASGIApp:
    """The ASGI app of ``cm-mcp http``: the MCP endpoint at ``path`` plus ``GET /healthz``.

    ``allowed_hosts`` (``host`` or ``host:port`` patterns, ``*`` for any port) turns on the SDK's Host header
    check; empty leaves it off, as the api does: the bearer key is something a browser cannot attach, so a DNS
    rebinding page gains nothing, and the localhost-only default would reject every public host name.
    """
    server = build_server(ForwardedKeyClients(base_url, http_client=http_client), version=version)

    async def health(request: Request) -> Response:
        del request
        return JSONResponse({"status": "ok", "server": "callmodal", "version": version})

    server.custom_route(HEALTH_PATH, methods=["GET"], name="health", include_in_schema=False)(health)
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=bool(allowed_hosts), allowed_hosts=list(allowed_hosts)
    )
    app = server.streamable_http_app(
        streamable_http_path=path,
        stateless_http=True,
        json_response=True,
        transport_security=security,
    )
    return RequireBearer(app, path=path)
