import base64
import hashlib
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import crud
from app.core import security
from app.core.config import settings
from app.models import User, UserCreate, WorkspaceMember
from app.tests.utils.utils import random_email, random_lower_string

REDIRECT_URI = "https://claude.ai/api/mcp/auth_callback"
RESOURCE = "https://mcp.example.com/mcp"
ISSUER = "https://backend.example.com"
SITE = "https://app.example.com"
CONNECTION = f"{settings.API_V1_STR}/assistant-connection"


@pytest.fixture(autouse=True)
def _addresses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "OAUTH_ISSUER_URL", ISSUER)
    monkeypatch.setattr(settings, "SITE_URL", SITE)


def _pkce_pair() -> tuple[str, str]:
    verifier = "test-code-verifier-with-enough-entropy"
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def _register_client(client: TestClient) -> str:
    response = client.post(
        "/oauth/register",
        json={
            "client_name": "Claude",
            "redirect_uris": [REDIRECT_URI],
            "grant_types": ["authorization_code", "refresh_token"],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["grant_types"] == ["authorization_code", "refresh_token"]
    assert body["token_endpoint_auth_method"] == "none"
    return body["client_id"]


def test_oauth_metadata_and_jwks(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "OAUTH_ISSUER_URL", "https://backend.example.com")

    metadata = client.get("/.well-known/oauth-authorization-server")
    assert metadata.status_code == 200
    body = metadata.json()
    assert body["issuer"] == "https://backend.example.com"
    assert body["registration_endpoint"] == "https://backend.example.com/oauth/register"
    assert body["grant_types_supported"] == ["authorization_code", "refresh_token"]
    assert body["token_endpoint_auth_methods_supported"] == ["none"]

    jwks = client.get("/.well-known/jwks.json")
    assert jwks.status_code == 200
    assert jwks.json()["keys"][0]["kty"] == "OKP"


def test_dcr_rejects_non_claude_redirect(client: TestClient) -> None:
    response = client.post(
        "/oauth/register",
        json={
            "client_name": "Bad client",
            "redirect_uris": ["https://attacker.example.com/callback"],
        },
    )

    assert response.status_code == 400


def test_dcr_accepts_claude_refresh_token_metadata(client: TestClient) -> None:
    response = client.post(
        "/oauth/register",
        json={
            "redirect_uris": [REDIRECT_URI],
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "scope": "mcp:access",
            "client_name": "Claude",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["client_name"] == "Claude"
    assert body["grant_types"] == ["authorization_code", "refresh_token"]


def _request(client_id: str, challenge: str) -> dict[str, str]:
    return {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": REDIRECT_URI,
        "scope": "mcp:access",
        "state": "the-state",
        "resource": RESOURCE,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }


def _fields(client: TestClient) -> dict[str, str]:
    return _request(_register_client(client), _pkce_pair()[1])


def _person(db: Session) -> User:
    return crud.create_user(
        session=db,
        user_create=UserCreate(email=random_email(), password=random_lower_string()),
    )


def _web(user: User) -> dict[str, str]:
    token, _ = security.create_session_token(
        user_id=user.id,
        company_id=user.company_id,
        session_version=user.session_version,
    )
    return {settings.AUTH_COOKIE: token}


def _allow(client: TestClient, user: User, fields: dict[str, str]) -> httpx.Response:
    return client.post(f"{CONNECTION}/allow", json=fields, cookies=_web(user))


def _answer(response: httpx.Response) -> dict[str, list[str]]:
    assert response.status_code == 200, response.text
    return parse_qs(urlparse(response.json()["return_to"]).query)


def _exchange(
    client: TestClient, client_id: str, code: str, verifier: str
) -> httpx.Response:
    return client.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT_URI,
            "client_id": client_id,
            "code_verifier": verifier,
        },
    )


# ── /oauth/authorize ──


def test_authorize_goes_to_the_web_app_with_the_whole_request(
    client: TestClient,
) -> None:
    fields = _fields(client)

    r = client.get(
        "/oauth/authorize", params=fields | {"prompt": "x"}, follow_redirects=False
    )

    assert r.status_code == 302
    location = urlparse(r.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == f"{SITE}/connect"
    assert {k: v[0] for k, v in parse_qs(location.query).items()} == fields


@pytest.mark.parametrize(
    "change",
    [
        {"client_id": "unknown"},
        {"redirect_uri": "https://evil.example.com/callback"},
        {"code_challenge": ""},
        {"code_challenge_method": "plain"},
        {"response_type": "token"},
    ],
    ids=["client", "callback", "pkce", "method", "type"],
)
def test_a_request_that_is_not_valid_goes_nowhere(
    client: TestClient, db: Session, change: dict[str, str]
) -> None:
    fields = _fields(client) | change

    asked = client.get("/oauth/authorize", params=fields, follow_redirects=False)
    read = client.get(CONNECTION, params=fields)
    allowed = _allow(client, _person(db), fields)
    cancelled = client.post(f"{CONNECTION}/cancel", json=fields)

    for response in (asked, read, allowed, cancelled):
        assert response.status_code == 400
        assert "location" not in response.headers
        assert "return_to" not in response.text


@pytest.mark.parametrize(
    "path",
    ["confirm", "signup", "signup/confirm", "switch", "allow", "cancel"],
)
def test_the_pages_the_backend_had_are_gone(client: TestClient, path: str) -> None:
    for method in ("GET", "POST"):
        assert client.request(method, f"/oauth/authorize/{path}").status_code == 404


# ── Reading, allowing and cancelling ──


@pytest.mark.parametrize(
    ("registered", "shown"),
    [
        ("Claude Code (connexity)", "Claude Code"),
        ("ChatGPT", "ChatGPT"),
        ("(connexity)", "(connexity)"),
        ("  ", "Your assistant"),
    ],
)
def test_the_page_is_told_which_assistant_asks(
    client: TestClient, registered: str, shown: str
) -> None:
    reg = client.post(
        "/oauth/register",
        json={"client_name": registered, "redirect_uris": [REDIRECT_URI]},
    )
    fields = _request(reg.json()["client_id"], _pkce_pair()[1])

    r = client.get(CONNECTION, params=fields)

    assert r.status_code == 200
    assert r.json() == {"assistant": shown}


def test_allowing_gives_the_assistant_a_code_for_the_persons_token(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    client_id = _register_client(client)
    verifier, challenge = _pkce_pair()

    allowed = _allow(client, user, _request(client_id, challenge))

    assert allowed.json()["return_to"].startswith(f"{REDIRECT_URI}?")
    answer = _answer(allowed)
    assert answer["state"] == ["the-state"]
    assert answer["iss"] == [ISSUER]

    token = _exchange(client, client_id, answer["code"][0], verifier)
    assert token.status_code == 200
    body = token.json()
    assert body["token_type"] == "Bearer"
    assert body["scope"] == "mcp:access"
    jwk_set = jwt.PyJWKSet.from_dict(client.get("/.well-known/jwks.json").json())
    payload = jwt.decode(
        body["access_token"],
        jwk_set.keys[0].key,
        algorithms=["EdDSA"],
        audience=RESOURCE,
        issuer=ISSUER,
    )
    assert payload["sub"] == str(user.id)
    assert payload["azp"] == client_id
    assert payload["scope"] == "mcp:access"

    refreshed = client.post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "client_id": client_id,
            "refresh_token": body["refresh_token"],
        },
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]
    assert refreshed.json()["refresh_token"] != body["refresh_token"]


def test_the_token_reaches_the_persons_workspaces(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "OAUTH_DEFAULT_RESOURCE_URL", RESOURCE)
    user = _person(db)
    client_id = _register_client(client)
    verifier, challenge = _pkce_pair()
    # The assistant names no resource: the default one is used.
    fields = {
        k: v for k, v in _request(client_id, challenge).items() if k != "resource"
    }

    code = _answer(_allow(client, user, fields))["code"][0]
    token = _exchange(client, client_id, code, verifier).json()["access_token"]
    listed = client.get(
        f"{settings.API_V1_STR}/mcp/workspaces",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert listed.status_code == 200, listed.text
    assert [w["id"] for w in listed.json()["data"]] == [str(user.company_id)]


def test_cancel_tells_the_assistant_access_was_denied(client: TestClient) -> None:
    cancelled = client.post(f"{CONNECTION}/cancel", json=_fields(client))

    assert cancelled.json()["return_to"].startswith(f"{REDIRECT_URI}?")
    assert _answer(cancelled) == {
        "error": ["access_denied"],
        "iss": [ISSUER],
        "state": ["the-state"],
    }


def test_allow_needs_a_session(client: TestClient) -> None:
    r = client.post(f"{CONNECTION}/allow", json=_fields(client))

    assert r.status_code == 401
    assert "return_to" not in r.text


def test_a_session_from_before_a_password_reset_cannot_allow(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    session = _web(user)
    user.session_version += 1
    db.add(user)
    db.commit()

    r = client.post(f"{CONNECTION}/allow", json=_fields(client), cookies=session)

    assert r.status_code == 401
    assert "return_to" not in r.text


def test_an_assistants_own_token_cannot_allow_another(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "OAUTH_DEFAULT_RESOURCE_URL", RESOURCE)
    client_id = _register_client(client)
    verifier, challenge = _pkce_pair()
    fields = _request(client_id, challenge)
    code = _answer(_allow(client, _person(db), fields))["code"][0]
    token = _exchange(client, client_id, code, verifier).json()["access_token"]

    r = client.post(
        f"{CONNECTION}/allow",
        json=fields,
        headers={"Authorization": f"Bearer {token}"},
    )

    assert r.status_code == 403


def test_an_admin_with_no_workspace_can_allow(client: TestClient, db: Session) -> None:
    user = _person(db)
    for member in db.exec(
        select(WorkspaceMember).where(WorkspaceMember.user_id == user.id)
    ).all():
        db.delete(member)
    db.commit()

    assert _answer(_allow(client, user, _fields(client)))["code"]
    # Put back, so no access row is left without its workspace's agency.
    db.add(WorkspaceMember(user_id=user.id, company_id=user.company_id))
    db.commit()


def test_token_rejects_non_ascii_code_verifier(client: TestClient, db: Session) -> None:
    client_id = _register_client(client)
    _, challenge = _pkce_pair()
    code = _answer(_allow(client, _person(db), _request(client_id, challenge)))["code"]

    token = _exchange(client, client_id, code[0], "verifier-with-accent-é")

    assert token.status_code == 400
    assert token.json()["detail"] == "Invalid code_verifier"


def _connect_like(
    client: TestClient, db: Session, *, registered: str, used: str
) -> httpx.Response:
    reg = client.post(
        "/oauth/register",
        json={
            "client_name": "Claude Code",
            "redirect_uris": [registered],
            "grant_types": ["authorization_code", "refresh_token"],
        },
    )
    assert reg.status_code == 200, reg.text
    fields = _request(reg.json()["client_id"], _pkce_pair()[1]) | {"redirect_uri": used}
    asked = client.get("/oauth/authorize", params=fields, follow_redirects=False)
    assert asked.status_code == 302
    return _allow(client, _person(db), fields)


def test_claude_code_connects_with_a_loopback_callback_on_a_new_port(
    client: TestClient, db: Session
) -> None:
    allowed = _connect_like(
        client,
        db,
        registered="http://localhost/callback",
        used="http://localhost:53122/callback",
    )

    location = urlparse(allowed.json()["return_to"])
    assert (location.hostname, location.port, location.path) == (
        "localhost",
        53122,
        "/callback",
    )
    assert _answer(allowed)["iss"] == [ISSUER]
    assert _answer(allowed)["code"]


def test_chatgpt_connects_with_its_stable_callback(
    client: TestClient, db: Session
) -> None:
    stable = "https://chatgpt.com/connector_platform_oauth_redirect"

    allowed = _connect_like(client, db, registered=stable, used=stable)

    assert allowed.json()["return_to"].startswith(f"{stable}?")
    assert _answer(allowed)["iss"] == [ISSUER]


def test_a_loopback_registration_cannot_send_codes_elsewhere(
    client: TestClient, db: Session
) -> None:
    reg = client.post(
        "/oauth/register",
        json={"client_name": "Local", "redirect_uris": ["http://localhost/callback"]},
    )
    fields = _request(reg.json()["client_id"], _pkce_pair()[1]) | {
        "redirect_uri": "http://evil.example.com/callback"
    }

    asked = client.get("/oauth/authorize", params=fields, follow_redirects=False)

    assert asked.status_code == 400
    assert _allow(client, _person(db), fields).status_code == 400


def test_metadata_advertises_issuer_identification(client: TestClient) -> None:
    body = client.get("/.well-known/oauth-authorization-server").json()

    assert body["authorization_response_iss_parameter_supported"] is True
