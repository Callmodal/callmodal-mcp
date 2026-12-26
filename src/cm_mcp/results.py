"""Tool results (specs/26 §5): JSON text content plus ``structuredContent``; API errors as ``isError``.

> The error codes come from the API (specs/31); a request that never reached it reports
> ``UPSTREAM_TIMEOUT`` (timed out) or ``SERVICE_UNAVAILABLE`` (no connection). The API key never appears in a
> result: the SDK's error messages carry the API's message only.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from mcp_types import CallToolResult, TextContent
from pydantic import BaseModel

from callmodal import APIConnectionError, APIStatusError, APITimeoutError, CallModalError

__all__ = [
    "CONNECTION_ERROR_CODE",
    "TIMEOUT_ERROR_CODE",
    "Payload",
    "ToolFailure",
    "error_result",
    "jsonable",
    "tool_failure",
    "tool_result",
]

TIMEOUT_ERROR_CODE = "UPSTREAM_TIMEOUT"
CONNECTION_ERROR_CODE = "SERVICE_UNAVAILABLE"

type Payload = BaseModel | Sequence[BaseModel] | Mapping[str, Any]


def jsonable(value: Payload) -> dict[str, Any]:
    """The JSON object of a response: a model as the API names its fields, a list as ``{"data": [...]}``."""
    if isinstance(value, BaseModel):
        dumped: dict[str, Any] = value.model_dump(mode="json", by_alias=True)
        return dumped
    if isinstance(value, Mapping):
        return dict(value)
    return {"data": [item.model_dump(mode="json", by_alias=True) for item in value]}


def _text(structured: Mapping[str, Any]) -> TextContent:
    return TextContent(type="text", text=json.dumps(structured, ensure_ascii=False, indent=2))


def tool_result(value: Payload) -> CallToolResult:
    """A successful result: the response as JSON text and as ``structuredContent``."""
    structured = jsonable(value)
    return CallToolResult(content=[_text(structured)], structured_content=structured)


@dataclass(frozen=True)
class ToolFailure:
    """An SDK failure as a tool reports it."""

    code: str
    message: str
    status: int | None
    request_id: str | None

    @property
    def text(self) -> str:
        return f"{self.code}: {self.message}"


def tool_failure(exc: CallModalError) -> ToolFailure:
    """The API error code and message of ``exc`` (or the transport failure)."""
    if isinstance(exc, APIStatusError):
        code = exc.code or f"HTTP_{exc.status_code}"
        return ToolFailure(code, exc.message, exc.status_code, exc.request_id)
    if isinstance(exc, APITimeoutError):
        return ToolFailure(TIMEOUT_ERROR_CODE, "The CallModal API did not answer in time.", None, None)
    if isinstance(exc, APIConnectionError):
        return ToolFailure(CONNECTION_ERROR_CODE, "The CallModal API could not be reached.", None, None)
    return ToolFailure("INTERNAL_ERROR", str(exc), None, None)


def error_result(exc: CallModalError) -> CallToolResult:
    """``isError: true``: the error as ``"<code>: <message>"`` text and as ``{"error": {...}}``."""
    error = tool_failure(exc)
    return CallToolResult(
        content=[TextContent(type="text", text=error.text)],
        structured_content={"error": asdict(error)},
        is_error=True,
    )
