# cm-mcp

<!-- mcp-name: com.callmodal/mcp -->

The [CallModal](https://callmodal.com) MCP server: 14 tools to place and follow AI phone calls, read transcripts,
edit and publish conversational pathways, list voices and numbers, create custom tools, search knowledge bases and
read usage; the `callmodal://pathways/{id}` and `callmodal://calls/{id}/transcript` resources; and the
`design_pathway` prompt. Every tool calls the public API through the `callmodal` SDK with your API key, so the
key's scopes, plan limits and validation apply. Full guide, client configuration and tool catalogue:
<https://docs.callmodal.com/sdks/mcp/>.

## Run it

Local MCP clients (stdio), with [uv](https://docs.astral.sh/uv/):

```bash
CALLMODAL_API_KEY=cm_live_... uvx cm-mcp
```

or `pipx run --python python3.12 cm-mcp`, or `pip install cm-mcp` into a Python 3.12 environment and run
`cm-mcp`. Optional: `CALLMODAL_BASE_URL` (default `https://api.callmodal.com`) and `CALLMODAL_ORG_ID` (act in a
sub-account). Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "callmodal": {
      "command": "uvx",
      "args": ["cm-mcp"],
      "env": { "CALLMODAL_API_KEY": "cm_live_..." }
    }
  }
}
```

Claude Code: `claude mcp add --env CALLMODAL_API_KEY=cm_live_... --transport stdio callmodal -- uvx cm-mcp`.

No install at all: CallModal hosts the same server at `https://api.callmodal.com/v1/mcp` (streamable HTTP,
`Authorization: Bearer <api key>`, the key needs the `mcp` scope).

## Self-host the HTTP transport

```bash
cm-mcp http --host 0.0.0.0 --port 8080       # MCP at /mcp, health at GET /healthz
```

Stateless streamable HTTP with JSON responses. The process holds no key: every request must send its own
`Authorization: Bearer <api key>` (else `401`), which each tool call forwards to the API together with
`X-CM-Org-Id`. Settings: `--host`/`CM_MCP_HOST`, `--port`/`CM_MCP_PORT`, `--path`/`CM_MCP_PATH`,
`--base-url`/`CALLMODAL_BASE_URL`, `--allowed-host`/`CM_MCP_ALLOWED_HOSTS`. Put TLS in front of it.

## Safety

`send_call` and `create_batch` place real, billed phone calls; `stop_call` hangs up live calls; `publish_pathway`
changes what live calls run. The server asks for no confirmation itself: keep your client's tool approval on, and
give the assistant a key without `calls:write`, `batches:write`, `pathways:write` and `tools:write` when it only
needs to read.

## As a library

```python
from callmodal import AsyncCallModal
from cm_mcp import StaticClient, build_server

client = AsyncCallModal(api_key="cm_live_…")
server = build_server(StaticClient(client), version="2026-12-01")
server.run("stdio")
```

`TOOLS` maps each tool name to the operationId it calls; the coverage test checks each one exists in
`openapi/openapi.json`. `cm_mcp.http.build_http_app` returns the ASGI app of `cm-mcp http`.

## Transports in this repository

- **Streamable HTTP** at `/v1/mcp` in the api (`cm_api.mcp_mount`): stateless, JSON responses, `POST` only; the
  caller's API key needs the `mcp` scope. Each tool call re-enters the api in-process with the caller's key,
  `X-CM-Org-Id` header and peer address (`InProcessClients`), and counts in `cm_mcp_tool_calls_total`.
- **Standalone streamable HTTP**: `cm-mcp http` (`cm_mcp.http`), forwarding each request's key to the API over
  the network (`ForwardedKeyClients`).
- **stdio**: `cm-mcp` / `uvx cm-mcp` with `CALLMODAL_API_KEY`, or `cm mcp stdio` in the CLI
  (`pip install 'callmodal-cli[mcp]'`) with the CLI's profiles.

## Development

`scripts/gen_tool_catalogue.py` regenerates the tool catalogue of `apps/docs/docs/sdks/mcp.md` from `TOOL_SPECS`
and the OpenAPI document (`--check` fails when it is stale). `server.json` is the MCP Registry manifest; its
versions must equal this package's version (the release workflow checks it).
