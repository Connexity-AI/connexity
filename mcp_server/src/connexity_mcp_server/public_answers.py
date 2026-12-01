"""What the MCP address answers to people and crawlers, who are not assistants
(plans/2026-12-01-mcp-address-docs.md). Assistants see nothing different: the status, the
headers they sign in from and the error code stay as they are."""

from __future__ import annotations

import json

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

ROBOTS_HEADER = "noindex, nofollow"
# Crawlers may read, or they would never see the header that keeps the address out of
# search.
ROBOTS_TXT = "User-agent: *\nDisallow:\n"


class NoIndexMiddleware:
    """Keep every answer out of search."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_noindex(message: Message) -> None:
            if message["type"] == "http.response.start":
                message.setdefault("headers", [])  # optional in ASGI
                MutableHeaders(scope=message)["X-Robots-Tag"] = ROBOTS_HEADER
            await send(message)

        await self.app(scope, receive, send_noindex)


class PointToDocs:
    """Say where the docs are in the body of the MCP endpoint's 401.

    Only a 401's body is held back to be rewritten; every other answer passes through as
    it is sent.
    """

    def __init__(self, app: ASGIApp, docs_url: str) -> None:
        self.app = app
        self.docs_url = docs_url

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        refusal: Message | None = None
        body = b""

        async def send_refusal(message: Message) -> None:
            nonlocal refusal, body
            if message["type"] == "http.response.start" and message["status"] == 401:
                refusal = {"headers": [], **message}
                return
            if refusal is None:
                await send(message)
                return
            body += message.get("body", b"")
            if message.get("more_body", False):
                return
            body = self._with_docs(body)
            MutableHeaders(scope=refusal)["Content-Length"] = str(len(body))
            await send(refusal)
            await send({"type": "http.response.body", "body": body})

        await self.app(scope, receive, send_refusal)

    def _with_docs(self, body: bytes) -> bytes:
        try:
            answer = json.loads(body)
        except ValueError:
            return body
        if not isinstance(answer, dict):
            return body
        said = str(answer.get("error_description") or "Authentication required")
        answer["error_description"] = (
            f"{said.rstrip('.')}. See {self.docs_url} for how to connect."
        )
        return json.dumps(answer).encode()
