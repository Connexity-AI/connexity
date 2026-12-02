# MCP Architecture

How MCP is wired into Connexity, the rules every tool follows, and how to add one.

MCP is the assistant's main way into the product. Every feature ships its tools
(`CLAUDE.md` rule 10): few, shaped around the work, scoped to a workspace, paginated, and
answering in the standard shape below.

## Why MCP is a separate service

Connexity does not expose MCP from the main backend process. A dedicated adapter in
[`mcp_server/`](../mcp_server) handles MCP transport, MCP-specific OAuth and tool
registration, and forwards each call to backend `/api/v1/mcp/*` routes with the user's
own token. The backend stays the system of record: it authenticates again, decides
access, writes the answer and records who did what.

## High-level flow

```text
MCP client (Claude Code, ChatGPT, …)
  -> MCP HTTP transport on /mcp
  -> FastMCP tool in mcp_server/src/connexity_mcp_server/app.py
  -> tool handler in mcp_server/src/connexity_mcp_server/tools.py
  -> backend client in mcp_server/src/connexity_mcp_server/client.py
  -> backend /api/v1/mcp/workspaces/{workspace_id}/… route
  -> CRUD/services/models in backend
```

OAuth discovery and token issuance follow a parallel path:

```text
MCP client
  -> MCP server /.well-known/* and /oauth/*
  -> proxy to backend OAuth endpoints
  -> backend issues OAuth tokens
  -> MCP server validates bearer token and forwards it to backend /mcp routes
```

## The rules every tool follows

### Connections are per user

An OAuth token belongs to the person who approved the connection (its `sub`), and
refresh tokens are stored per person and client. A person may connect as many
assistants as they like. Each reaches exactly the workspaces that person can reach
(Decided 2026-11-12). The token carries no workspace. Which workspaces a person
reaches follows their place in each agency ([`agency.md`](./agency.md)); `list_workspaces`
names each workspace's agency, the person's role in it and whether they can approve.

### Two kinds of token

| Kind | Who uses it | How it is checked |
|---|---|---|
| OAuth access token (a signed JWT) | Claude.ai, ChatGPT, Claude Code after `/mcp` sign-in | The adapter checks the signature against the backend's keys; the backend checks it again on every call |
| Personal access token (`cxp_…`) | Claude Code without a sign-in: the setup prompt from Readiness | The adapter asks the backend (`GET /mcp/workspaces` with the token) and trusts a yes for 60 seconds; the backend looks the hash up on every call |

Personal access tokens (Decided by Dmytro, 2026-11-13) belong to a person, never expire,
are stored hashed (`personal_access_token`) and are never shown: they are only inside the
setup prompt the person copies. The person creates one with **Copy setup prompt** on Work
("Connect assistant", and "Show how" on the onboarding task), which names it "Claude Code",
then "Claude Code 2", or with **Create token** in Account › Assistant access, which asks for
a name (Decided by Dmytro, 2026-11-30). Two of a person's working tokens never have the
same name. They revoke one in Account; the web routes are `/api/v1/personal-access-tokens`. A revoked token is refused on its next tool
call; the adapter's cache only delays refusing the connection handshake. Records of who
did what name the token's name ("Claude Code") where they name the OAuth client for
OAuth. There are no MCP tools to create or revoke tokens: an assistant does not manage
the credential it runs on (Decided by Dmytro, 2026-11-13).

### Every call is scoped to a workspace

A workspace is a company: one client of an agency. Every backend `/mcp` route except
`GET` and `POST /mcp/workspaces` has the workspace in its path,
`/api/v1/mcp/workspaces/{workspace_id}/…`, and depends on `McpWorkspaceDep`
(`require_mcp_workspace` in `backend/app/api/deps.py`).

- Access is decided in one place: `backend/app/crud/workspace.py`. A person reaches
  the workspaces they are a member of (`workspace_member`). The workspace opened last on the
  web (`user.company_id`) plays no part in MCP: every call names its workspace.
- A workspace the person cannot reach answers 404 "Workspace not found", the same as one
  that does not exist.
- `test_every_mcp_route_is_scoped_to_a_workspace` fails on any `/mcp` route without the
  workspace in its path.
- Tools take `workspace_id` as a required argument. `list_workspaces` is where the
  assistant gets it.

### One answer shape

Every route answers with `McpAnswer` (`backend/app/models/mcp.py`), and every tool
returns it unchanged (`Answer` in `mcp_server/.../models.py`):

| Field | What it holds |
|---|---|
| `data` | The facts: the result of the call |
| `rules` | The rules that apply to what was returned, one sentence each. Short; not documentation |
| `next_steps` | Steps the assistant can take next, in order, naming the tool to call |
| `guide` | URI of the guide for this part of Connexity (`connexity://guides/<name>`) |
| `next_cursor` | On lists: pass back as `cursor` for the next page; empty on the last page |

The backend writes `rules` and `next_steps`, because it knows the state; the adapter
only validates and passes them through.

Errors use the same idea. A route raises `HTTPException` with an `McpErrorDetail` as its
`detail`: `error`, `next_steps` and `guide`. The adapter turns it into one line the
assistant can act on: "Workspace not found. Next steps: 1. Call `list_workspaces` …
Guide: connexity://guides/workspaces". FastAPI's 422 for an invalid argument becomes
the same kind of line, naming the argument.

### Pagination

Lists take `cursor` and `limit` (default 25, at most 100) and return `next_cursor`. The
cursor is opaque to the assistant. A cursor that does not decode answers 400 with a next
step to start over.

### Instructions and guides

- The MCP server sends short **connect instructions** (`INSTRUCTIONS` in
  `mcp_server/.../guides.py`): what Connexity is, start with `list_workspaces`, follow
  `rules`, read the `guide`.
- **Guides** are markdown files in `mcp_server/src/connexity_mcp_server/guides/`, listed
  in `GUIDES` and served as MCP resources at `connexity://guides/<name>`. A feature that
  adds tools adds or extends its guide and points its answers' `guide` at it.

## Supported assistants

A person approves an assistant in the web app (Decided by Dmytro, 2026-11-30):

1. The assistant opens `/oauth/authorize` on the backend, which checks the request (client,
   callback, PKCE, resource) and redirects to `/connect` on the web app (`SITE_URL`) with
   the request in the address. Nothing is stored.
2. `/connect` reads it through `GET /api/v1/assistant-connection`. A person who is signed in
   sees who asks, what it will be able to do and who they are; one who is not signs in or
   creates an account first. Google sign-in comes back to the request, in the signed state.
3. **Allow** (`POST …/allow`, needs the web session) answers with the assistant's callback
   and its code; **Cancel** (`POST …/cancel`) with `access_denied`.

Every step checks the whole request again (`backend/app/services/assistant_connection.py`).
The page cannot be framed (`next.config.mjs`). Connecting this way needs the web app
running; a setup prompt with a token does not. Listing and revoking these connections in
Account is not built yet.

The backend is the OAuth authorization server; assistants register with Dynamic Client
Registration (RFC 7591) as public clients with PKCE (S256). Callback addresses are decided
in `backend/app/core/oauth_redirects.py`:

| Assistant | Callback |
|---|---|
| Claude.ai, Claude Desktop | `https://claude.ai/api/mcp/auth_callback` (and the `claude.com` one) |
| Claude Code and other local apps (when signing in instead of using a personal access token) | `http://localhost`, `127.0.0.1` or `[::1]` on any port (RFC 8252). A registered loopback callback matches on any port. |
| ChatGPT | `https://chatgpt.com/connector_platform_oauth_redirect`, or `https://chatgpt.com/connector/oauth/{callback_id}` |
| Others | Exact addresses in `OAUTH_ALLOWED_REDIRECT_URIS` |

Every authorization response carries `iss` (RFC 9207), and the metadata says so
(`authorization_response_iss_parameter_supported`). Without it ChatGPT uses a different
callback per connection. Client ID Metadata Documents are not supported yet; both Claude
and ChatGPT fall back to registration.

Every tool declares hints (`readOnlyHint`, `destructiveHint`, `openWorldHint`) so an
assistant knows when to ask the person first. The guide for people is
`connexity://guides/connect`.

## Main components

### MCP adapter app (`mcp_server/.../app.py`)

Builds the FastAPI app and the `FastMCP` server. It fails fast when MCP OAuth config is
missing, registers tools and guide resources, mounts the streamable HTTP transport at
`MCP_PATH`, exposes `/healthz`, proxies OAuth metadata and endpoints to the backend, and
serves the OAuth protected-resource metadata. Keep it orchestration only.

### MCP token verification (`mcp_server/.../auth.py`)

`OidcTokenVerifier` validates issuer, audience, JWKS signature and scopes of OAuth
tokens, asks the backend about personal access tokens, and puts the token in the MCP
auth context for the client to forward.

### Backend forwarding client (`mcp_server/.../client.py`)

The adapter's only backend transport. It forwards the current user's bearer token on
every request and turns error answers into text the assistant can act on.

### Tool handlers and result models (`tools.py`, `models.py`)

Thin functions that call the client and validate the payload into a typed `Answer`. No
database, ownership or business logic here.

### Backend MCP routes (`backend/app/api/routes/mcp.py`)

Protected by `require_mcp_user` (an OAuth token with the right audience, issuer and
`mcp:access` scope, or a personal access token that is not revoked; either for an active
user) and, below `/mcp/workspaces/{workspace_id}`, by `require_mcp_workspace`.
They own validation, CRUD calls, state changes and the answer's rules and next steps.

## How to add a tool

1. **Prefer extending a tool.** A new filter or field on an existing tool beats a
   near-duplicate tool.
2. **Backend route** in `backend/app/api/routes/mcp.py`, under
   `/workspaces/{workspace_id}/…`, with `workspace: McpWorkspaceDep`. Query through
   `app/crud/` with `workspace.id` as the company. Answer `McpAnswer[YourModel]` with
   rules, next steps and a guide. Raise errors with an `McpErrorDetail`. On writes, take
   `current_user: McpCurrentUser` and record who did it.
3. **Client method** in `client.py`, mapping one-to-one to the route.
4. **Result model** in `models.py`: `Answer[YourModel]`.
5. **Handler** in `tools.py`: call the client, `model_validate` the payload.
6. **Register** it in `app.py` with a docstring the assistant reads: what it returns and
   which arguments matter. Give every input a one-line description
   (`Annotated[..., Field(description=...)]`, or a shared one such as `WorkspaceId`).
7. **Contract page:** add its entry to `contract.py` (group, one plain line for a person,
   its guide, and `needs_yes` only when the person must say yes first). The public
   `/mcp-docs` page shows it from `GET /manifest`; a tool without an entry or an input
   without a description fails `tests/test_contract.py`.
8. **Guide:** add or extend the guide its answers point to, and list it in `GUIDES`.
9. **Tests on both sides:** backend route tests in
   `backend/app/tests/api/routes/test_mcp.py` (answer shape, an unreachable workspace,
   paging, audit fields on writes); adapter tests in `mcp_server/tests/` (token
   forwarded, arguments sent, answer kept).
10. **Run** `make check`.

## The contract page

`GET /manifest` on the MCP server is public and read only: the server version and URL,
what a tool may do, the tools by group (each with its effect, whether
it needs the person's yes, its line, guide and inputs) and the guides with their text.
It joins `contract.py` with what the running server has: the effect comes from each
tool's annotations (read only; reaches out to read the platform, or to run the agent;
otherwise writes), the inputs from its input schema. No workspace data, no auth.

The web app's `/mcp-docs` page (outside the signed-in area) is built from it on the
server and read again every five minutes (`MCP_URL`). When the manifest cannot be read,
the page says so.

The page's Onboarding section reads the backend's public `GET /api/v1/onboarding/steps`:
the onboarding steps in the order of `ONBOARDING_STEPS` (`app/services/onboarding.py`),
the same list Readiness, Work and the assistant's onboarding instructions follow.

## Current tools

| MCP tool | Backend route |
|---|---|
| `list_workspaces` | `GET /api/v1/mcp/workspaces` |
| `create_workspace(name)` | `POST /api/v1/mcp/workspaces` |
| `move_task(workspace_id, key, before?)` | `POST /api/v1/mcp/workspaces/{workspace_id}/tasks/move` |
| `list_tasks(workspace_id, cursor?, limit?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/tasks` |
| `get_next_task(workspace_id, session?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/next-task` |
| `get_readiness(workspace_id)` | `GET /api/v1/mcp/workspaces/{workspace_id}/readiness` |
| `connect_voice_platform(workspace_id, api_key, platform)` | `POST /api/v1/mcp/workspaces/{workspace_id}/connections` |
| `add_agents(workspace_id, agents)` | `POST /api/v1/mcp/workspaces/{workspace_id}/agents` |
| `list_agents(workspace_id, query?, period?, cursor?, limit?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/agents` |
| `scan_calls(workspace_id)` | `POST /api/v1/mcp/workspaces/{workspace_id}/scan` |
| `list_categories(workspace_id)` | `GET /api/v1/mcp/workspaces/{workspace_id}/categories` |
| `get_call(workspace_id, call_id)` | `GET /api/v1/mcp/workspaces/{workspace_id}/calls/{call_id}` |
| `list_calls(workspace_id, query?, agent_id?, result?, category?, period?, issue_id?, cursor?, limit?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/calls` |
| `list_issues(workspace_id, query?, agent_id?, category?, severity?, status?, period?, cursor?, limit?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/issues` |
| `get_agent(workspace_id, agent_id, period?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/agents/{agent_id}` |
| `get_spec(workspace_id, agent_id, version?, include_prompt?, compare?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/agents/{agent_id}/spec` |
| `write_spec(workspace_id, agent_id, rules)` | `POST /api/v1/mcp/workspaces/{workspace_id}/agents/{agent_id}/spec` |
| `mark_critical_rules(workspace_id, agent_id, critical?, not_critical?)` | `POST /api/v1/mcp/workspaces/{workspace_id}/agents/{agent_id}/spec/critical` |
| `write_scenarios(workspace_id, agent_id, scenarios)` | `POST /api/v1/mcp/workspaces/{workspace_id}/agents/{agent_id}/scenarios` |
| `list_scenarios(workspace_id, agent_id, rule_key?, set?, cursor?, limit?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/agents/{agent_id}/scenarios` |
| `write_scenario_set(workspace_id, agent_id, name, scenario_ids, description?)` | `POST /api/v1/mcp/workspaces/{workspace_id}/agents/{agent_id}/scenario-sets` |
| `run_scenarios(workspace_id, agent_id, set? \| scenario_ids? \| all?, repeats?, version?)` | `POST /api/v1/mcp/workspaces/{workspace_id}/agents/{agent_id}/test-runs` |
| `get_test_runs(workspace_id, agent_id, run_id?, version?, cursor?, limit?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/agents/{agent_id}/test-runs` |
| `read_calls(workspace_id, query?, agent_id?, result?, category?, period?, issue_id?, version?, cursor?, limit?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/calls/read` |
| `get_usage(workspace_id, agent_id?, period?, month?, cursor?, limit?, agency?, agency_period?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/usage` |
| `list_people(workspace_id)` | `GET /api/v1/mcp/workspaces/{workspace_id}/people` |
| `invite_people(workspace_id, emails, role?, all_workspaces?, workspace_ids?, can_approve?)` | `POST /api/v1/mcp/workspaces/{workspace_id}/people/invites` |
| `update_person(workspace_id, person_id, role?, all_workspaces?, workspace_ids?, can_approve?)` | `PATCH /api/v1/mcp/workspaces/{workspace_id}/people/{person_id}` |
| `remove_person(workspace_id, person_id)` | `DELETE /api/v1/mcp/workspaces/{workspace_id}/people/{person_id}` |
| `prepare_workspace_deletion(workspace_id)` | `GET /api/v1/mcp/workspaces/{workspace_id}/deletion` |
| `list_destinations(workspace_id, connection_id?, cursor?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/destinations` |
| `send_test_message(workspace_id, connection_id, channel_id)` | `POST /api/v1/mcp/workspaces/{workspace_id}/destinations/test` |
| `list_alerts(workspace_id, alert_id?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/alerts` |
| `write_alert(workspace_id, alert_id?, when?, spike_*?, how_often?, severities?, agent_ids?, kinds?, issue_ids?, where?, enabled?, delete?, save?, approved?, reason?)` | `POST /api/v1/mcp/workspaces/{workspace_id}/alerts` |
| `mute_issue(workspace_id, issue_id, duration, approved?, reason?)` | `POST /api/v1/mcp/workspaces/{workspace_id}/issues/{issue_id}/mute` |
| `raise_clarifications(workspace_id, agent_id, questions)` | `POST /api/v1/mcp/workspaces/{workspace_id}/agents/{agent_id}/clarifications` |
| `list_clarifications(workspace_id, agent_id?, state?, cursor?, limit?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/clarifications` |
| `answer_clarifications(workspace_id, answers)` | `POST /api/v1/mcp/workspaces/{workspace_id}/clarifications/answers` |
| `get_issue(workspace_id, issue_id, since_version?)` | `GET /api/v1/mcp/workspaces/{workspace_id}/issues/{issue_id}` |
| `archive_issue(workspace_id, issue_id, reason, duration?)` | `POST /api/v1/mcp/workspaces/{workspace_id}/issues/{issue_id}/archive` |
| `unarchive_issue(workspace_id, issue_id, reason?)` | `POST /api/v1/mcp/workspaces/{workspace_id}/issues/{issue_id}/unarchive` |
| `mark_issue_fixed(workspace_id, issue_id, version, note?)` | `POST /api/v1/mcp/workspaces/{workspace_id}/issues/{issue_id}/fixed` |

## What not to do

- Database or ownership logic in `mcp_server/`.
- Calling backend internals from the MCP process instead of `/mcp` routes.
- Service-to-service secrets for user-scoped calls.
- A route without the workspace in its path, or deciding access anywhere but
  `crud/workspace.py`.
- Raw backend payloads instead of the answer shape.
- Skipping backend tests because the adapter has tests.
