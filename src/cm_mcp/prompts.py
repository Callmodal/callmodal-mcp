"""MCP prompts (specs/26 §5): ``design_pathway`` drafts a conversational pathway for a use case."""

from __future__ import annotations

from typing import Annotated, Any, Final

from mcp.server.mcpserver import MCPServer, UserMessage
from pydantic import Field

__all__ = ["DESIGN_PATHWAY_GUIDE", "design_pathway", "register_prompts"]

DESIGN_PATHWAY_GUIDE: Final = """\
Design a CallModal conversational pathway for the use case below.

A pathway is a directed graph the voice agent walks during a call (specs/11 §3):
- `nodes`: objects with `id` (unique, 1-64 characters of [A-Za-z0-9_-]), `type` (`Default` for a spoken step,
  `Wait for Response`, `Webhook`, `Knowledge Base`, `Transfer Call`, `End Call`, `SMS`, ...), and `data` with
  `name` (unique) and either `prompt` (what the agent should achieve in this step) or `text` (said verbatim).
  Exactly one node has `data.isStart: true`.
- `edges`: objects with `id`, `source` and `target` node ids, and `data.label` describing the condition
  under which the conversation moves along the edge (for example "Caller wants to reschedule").
- `global_config`: optional graph-wide settings, such as `globalPrompt` shared by every node.

Steps:
1. List the conversation stages and the decisions between them; keep each node focused on one goal.
2. Give every non-terminal node at least one outgoing edge and make every path end in an `End Call` or
   `Transfer Call` node.
3. Write the nodes and edges as JSON.
4. Save the draft with the `update_pathway` tool (`pathway_id`, `nodes`, `edges`, `global_config`), read any
   validation errors it returns and fix them.
5. When the draft saves cleanly, publish it with the `publish_pathway` tool (`promote_to` = "staging" to
   try it first, or "production").
"""


def design_pathway(
    use_case: Annotated[str, Field(description="What the agent should accomplish on the call.")],
    constraints: Annotated[
        str | None, Field(description="Rules the pathway must respect (tone, compliance, hand-offs).")
    ] = None,
) -> list[UserMessage]:
    """A structured instruction to draft a pathway, save it, and publish it."""
    text = f"{DESIGN_PATHWAY_GUIDE}\nUse case: {use_case}\n"
    if constraints:
        text += f"Constraints: {constraints}\n"
    return [UserMessage(text)]


def register_prompts(server: MCPServer[Any]) -> None:
    """Add ``design_pathway`` to ``server``."""
    server.prompt(name="design_pathway", description="Draft, save and publish a conversational pathway.")(
        design_pathway
    )
