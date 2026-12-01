"""What the MCP address answers to people and crawlers, and that assistants see nothing
different (plans/2026-12-01-mcp-address-docs.md)."""

import json
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.types import Message, Receive, Scope, Send

from connexity_mcp_server import app as app_module
from connexity_mcp_server.app import build_application
from connexity_mcp_server.auth import OidcTokenVerifier
from connexity_mcp_server.config import Settings
from connexity_mcp_server.public_answers import NoIndexMiddleware, PointToDocs
from mcp.server.auth.provider import AccessToken

NOINDEX = "noindex, nofollow"
CHALLENGE = (
    'Bearer error="invalid_token", error_description="Authentication required", '
    'resource_metadata="https://mcp.example.com/.well-known/oauth-protected-resource/mcp"'
)
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}


def _settings(**overrides: Any) -> Settings:
    return Settings(
        connexity_api_url="https://backend.example.com/api/v1",
        mcp_public_base_url="https://mcp.example.com",
        mcp_oauth_issuer_url="https://tenant.example.com",
        **overrides,
    )


@pytest.mark.parametrize("path", ["/", "/mcp", "/mcp/"])
@pytest.mark.parametrize("token", [None, "not-a-token"])
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_a_refusal_says_where_the_docs_are(
    path: str, token: str | None, method: str
) -> None:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with TestClient(build_application(_settings())) as client:
        response = client.request(method, path, headers=headers)

    assert response.status_code == 401
    assert response.json() == {
        "error": "invalid_token",
        "error_description": "Authentication required. See "
        "https://app.connexity.ai/mcp-docs for how to connect.",
    }
    # What an assistant signs in from is the same, byte for byte.
    assert response.headers["www-authenticate"] == CHALLENGE
    assert response.headers["content-type"] == "application/json"
    assert response.headers["content-length"] == str(len(response.content))
    assert response.headers["x-robots-tag"] == NOINDEX


def test_the_docs_address_can_be_another() -> None:
    settings = _settings(mcp_docs_url="https://connexity.example.com/mcp-docs")
    with TestClient(build_application(settings)) as client:
        response = client.get("/mcp")

    assert "https://connexity.example.com/mcp-docs" in response.json()["error_description"]


def test_crawlers_may_read_and_see_noindex() -> None:
    with TestClient(build_application(_settings())) as client:
        robots = client.get("/robots.txt")
        metadata = client.get("/.well-known/oauth-protected-resource/mcp")
        manifest = client.get("/manifest")
        missing = client.get("/healthz")

    assert robots.status_code == 200
    assert robots.headers["content-type"].startswith("text/plain")
    assert robots.text == "User-agent: *\nDisallow:\n"
    assert metadata.json() == {
        "resource": "https://mcp.example.com/mcp",
        "authorization_servers": ["https://tenant.example.com"],
        "scopes_supported": ["mcp:access"],
        "resource_name": "connexity-mcp",
    }
    for response in (robots, metadata, manifest, missing):
        assert response.status_code == 200
        assert response.headers["x-robots-tag"] == NOINDEX


def test_a_signed_in_assistant_is_answered_as_before(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def verified(_self: OidcTokenVerifier, token: str) -> AccessToken:
        return AccessToken(token=token, client_id="claude", scopes=["mcp:access"])

    monkeypatch.setattr(OidcTokenVerifier, "verify_token", verified)
    with TestClient(
        build_application(_settings()), base_url="https://mcp.example.com"
    ) as client:
        response = client.post(
            "/mcp",
            json=INITIALIZE,
            headers={
                "Authorization": "Bearer a-token",
                "Accept": "application/json, text/event-stream",
            },
        )

    assert response.status_code == 200, response.text
    assert response.json()["result"]["serverInfo"]["name"] == "connexity-mcp"
    assert response.headers["x-robots-tag"] == NOINDEX


@pytest.mark.parametrize("status", [400, 401])
def test_the_proxied_sign_in_keeps_its_own_body(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    class Backend:
        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "Backend":
            return self

        async def __aexit__(self, *_args: Any) -> None:
            return None

        async def aclose(self) -> None:
            return None

        async def request(self, *_args: Any, **_kwargs: Any) -> httpx.Response:
            return httpx.Response(status, json={"error_description": "its own"})

    monkeypatch.setattr(app_module.httpx, "AsyncClient", Backend)
    with TestClient(build_application(_settings())) as client:
        response = client.post("/oauth/token")

    assert response.status_code == status
    assert response.json() == {"error_description": "its own"}


# ── The layers themselves ──


async def _sent(app: Any, messages: list[Message]) -> list[tuple[int, Message]]:
    """What reaches the client, each with how many messages the app had sent by then."""
    made = 0

    async def inner(_scope: Scope, _receive: Receive, send: Send) -> None:
        nonlocal made
        for message in messages:
            made += 1
            await send(message)

    out: list[tuple[int, Message]] = []

    async def send(message: Message) -> None:
        out.append((made, message))

    async def receive() -> Message:
        return {"type": "http.request"}

    await app(inner)({"type": "http"}, receive, send)
    return out


def _start(status: int) -> Message:
    return {"type": "http.response.start", "status": status, "headers": []}


def _body(body: bytes, more: bool) -> Message:
    return {"type": "http.response.body", "body": body, "more_body": more}


@pytest.mark.asyncio
async def test_a_streamed_answer_is_never_held_back() -> None:
    stream = [_start(200), _body(b"one", True), _body(b"two", True), _body(b"", False)]

    out = await _sent(
        lambda inner: NoIndexMiddleware(PointToDocs(inner, docs_url="https://docs")),
        stream,
    )

    # Each message reached the client as the app sent it, before the next was made.
    assert [made for made, _ in out] == [1, 2, 3, 4]
    assert [m.get("body") for _, m in out[1:]] == [b"one", b"two", b""]


@pytest.mark.asyncio
async def test_a_refusal_in_parts_is_put_together() -> None:
    whole = json.dumps({"error": "invalid_token", "error_description": "No."}).encode()

    out = await _sent(
        lambda inner: PointToDocs(inner, docs_url="https://docs"),
        [_start(401), _body(whole[:9], True), _body(whole[9:], False)],
    )

    (_, start), (_, body) = out
    assert json.loads(body["body"]) == {
        "error": "invalid_token",
        "error_description": "No. See https://docs for how to connect.",
    }
    assert dict(start["headers"])[b"content-length"] == str(len(body["body"])).encode()


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [b"not json", b'["a list"]', b""])
async def test_a_refusal_that_is_not_json_is_left_alone(body: bytes) -> None:
    out = await _sent(
        lambda inner: PointToDocs(inner, docs_url="https://docs"),
        [_start(401), _body(body, False)],
    )

    assert out[1][1]["body"] == body
