"""The ``cm-mcp`` console script: serve the CallModal MCP server over stdio or streamable HTTP.

``cm-mcp`` (or ``cm-mcp stdio``) serves stdin/stdout for local MCP clients with the key in
``$CALLMODAL_API_KEY``; it is what ``uvx cm-mcp`` runs. ``cm-mcp http`` serves the stateless streamable HTTP
transport of :mod:`cm_mcp.http`, where every request brings its own key. The ``cm`` CLI's ``cm mcp stdio``
serves the same server with the CLI's stored profiles instead.

Exit codes: 0 after a clean shutdown, 2 for a usage error (bad option, no API key for stdio).
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version
from typing import Final

import anyio

import callmodal

from .clients import StaticClient
from .http import MCP_PATH, build_http_app
from .server import build_server

__all__ = ["main", "package_version", "parse_args"]

API_KEY_ENV: Final = "CALLMODAL_API_KEY"
BASE_URL_ENV: Final = "CALLMODAL_BASE_URL"
ORG_ENV: Final = "CALLMODAL_ORG_ID"
HOST_ENV: Final = "CM_MCP_HOST"
PORT_ENV: Final = "CM_MCP_PORT"
PATH_ENV: Final = "CM_MCP_PATH"
ALLOWED_HOSTS_ENV: Final = "CM_MCP_ALLOWED_HOSTS"
DEFAULT_HOST: Final = "127.0.0.1"
DEFAULT_PORT: Final = 8080
EXIT_USAGE: Final = 2

NO_KEY_MESSAGE: Final = (
    f"cm-mcp: no API key: set {API_KEY_ENV} (create one in the dashboard under Settings -> API keys), "
    "or use `cm mcp stdio` to serve with a `cm auth login` profile"
)


def package_version() -> str:
    """The installed ``cm-mcp`` version (``unknown`` when run from an uninstalled source tree)."""
    try:
        return version("cm-mcp")
    except PackageNotFoundError:
        return "unknown"


def _env(name: str) -> str | None:
    return os.environ.get(name) or None


def _port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as error:
        msg = f"invalid port {value!r}"
        raise argparse.ArgumentTypeError(msg) from error
    if not 1 <= port <= 65535:  # noqa: PLR2004 - the TCP port range
        msg = f"port {port} is outside 1-65535"
        raise argparse.ArgumentTypeError(msg)
    return port


def _hosts(value: str) -> list[str]:
    return [host.strip() for host in value.split(",") if host.strip()]


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parse the command line; defaults come from the environment so containers need no flags."""
    parser = argparse.ArgumentParser(
        prog="cm-mcp",
        description="Serve the CallModal MCP server (14 tools, 2 resources, 1 prompt).",
    )
    parser.add_argument("--version", action="version", version=f"cm-mcp {package_version()}")
    commands = parser.add_subparsers(dest="command", metavar="{stdio,http}")
    commands.add_parser(
        "stdio",
        help="serve stdin/stdout with $CALLMODAL_API_KEY (the default command)",
        description=(
            "Serve MCP on stdin/stdout with CALLMODAL_API_KEY, CALLMODAL_BASE_URL and CALLMODAL_ORG_ID."
        ),
    )
    http = commands.add_parser(
        "http",
        help="serve stateless streamable HTTP; each request brings its key as a bearer token",
        description="Serve MCP over streamable HTTP. Clients send 'Authorization: Bearer <api key>'.",
    )
    http.add_argument(
        "--host",
        default=_env(HOST_ENV) or DEFAULT_HOST,
        help=f"bind address (${HOST_ENV}, default 127.0.0.1)",
    )
    http.add_argument(
        "--port",
        type=_port,
        default=_env(PORT_ENV) or str(DEFAULT_PORT),
        help=f"TCP port (${PORT_ENV}, default {DEFAULT_PORT})",
    )
    http.add_argument(
        "--path", default=_env(PATH_ENV) or MCP_PATH, help=f"MCP endpoint path (${PATH_ENV}, default /mcp)"
    )
    http.add_argument(
        "--base-url",
        default=_env(BASE_URL_ENV),
        help=f"CallModal API base URL (${BASE_URL_ENV}, default https://api.callmodal.com)",
    )
    http.add_argument(
        "--allowed-host",
        action="append",
        default=None,
        dest="allowed_hosts",
        help=f"accept only this Host header (repeatable; ${ALLOWED_HOSTS_ENV}, comma-separated); default any",
    )
    http.add_argument(
        "--log-level",
        default="info",
        choices=("critical", "error", "warning", "info", "debug"),
        help="uvicorn log level (default info)",
    )
    args = parser.parse_args(argv)
    if args.command == "http" and args.allowed_hosts is None:
        args.allowed_hosts = _hosts(_env(ALLOWED_HOSTS_ENV) or "")
    if not args.command:
        args.command = "stdio"
    return args


async def serve_stdio(api_key: str, base_url: str | None, org_id: str | None) -> None:
    """Serve stdin/stdout until it closes, every call through one client for ``api_key``."""
    async with callmodal.AsyncCallModal(api_key=api_key, base_url=base_url, org_id=org_id) as client:
        server = build_server(StaticClient(client), version=callmodal.__version__)
        await server.run_stdio_async()


def run_stdio() -> int:
    """``cm-mcp stdio``: needs ``$CALLMODAL_API_KEY``; stdout carries only the protocol."""
    api_key = _env(API_KEY_ENV)
    if api_key is None:
        sys.stderr.write(NO_KEY_MESSAGE + "\n")
        return EXIT_USAGE
    anyio.run(serve_stdio, api_key, _env(BASE_URL_ENV), _env(ORG_ENV))
    return 0


def run_http(args: argparse.Namespace) -> int:
    """``cm-mcp http``: uvicorn serving :func:`cm_mcp.http.build_http_app`."""
    import uvicorn  # noqa: PLC0415 - the stdio command never needs the HTTP server

    app = build_http_app(
        version=callmodal.__version__,
        base_url=args.base_url,
        path=args.path,
        allowed_hosts=args.allowed_hosts,
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level, server_header=False)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point of the ``cm-mcp`` script and of ``python -m cm_mcp``."""
    args = parse_args(argv)
    if args.command == "http":
        return run_http(args)
    return run_stdio()
