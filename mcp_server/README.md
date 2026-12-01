# Connexity MCP Server

Standalone MCP adapter service for Connexity.

This package is the thin transport layer between an MCP client such as Claude
and the Connexity backend. It owns:

- MCP transport and tool registration
- MCP OAuth resource-server validation
- OAuth metadata proxying back to the main backend
- forwarding authenticated tool requests to backend `/api/v1/mcp/*` routes

For the contributor-facing architecture and tool-extension guide, see
[`../docs-internal/mcp-architecture.md`](../docs-internal/mcp-architecture.md).

## Current tools

- `list_workspaces`: the workspaces the connected person can reach. Call it first.
- `list_people(workspace_id)`: who is in the workspace's agency and what each person reaches. `invite_people`, `update_person` and `remove_person` change that, for an Admin's assistant and only after the person says yes.
- `prepare_workspace_deletion(workspace_id)`: what deleting the workspace would remove and who can delete it. It deletes nothing; only a person deletes a workspace, on the web.
- `create_workspace(name)`: a new workspace for a client, with the person as its member.
- `get_readiness(workspace_id)`: how complete the workspace's setup is, and what to do next.
- `connect_voice_platform(workspace_id, api_key, platform)`: connect Retell (or Vapi,
  ElevenLabs); the key is checked and stored encrypted.
- `add_agents(workspace_id, agents)`: add the client's Retell agents to the workspace, by
  their Retell ids, so their calls sync.

Claude.ai, Claude Code and ChatGPT can connect; see "Supported assistants" in
`docs-internal/mcp-architecture.md`.
- `list_agents(workspace_id, query?, cursor?, limit?)`: a workspace's agents.

Every tool answers in the standard shape (`data`, `rules`, `next_steps`, `guide`,
`next_cursor`). The server also sends connect instructions and serves guides as
resources at `connexity://guides/<name>` (markdown files in
`src/connexity_mcp_server/guides/`).

## Run locally

From the repo root:

```bash
make mcp
```

That target loads the repo root `.env`, syncs `mcp_server` dependencies, and starts
the MCP server.

## Configuration

The server reads these environment variables:

- `CONNEXITY_API_URL`
- `MCP_HOST`
- `MCP_PORT`
- `MCP_PATH`
- `MCP_SERVER_NAME`
- `MCP_PUBLIC_BASE_URL`
- `MCP_OAUTH_ISSUER_URL`
- `MCP_OAUTH_AUDIENCE` optional, defaults to the public MCP URL
- `MCP_OAUTH_REQUIRED_SCOPES` optional, comma- or space-separated; defaults to `mcp:access`
- `MCP_OAUTH_DISCOVERY_URL` optional override
- `MCP_OAUTH_JWKS_URL` optional override
- `MCP_OAUTH_RESOURCE_SERVER_URL` optional override; defaults to `${MCP_PUBLIC_BASE_URL}${MCP_PATH}`
- `MCP_DOCS_URL` optional; the docs a request without a token is pointed to, `https://app.connexity.ai/mcp-docs` by default

Local-dev fallbacks are built in:

- `CONNEXITY_API_URL` falls back to `API_URL` and then `http://localhost:8000/api/v1`
- `MCP_PUBLIC_BASE_URL` falls back to `https://${RAILWAY_PUBLIC_DOMAIN}` on Railway

The MCP server forwards the authenticated user's MCP OAuth access token to the
Connexity backend for `/mcp/*` requests. The backend validates that token and
uses the user id for audit fields. Every tool except `list_workspaces` is scoped to a
workspace the user can reach.

## Answers to people and crawlers

A request to the MCP endpoint without a token that works gets a 401 whose body says where
the docs are (`MCP_DOCS_URL`). Its status, `WWW-Authenticate` header and `error` code are
the ones assistants sign in from, and do not change. Every answer carries
`X-Robots-Tag: noindex, nofollow`; `/robots.txt` lets crawlers read, so that they see it
(`public_answers.py`).

## Mandatory OAuth for MCP transport

OAuth is mandatory for this MCP server. If OAuth resource-server configuration
is missing, the server should fail at startup rather than expose tools
anonymously.

Configure the MCP service as an OAuth-protected resource server:

- set `MCP_PUBLIC_BASE_URL` to the HTTPS origin Claude will reach
- set `MCP_OAUTH_ISSUER_URL` to the Connexity backend public origin
- optionally set `MCP_OAUTH_AUDIENCE`; if omitted it defaults to `${MCP_PUBLIC_BASE_URL}${MCP_PATH}`
- optionally set `MCP_OAUTH_REQUIRED_SCOPES`; it defaults to `mcp:access`

The Connexity backend includes the OAuth authorization server and Dynamic Client
Registration endpoints Claude needs, so users should only need to paste the MCP
URL into Claude. The backend issuer exposes metadata, JWKS, `/oauth/register`,
`/oauth/authorize`, and `/oauth/token`. `/oauth/authorize` sends the person to the web
app's `/connect` page to approve, so the backend's `SITE_URL` must be the web app's
address.
