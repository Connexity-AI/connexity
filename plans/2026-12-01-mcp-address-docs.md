# The MCP address points people to its docs and stays out of search

- **Owner:** Dmytro
- **Slice:** Roadmap 102.577.
- **Design:** no UI change.
- **MCP:** none needed. No tool changes, and the contract page (`/mcp-docs`) is only linked
  to. What changes is what the address answers to someone who is not connected.

## Goal

A person who opens the MCP address in a browser is told where the docs are, and search
engines leave the address out. Assistants connect and sign in exactly as before.

## What happens today (checked on mcp.connexity.ai, 2026-12-01)

- `/` and `/mcp` answer 401 with `{"error": "invalid_token", "error_description":
  "Authentication required"}`. Nothing says what the address is.
- `/robots.txt` is a 404 and no answer has a noindex header.
- `mcp.stripe.com` answers 401 with "Unauthorized. See https://docs.stripe.com/mcp for usage
  instructions." in the body, and `X-Robots-Tag: none`.

## Changes

**The 401 says where the docs are.** The body of a refused request to the MCP endpoint (`/`,
`/mcp`) becomes:

```json
{
  "error": "invalid_token",
  "error_description": "Authentication required. See https://app.connexity.ai/mcp-docs for how to connect."
}
```

- The status, the `WWW-Authenticate` header and the `error` code do not change by a byte.
  Assistants start signing in from those.
- It stays JSON, for a browser too, as Stripe's does.
- It is the same for a request with no token and one with a token that does not work.
- The link is `https://app.connexity.ai/mcp-docs`, the public contract page, which needs no
  sign-in. `MCP_DOCS_URL` changes it, for a Connexity run elsewhere. The hosted service
  needs no new setting.

**Out of search.** Every answer of the MCP server carries `X-Robots-Tag: noindex, nofollow`,
and `/robots.txt` answers 200 and allows reading, so that crawlers see the header.

**How it is built.** One plain ASGI layer around the MCP server adds the header, and
rewrites the body of the MCP endpoint's 401 only. Answers that stream pass through
untouched, never held back.

**Docs.** `mcp_server/README.md` (the setting, what an unauthenticated request gets),
`docs-internal/deployment.md` (the address is kept out of search), `.env.example`.

## Decisions

1. **`robots.txt` lets crawlers read, so they see noindex.** Decided, Dmytro 2026-12-01
   (chose "Let crawlers see noindex"). Blocking them would hide the header, and the bare
   address could still be listed.

From the roadmap row: the 401 links to `/mcp-docs` as Stripe's does; robots.txt and a
noindex header; clients connect exactly as before.

Proposed:

2. The link is in `error_description`; `error` and every header stay as they are. Stripe
   puts its link in `error`, which here is the OAuth error code clients may read.
3. The hosted address is the default and `MCP_DOCS_URL` overrides it, so no Cloud Run
   setting changes.
4. `nofollow` with `noindex`: the host has no page worth following from.

## Done when

On the MCP server (tests):

- `/`, `/mcp` and `/mcp/` without a token, and with one that does not work, answer 401 with
  the link, with a `Content-Length` that matches, and with the same `WWW-Authenticate` as
  today, byte for byte.
- `MCP_DOCS_URL` changes the link.
- A request that is signed in gets its answer unchanged, streamed as before, with the
  header added.
- A 401 or 400 from the proxied OAuth routes keeps its own body.
- The protected-resource metadata and the manifest are unchanged, and carry the header.
- `/robots.txt` is 200 plain text and disallows nothing.

After the deploy, for Dmytro: open `https://mcp.connexity.ai` in a browser; connect Claude
Code once with a setup prompt and once by signing in.

## Out of scope

- The docs page itself, and search for app.connexity.ai or connexity.ai.
- api.connexity.ai.
- `/healthz` on the hosted address, which answers a 404 page of Google's: Cloud Run keeps
  that path for itself.
- Any Cloud Run or DNS setting.

## Risks

- **Every MCP request passes through the new layer.** A mistake there breaks every
  assistant, so a test sends a signed-in request through it and checks a streamed answer is
  not buffered.
- **A client that compares the 401's text** would see a change. The MCP specification and
  the Python SDK read the header, not the body.

## Outcome

### Deviations from the plan

- **Two layers, not one:** the header goes on every answer of the server; the body is
  rewritten inside, around the MCP endpoint only, so the proxied OAuth routes never pass it.
- **An unhandled error (a 500 page of the framework's own) has no noindex header:** it is
  made outside the layers. Search engines do not list error answers.

### Check results

| What | How | Result |
|---|---|---|
| `/`, `/mcp`, `/mcp/`, with no token and with one that does not work, GET and POST: 401, the link, a matching `Content-Length`, the same `WWW-Authenticate` byte for byte | `test_public_answers.py` | Pass |
| `MCP_DOCS_URL` changes the link | the same | Pass |
| A signed-in `initialize` through the whole server is answered as before, with the header | the same | Pass |
| A streamed answer reaches the client part by part, never held back | the same | Pass |
| The proxied OAuth routes keep their own 400 and 401 bodies | the same | Pass |
| `/robots.txt`, the metadata, the manifest and the header on each | the same | Pass |
| The existing 401, metadata and OAuth tests, unchanged | `test_auth.py` | Pass |
| Every gate | `make check`, once, before the pull request | Pass |

### Review (`/code-review`)

One finding, fixed: an answer that starts without headers, which the server protocol
allows, would have failed in the layer.

### Not done

None. After the deploy, for Dmytro: open `https://mcp.connexity.ai` in a browser, and
connect Claude Code once with a setup prompt and once by signing in.
