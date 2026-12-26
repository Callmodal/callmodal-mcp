"""The 14 MCP tools of specs/26 §5: input models (the published input schemas) and the SDK call of each.

Every tool calls the public API through :class:`callmodal.AsyncCallModal`, so the API enforces the operation's
scope, plan gates, and validation; the input models only describe and pre-check the arguments. Arguments left
out (or ``null``) are not sent, so the API's own defaults apply.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any, Final, Literal

from mcp.server.mcpserver.utilities.func_metadata import ArgModelBase
from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema

from callmodal import AsyncCallModal

from .results import Payload, jsonable

__all__ = [
    "TOOLS",
    "TOOL_SPECS",
    "USAGE_DEFAULT_DAYS",
    "BatchCall",
    "ToolArguments",
    "ToolContext",
    "ToolSpec",
]

E164_PATTERN: Final = r"^\+[1-9][0-9]{1,14}$"
USAGE_DEFAULT_DAYS: Final = 30
"""``get_usage`` without ``from``: the 30 UTC days ending with ``to`` (default today)."""

TRANSCRIPT_FIELDS: Final = frozenset({"transcripts", "concatenated_transcript"})

JsonObject = dict[str, Any]
VersionSelector = Annotated[int, Field(ge=0)] | Literal["production", "staging", "draft"]

UriString = Annotated[str, WithJsonSchema({"type": "string", "format": "uri"})]


class ToolArguments(ArgModelBase):
    """Base of every tool input model.

    MCPServer calls a tool function with the validated arguments one level deep (keyed by alias); a tool
    here receives the validated model itself as ``arguments`` instead, so aliased inputs (``from``,
    ``global``) work.
    """

    model_config = ConfigDict(extra="forbid", populate_by_name=True, arbitrary_types_allowed=True)

    def model_dump_one_level(self) -> dict[str, Any]:
        return {"arguments": self}

    def api_fields(self, *, exclude: frozenset[str] = frozenset()) -> JsonObject:
        """The set arguments as API field names (aliases), JSON-ready; ``None`` values are dropped."""
        return self.model_dump(mode="json", by_alias=True, exclude_none=True, exclude=set(exclude))


@dataclass(frozen=True)
class ToolContext:
    """What a tool body needs besides its arguments."""

    client: AsyncCallModal
    now: Callable[[], datetime]


class SendCallArguments(ToolArguments):
    phone_number: Annotated[str, Field(pattern=E164_PATTERN, description="Destination number in E.164.")]
    task: Annotated[str | None, Field(description="Prompt of the agent (free-form runner).")] = None
    pathway_id: Annotated[str | None, Field(description="Pathway to run instead of a task.")] = None
    pathway_version: Annotated[
        VersionSelector | None,
        Field(description="Pathway version number or environment (default production)."),
    ] = None
    persona_id: Annotated[str | None, Field(description="Persona to run.")] = None
    agent_id: Annotated[str | None, Field(description="Agent to run.")] = None
    voice: Annotated[str | None, Field(description="Voice name or id.")] = None
    first_sentence: Annotated[str | None, Field(description="First utterance, verbatim.")] = None
    from_: Annotated[
        str | None,
        Field(alias="from", pattern=E164_PATTERN, description="Caller id: one of the org's numbers."),
    ] = None
    request_data: Annotated[
        JsonObject | None, Field(description="Variables available to the agent as {{key}}.")
    ] = None
    metadata: Annotated[
        JsonObject | None, Field(description="Echoed in webhooks; never shown to the agent.")
    ] = None
    record: Annotated[bool | None, Field(description="Record the call.")] = None
    max_duration: Annotated[int | None, Field(ge=1, le=240, description="Hard limit in minutes.")] = None
    webhook: Annotated[UriString | None, Field(description="URL that receives the call webhooks.")] = None
    wait_for_greeting: Annotated[bool | None, Field(description="Stay silent until the callee speaks.")] = (
        None
    )


class GetCallArguments(ToolArguments):
    call_id: Annotated[str, Field(description="Call id.")]
    include_transcript: Annotated[bool, Field(description="Include the transcript fields.")] = True


class ListCallsArguments(ToolArguments):
    limit: Annotated[int, Field(ge=1, le=100, description="Calls to return (newest first).")] = 25
    status: Annotated[str | None, Field(description="Comma-separated call statuses.")] = None
    from_: Annotated[str | None, Field(alias="from", description="Caller number (E.164).")] = None
    to: Annotated[str | None, Field(description="Callee number (E.164).")] = None
    start_date: Annotated[date | None, Field(description="First creation day, in the org timezone.")] = None
    end_date: Annotated[date | None, Field(description="Last creation day (inclusive).")] = None
    batch_id: Annotated[str | None, Field(description="Batch of the calls.")] = None


class CallIdArguments(ToolArguments):
    call_id: Annotated[str, Field(description="Call id.")]


class ListPathwaysArguments(ToolArguments):
    folder_id: Annotated[str | None, Field(description="Only pathways in this folder.")] = None
    limit: Annotated[int | None, Field(ge=1, le=100, description="Page size.")] = None


class GetPathwayArguments(ToolArguments):
    pathway_id: Annotated[str, Field(description="Pathway id.")]
    version: Annotated[
        VersionSelector | None, Field(description="Version number or environment (default the draft).")
    ] = None


class UpdatePathwayArguments(ToolArguments):
    pathway_id: Annotated[str, Field(description="Pathway id.")]
    name: Annotated[str | None, Field(description="Pathway name.")] = None
    description: Annotated[str | None, Field(description="Pathway description.")] = None
    nodes: Annotated[
        list[JsonObject] | None, Field(description="PathwayNode objects; replace the draft's nodes.")
    ] = None
    edges: Annotated[
        list[JsonObject] | None, Field(description="PathwayEdge objects; replace the draft's edges.")
    ] = None
    global_config: Annotated[JsonObject | None, Field(description="Graph-wide settings.")] = None


class PublishPathwayArguments(ToolArguments):
    pathway_id: Annotated[str, Field(description="Pathway id.")]
    promote_to: Annotated[
        Literal["production", "staging"] | None, Field(description="Environment to pin (default production).")
    ] = None
    version_number: Annotated[
        int | None, Field(ge=1, description="Version to publish (default the draft).")
    ] = None


class ListVoicesArguments(ToolArguments):
    search: Annotated[str | None, Field(description="Name or description substring.")] = None
    language: Annotated[str | None, Field(description="A language code the voice speaks.")] = None
    gender: Annotated[str | None, Field(description="Gender label.")] = None
    category: Annotated[
        Literal["all", "platform", "org"] | None,
        Field(description="platform = the catalogue, org = the org's own voices, all = both (default)."),
    ] = None
    limit: Annotated[int | None, Field(ge=1, le=200, description="Page size.")] = None


class CreateToolArguments(ToolArguments):
    name: Annotated[str, Field(description="Function name shown to the agent.")]
    description: Annotated[str, Field(description="When the agent should call the tool.")]
    url: Annotated[str, Field(description="Request URL; {{vars}} are rendered at call time.")]
    method: Annotated[
        Literal["GET", "POST", "PUT", "PATCH", "DELETE"] | None,
        Field(description="HTTP method (default POST)."),
    ] = None
    headers: Annotated[dict[str, str] | None, Field(description="Request headers.")] = None
    body: Annotated[JsonObject | None, Field(description="Request body template.")] = None
    query: Annotated[dict[str, str] | None, Field(description="Query parameters.")] = None
    input_schema: Annotated[JsonObject | None, Field(description="JSON Schema of the tool input.")] = None
    response_map: Annotated[
        dict[str, str] | None, Field(description="Variable name -> JSONPath in the response.")
    ] = None
    speech: Annotated[str | None, Field(description="Said while the tool runs.")] = None
    timeout_ms: Annotated[int | None, Field(ge=100, le=60000, description="Request timeout in ms.")] = None


class SearchKnowledgeArguments(ToolArguments):
    kb_id: Annotated[str, Field(description="Knowledge base id (KB-<uuid>).")]
    query: Annotated[str, Field(description="Search query.")]
    top_k: Annotated[int, Field(ge=1, le=20, description="Chunks to return.")] = 5


class ListNumbersArguments(ToolArguments):
    limit: Annotated[int | None, Field(ge=1, le=1000, description="Numbers to return.")] = None


class BatchCall(BaseModel):
    """One call of a batch."""

    model_config = ConfigDict(extra="forbid")

    phone_number: Annotated[str, Field(description="Destination number in E.164.")]
    request_data: Annotated[JsonObject | None, Field(description="Variables of this call.")] = None
    metadata: Annotated[JsonObject | None, Field(description="Metadata of this call.")] = None


class CreateBatchArguments(ToolArguments):
    calls: Annotated[
        list[BatchCall], Field(min_length=1, max_length=100_000, description="The calls to place.")
    ]
    global_: Annotated[
        JsonObject | None, Field(alias="global", description="Send Call parameters shared by every call.")
    ] = None
    label: Annotated[str | None, Field(description="Batch label.")] = None
    status_webhook: Annotated[
        UriString | None, Field(description="URL that receives the batch webhooks.")
    ] = None
    start_time: Annotated[
        datetime | None, Field(description="When dialing starts (default immediately).")
    ] = None


class GetUsageArguments(ToolArguments):
    from_: Annotated[
        date | None, Field(alias="from", description="First UTC day (default 29 days before to).")
    ] = None
    to: Annotated[date | None, Field(description="Last UTC day, inclusive (default today).")] = None
    group_by: Annotated[
        Literal["day", "meter"] | None, Field(description="Group rows by day (default) or meter.")
    ] = None


type ToolBody = Callable[[ToolContext, Any], Awaitable[Payload]]


@dataclass(frozen=True)
class ToolSpec:
    """One tool: its name, the operation it calls, its input model, and its body."""

    name: str
    operation_id: str
    description: str
    arguments: type[ToolArguments]
    body: ToolBody
    read_only: bool


async def _send_call(tool: ToolContext, arguments: SendCallArguments) -> Payload:
    return await tool.client.calls.send(**arguments.api_fields())


async def _get_call(tool: ToolContext, arguments: GetCallArguments) -> Payload:
    call = jsonable(await tool.client.calls.get(arguments.call_id))
    if not arguments.include_transcript:
        return {key: value for key, value in call.items() if key not in TRANSCRIPT_FIELDS}
    return call


async def _list_calls(tool: ToolContext, arguments: ListCallsArguments) -> Payload:
    return await tool.client.calls.list(**arguments.api_fields()).first_page()


async def _stop_call(tool: ToolContext, arguments: CallIdArguments) -> Payload:
    return await tool.client.calls.stop(arguments.call_id)


async def _list_pathways(tool: ToolContext, arguments: ListPathwaysArguments) -> Payload:
    return await tool.client.pathways.list(**arguments.api_fields())


async def _get_pathway(tool: ToolContext, arguments: GetPathwayArguments) -> Payload:
    return await tool.client.pathways.get(
        arguments.pathway_id, **arguments.api_fields(exclude=frozenset({"pathway_id"}))
    )


async def _update_pathway(tool: ToolContext, arguments: UpdatePathwayArguments) -> Payload:
    body = arguments.api_fields(exclude=frozenset({"pathway_id"}))
    return await tool.client.pathways.update(arguments.pathway_id, **body)


async def _publish_pathway(tool: ToolContext, arguments: PublishPathwayArguments) -> Payload:
    body = arguments.api_fields(exclude=frozenset({"pathway_id", "promote_to"}))
    if arguments.promote_to is not None:
        body["environment"] = arguments.promote_to
    return await tool.client.pathways.publish(arguments.pathway_id, **body)


async def _list_voices(tool: ToolContext, arguments: ListVoicesArguments) -> Payload:
    params = arguments.api_fields(exclude=frozenset({"category"}))
    if arguments.category is not None:
        params["scope"] = arguments.category
    return await tool.client.voices.list(**params)


async def _create_tool(tool: ToolContext, arguments: CreateToolArguments) -> Payload:
    body = arguments.api_fields(exclude=frozenset({"response_map"}))
    if arguments.response_map is not None:
        body["response"] = arguments.response_map
    return await tool.client.tools.create(**body)


async def _search_knowledge(tool: ToolContext, arguments: SearchKnowledgeArguments) -> Payload:
    return await tool.client.knowledge.search(arguments.kb_id, query=arguments.query, top_k=arguments.top_k)


async def _list_numbers(tool: ToolContext, arguments: ListNumbersArguments) -> Payload:
    return await tool.client.numbers.inbound.list(**arguments.api_fields())


async def _create_batch(tool: ToolContext, arguments: CreateBatchArguments) -> Payload:
    body = arguments.api_fields(exclude=frozenset({"calls", "start_time"}))
    body["call_objects"] = [call.model_dump(mode="json", exclude_none=True) for call in arguments.calls]
    if arguments.start_time is not None:
        body["schedule"] = {"start_at": arguments.start_time.isoformat()}
    return await tool.client.batches.create(**body)


def _midnight(day: date) -> str:
    """The UTC midnight starting ``day`` (the usage API groups days in UTC)."""
    return datetime.combine(day, time(), tzinfo=UTC).isoformat()


async def _get_usage(tool: ToolContext, arguments: GetUsageArguments) -> Payload:
    last = arguments.to if arguments.to is not None else tool.now().date()
    first = arguments.from_ if arguments.from_ is not None else last - timedelta(days=USAGE_DEFAULT_DAYS - 1)
    params: JsonObject = {"from": _midnight(first), "to": _midnight(last + timedelta(days=1))}
    if arguments.group_by is not None:
        params["group_by"] = arguments.group_by
    return await tool.client.usage.get(**params)


TOOL_SPECS: Final[tuple[ToolSpec, ...]] = (
    ToolSpec(
        "send_call",
        "calls_send",
        "Place an outbound AI phone call with a task prompt, a pathway, a persona, or an agent.",
        SendCallArguments,
        _send_call,
        read_only=False,
    ),
    ToolSpec(
        "get_call",
        "calls_get",
        "Fetch one call: status, timing, outcome, analysis and (by default) the transcript.",
        GetCallArguments,
        _get_call,
        read_only=True,
    ),
    ToolSpec(
        "list_calls",
        "calls_list",
        "List recent calls, newest first, filtered by status, numbers, dates or batch.",
        ListCallsArguments,
        _list_calls,
        read_only=True,
    ),
    ToolSpec("stop_call", "calls_stop", "Hang up a live call.", CallIdArguments, _stop_call, read_only=False),
    ToolSpec(
        "list_pathways",
        "pathways_list",
        "List the org's conversational pathways.",
        ListPathwaysArguments,
        _list_pathways,
        read_only=True,
    ),
    ToolSpec(
        "get_pathway",
        "pathways_get",
        "Fetch a pathway with the nodes and edges of one version (default the draft).",
        GetPathwayArguments,
        _get_pathway,
        read_only=True,
    ),
    ToolSpec(
        "update_pathway",
        "pathways_update",
        "Update a pathway's draft: name, description, nodes, edges, or global config.",
        UpdatePathwayArguments,
        _update_pathway,
        read_only=False,
    ),
    ToolSpec(
        "publish_pathway",
        "pathways_publish",
        "Validate a pathway version and pin it to production or staging.",
        PublishPathwayArguments,
        _publish_pathway,
        read_only=False,
    ),
    ToolSpec(
        "list_voices",
        "voices_list",
        "List the voices available to the org (catalogue and own voices).",
        ListVoicesArguments,
        _list_voices,
        read_only=True,
    ),
    ToolSpec(
        "create_tool",
        "tools_create",
        "Create a custom HTTP tool agents can call during conversations.",
        CreateToolArguments,
        _create_tool,
        read_only=False,
    ),
    ToolSpec(
        "search_knowledge",
        "knowledge_search",
        "Search a knowledge base and return its best matching chunks.",
        SearchKnowledgeArguments,
        _search_knowledge,
        read_only=True,
    ),
    ToolSpec(
        "list_numbers",
        "inbound_list",
        "List the org's phone numbers with their inbound configuration.",
        ListNumbersArguments,
        _list_numbers,
        read_only=True,
    ),
    ToolSpec(
        "create_batch",
        "batches_create",
        "Create a batch of outbound calls sharing global Send Call parameters.",
        CreateBatchArguments,
        _create_batch,
        read_only=False,
    ),
    ToolSpec(
        "get_usage",
        "usage_get",
        "Metered usage (quantity and price) per UTC day or meter.",
        GetUsageArguments,
        _get_usage,
        read_only=True,
    ),
)

TOOLS: Final[Mapping[str, str]] = {spec.name: spec.operation_id for spec in TOOL_SPECS}
"""Tool name -> the operationId it calls (the MCP part of the specs/26 §8 coverage contract)."""
