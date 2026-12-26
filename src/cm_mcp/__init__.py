"""CallModal MCP server (specs/26 §5): tools, resources and prompts via the ``callmodal`` SDK."""

from .clients import ClientProvider, StaticClient
from .server import INSTRUCTIONS, SERVER_NAME, ToolCallObserver, build_server
from .tools import TOOLS

__all__ = [
    "INSTRUCTIONS",
    "SERVER_NAME",
    "TOOLS",
    "ClientProvider",
    "StaticClient",
    "ToolCallObserver",
    "build_server",
]
