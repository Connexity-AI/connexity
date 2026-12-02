"""An agency's Slack on the web: connect, choose workspaces, channels, a test, disconnect.

No request leaves the machine: every call to Slack is answered by `respx`.
Plan: `plans/2026-12-02-slack-connection.md`.
"""

import json
import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import respx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import crud
from app.core import encryption, security
from app.core.config import settings
from app.models import User, UserCreate
from app.models.agency import Agency, AgencyMember, AgencyRole
from app.models.company import Company
from app.models.slack import (
    SlackConnection,
    SlackConnectionState,
    SlackConnectionWorkspace,
    SlackConnectState,
)
from app.tests.utils.utils import random_email, random_lower_string

API = settings.API_V1_STR
SLACK = "https://slack.com/api"
SITE = "https://app.example.com"
TOKEN = "xoxb-test-token-1"


@pytest.fixture(autouse=True)
def _slack_set_up(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "SLACK_CLIENT_ID", "111.222")
    monkeypatch.setattr(settings, "SLACK_CLIENT_SECRET", "slack-secret")
    monkeypatch.setattr(settings, "OAUTH_ISSUER_URL", "https://backend.example.com")
    monkeypatch.setattr(settings, "SITE_URL", SITE)


@pytest.fixture(autouse=True)
def _encryption_key(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    """A real Fernet key: CI's ENCRYPTION_KEY is a placeholder."""
    monkeypatch.setattr(
        encryption.settings, "ENCRYPTION_KEY", Fernet.generate_key().decode()
    )
    encryption._fernet.cache_clear()
    yield
    encryption._fernet.cache_clear()


def _person(db: Session) -> User:
    return crud.create_user(
        session=db,
        user_create=UserCreate(email=random_email(), password=random_lower_string()),
    )


def _web(db: Session, user: User) -> dict[str, str]:
    db.refresh(user)
    token, _ = security.create_session_token(
        user_id=user.id,
        company_id=user.company_id,
        session_version=user.session_version,
    )
    return {settings.AUTH_COOKIE: token}


def _agency_of(db: Session, user: User) -> Agency:
    workspace = db.get(Company, user.company_id)
    assert workspace is not None
    agency = db.get(Agency, workspace.agency_id)
    assert agency is not None
    return agency


def _oauth_answer(team_id: str = "T1", team_name: str = "Northwind Agency") -> dict:
    return {
        "ok": True,
        "access_token": TOKEN,
        "token_type": "bot",
        "scope": "chat:write,chat:write.public,channels:read,groups:read",
        "bot_user_id": "U0BOT",
        "app_id": "A1",
        "team": {"id": team_id, "name": team_name},
        "enterprise": None,
    }


def _start(client: TestClient, db: Session, admin: User, **body: str) -> str:
    agency = _agency_of(db, admin)
    r = client.post(
        f"{API}/agencies/{agency.id}/slack/connect", json=body, cookies=_web(db, admin)
    )
    assert r.status_code == 200, r.text
    return parse_qs(urlsplit(r.json()["url"]).query)["state"][0]


def _callback(client: TestClient, **query: str) -> httpx.Response:
    return client.get(f"{API}/slack/callback", params=query, follow_redirects=False)


def _landed(response: httpx.Response) -> dict[str, str]:
    assert response.status_code == 302, response.text
    location = response.headers["location"]
    assert location.startswith(f"{SITE}/agency/?section=slack&")
    return {k: v[0] for k, v in parse_qs(urlsplit(location).query).items()}


def _connect(
    client: TestClient,
    db: Session,
    admin: User,
    team_id: str = "T1",
    team_name: str = "Northwind Agency",
) -> str:
    state = _start(client, db, admin)
    with respx.mock:
        respx.post(f"{SLACK}/oauth.v2.access").mock(
            return_value=httpx.Response(200, json=_oauth_answer(team_id, team_name))
        )
        landed = _landed(_callback(client, code="code-1", state=state))
    assert landed["slack"] == "connected"
    return landed["connection"]


def _section(client: TestClient, db: Session, admin: User) -> list[dict]:
    agency = _agency_of(db, admin)
    r = client.get(f"{API}/agencies/{agency.id}/slack", cookies=_web(db, admin))
    assert r.status_code == 200, r.text
    return r.json()["connections"]


def _path(db: Session, admin: User, connection_id: str, rest: str = "") -> str:
    return f"{API}/agencies/{_agency_of(db, admin).id}/slack/{connection_id}{rest}"


# ── Not set up ──


def test_without_the_settings_slack_is_shown_nowhere(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "SLACK_CLIENT_ID", None)
    admin = _person(db)
    agency = _agency_of(db, admin)
    cookies = _web(db, admin)

    detail = client.get(f"{API}/agencies/{agency.id}", cookies=cookies).json()
    read = client.get(f"{API}/agencies/{agency.id}/slack", cookies=cookies)
    start = client.post(
        f"{API}/agencies/{agency.id}/slack/connect", json={}, cookies=cookies
    )
    back = _callback(client, code="c", state="s")

    assert detail["slack"] is False
    assert (read.status_code, start.status_code, back.status_code) == (404, 404, 404)


# ── Connecting ──


def test_an_admin_gets_slacks_page_with_the_scopes_and_a_one_time_state(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    agency = _agency_of(db, admin)

    detail = client.get(f"{API}/agencies/{agency.id}", cookies=_web(db, admin)).json()
    r = client.post(
        f"{API}/agencies/{agency.id}/slack/connect", json={}, cookies=_web(db, admin)
    )

    assert detail["slack"] is True
    url = urlsplit(r.json()["url"])
    query = parse_qs(url.query)
    assert f"{url.scheme}://{url.netloc}{url.path}" == (
        "https://slack.com/oauth/v2/authorize"
    )
    assert query["client_id"] == ["111.222"]
    assert query["scope"] == ["chat:write,chat:write.public,channels:read,groups:read"]
    assert query["redirect_uri"] == [
        "https://backend.example.com/api/v1/slack/callback"
    ]
    assert "team" not in query
    stored = db.exec(
        select(SlackConnectState).where(SlackConnectState.agency_id == agency.id)
    ).all()
    assert len(stored) == 1
    assert stored[0].state_hash != query["state"][0]


def test_a_member_cannot_manage_slack(client: TestClient, db: Session) -> None:
    admin = _person(db)
    agency = _agency_of(db, admin)
    member = _person(db)
    db.add(AgencyMember(agency_id=agency.id, user_id=member.id, role=AgencyRole.member))
    db.commit()

    start = client.post(
        f"{API}/agencies/{agency.id}/slack/connect", json={}, cookies=_web(db, member)
    )
    read = client.get(f"{API}/agencies/{agency.id}/slack", cookies=_web(db, member))
    stranger = client.get(
        f"{API}/agencies/{agency.id}/slack", cookies=_web(db, _person(db))
    )

    assert (start.status_code, read.status_code) == (403, 403)
    assert stranger.status_code == 404


def test_coming_back_from_slack_stores_the_connection_with_its_token_encrypted(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    state = _start(client, db, admin)

    with respx.mock:
        exchange = respx.post(f"{SLACK}/oauth.v2.access").mock(
            return_value=httpx.Response(200, json=_oauth_answer())
        )
        landed = _landed(_callback(client, code="code-1", state=state))

    sent = parse_qs(exchange.calls.last.request.content.decode())
    assert sent["code"] == ["code-1"]
    assert sent["redirect_uri"] == ["https://backend.example.com/api/v1/slack/callback"]
    assert landed["slack"] == "connected"
    row = db.get(SlackConnection, uuid.UUID(landed["connection"]))
    assert row is not None
    db.refresh(row)
    assert row.team_id == "T1"
    assert row.bot_user_id == "U0BOT"
    assert row.encrypted_token and TOKEN not in row.encrypted_token
    assert row.state == SlackConnectionState.connected

    [shown] = _section(client, db, admin)
    assert shown["name"] == "Northwind Agency"
    assert shown["connected_by"] == admin.email
    assert shown["state"] == "connected"
    assert [w["allowed"] for w in shown["workspaces"]] == [False]


def test_a_state_works_once(client: TestClient, db: Session) -> None:
    admin = _person(db)
    state = _start(client, db, admin)
    with respx.mock:
        respx.post(f"{SLACK}/oauth.v2.access").mock(
            return_value=httpx.Response(200, json=_oauth_answer())
        )
        first = _landed(_callback(client, code="code-1", state=state))
        again = _landed(_callback(client, code="code-2", state=state))

    assert first["slack"] == "connected"
    assert again == {"section": "slack", "slack": "failed"}


def test_an_unknown_or_expired_state_stores_nothing(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    state = _start(client, db, admin)
    attempt = db.exec(
        select(SlackConnectState).where(
            SlackConnectState.user_id == admin.id,
        )
    ).one()
    attempt.created_at = datetime.now(UTC) - timedelta(minutes=11)
    db.add(attempt)
    db.commit()

    with respx.mock(assert_all_called=False) as slack:
        exchange = slack.post(f"{SLACK}/oauth.v2.access").mock(
            return_value=httpx.Response(200, json=_oauth_answer())
        )
        expired = _landed(_callback(client, code="c", state=state))
        unknown = _landed(_callback(client, code="c", state="made-up"))
        missing = _landed(_callback(client, code="c"))

    assert {expired["slack"], unknown["slack"], missing["slack"]} == {"failed"}
    assert not exchange.called
    assert _section(client, db, admin) == []


def test_cancelling_on_slacks_page_says_cancelled(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    state = _start(client, db, admin)

    landed = _landed(_callback(client, error="access_denied", state=state))

    assert landed["slack"] == "cancelled"
    assert _section(client, db, admin) == []


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(200, json={"ok": False, "error": "invalid_code"}),
        httpx.Response(200, content=b""),
        httpx.Response(200, content=b"<html>not json</html>"),
        httpx.Response(200, json=["not", "an", "object"]),
        httpx.Response(200, json={"ok": True, "access_token": TOKEN}),
        httpx.Response(200, json={**_oauth_answer(), "token_type": "user"}),
        httpx.Response(500, json={"ok": False}),
    ],
    ids=["refused", "empty", "not-json", "a-list", "no-team", "user-token", "5xx"],
)
def test_a_refused_empty_or_malformed_exchange_stores_nothing(
    client: TestClient, db: Session, answer: httpx.Response
) -> None:
    admin = _person(db)
    state = _start(client, db, admin)

    with respx.mock:
        respx.post(f"{SLACK}/oauth.v2.access").mock(return_value=answer)
        landed = _landed(_callback(client, code="c", state=state))

    assert landed["slack"] == "failed"
    assert _section(client, db, admin) == []


def test_a_timed_out_exchange_stores_nothing(client: TestClient, db: Session) -> None:
    admin = _person(db)
    state = _start(client, db, admin)

    with respx.mock:
        respx.post(f"{SLACK}/oauth.v2.access").mock(
            side_effect=httpx.ConnectTimeout("slow")
        )
        landed = _landed(_callback(client, code="c", state=state))

    assert landed["slack"] == "failed"
    assert _section(client, db, admin) == []


def test_a_person_no_longer_admin_when_slack_answers_stores_nothing(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    state = _start(client, db, admin)
    membership = crud.get_membership(
        session=db, user_id=admin.id, agency_id=_agency_of(db, admin).id
    )
    assert membership is not None
    membership.role = AgencyRole.member
    db.add(membership)
    db.commit()

    with respx.mock(assert_all_called=False):
        respx.post(f"{SLACK}/oauth.v2.access").mock(
            return_value=httpx.Response(200, json=_oauth_answer())
        )
        landed = _landed(_callback(client, code="c", state=state))

    assert landed["slack"] == "failed"
    assert (
        db.exec(
            select(SlackConnection).where(
                SlackConnection.agency_id == _agency_of(db, admin).id
            )
        ).first()
        is None
    )


def test_connecting_the_same_slack_again_updates_it_and_keeps_its_workspaces(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    first = _connect(client, db, admin)
    r = client.put(
        _path(db, admin, first, f"/workspaces/{admin.company_id}"),
        json={"allowed": True},
        cookies=_web(db, admin),
    )
    assert r.status_code == 200, r.text

    agency = _agency_of(db, admin)
    reconnect = client.post(
        f"{API}/agencies/{agency.id}/slack/connect",
        json={"connection_id": first},
        cookies=_web(db, admin),
    )
    assert parse_qs(urlsplit(reconnect.json()["url"]).query)["team"] == ["T1"]
    again = _connect(client, db, admin, team_name="Northwind Agency (renamed)")
    other = _connect(client, db, admin, team_id="T2", team_name="Acme Dental")

    assert again == first
    shown = _section(client, db, admin)
    assert [c["name"] for c in shown] == ["Northwind Agency (renamed)", "Acme Dental"]
    assert shown[0]["workspaces"][0]["allowed"] is True
    assert shown[1]["workspaces"][0]["allowed"] is False
    assert other != first


# ── Choosing workspaces ──


def test_an_admin_chooses_which_workspaces_may_use_a_slack(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    cookies = _web(db, admin)
    path = _path(db, admin, connection, f"/workspaces/{admin.company_id}")

    on = client.put(path, json={"allowed": True}, cookies=cookies)
    twice = client.put(path, json={"allowed": True}, cookies=cookies)
    later = client.post(f"{API}/workspaces/", json={"name": "Later"}, cookies=cookies)
    assert later.status_code == 200, later.text
    shown = _section(client, db, admin)[0]["workspaces"]
    off = client.put(path, json={"allowed": False}, cookies=cookies)

    assert on.status_code == twice.status_code == 200
    assert {w["name"]: w["allowed"] for w in shown}["Later"] is False
    assert sum(w["allowed"] for w in shown) == 1
    assert not any(w["allowed"] for w in off.json()["workspaces"])


def test_a_workspace_of_another_agency_cannot_be_given_a_slack(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    stranger = _person(db)

    r = client.put(
        _path(db, admin, connection, f"/workspaces/{stranger.company_id}"),
        json={"allowed": True},
        cookies=_web(db, admin),
    )

    assert r.status_code == 404
    assert (
        db.exec(
            select(SlackConnectionWorkspace).where(
                SlackConnectionWorkspace.company_id == stranger.company_id
            )
        ).first()
        is None
    )


def test_another_agencys_connection_is_not_found(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    other = _person(db)

    r = client.get(
        f"{API}/agencies/{_agency_of(db, other).id}/slack/{connection}/channels",
        cookies=_web(db, other),
    )

    assert r.status_code == 404


# ── Channels ──


def _channel(cid: str, name: str, *, private: bool = False, archived: bool = False):
    return {
        "id": cid,
        "name": name,
        "is_private": private,
        "is_archived": archived,
        "is_member": private,
    }


@respx.mock
def test_channels_are_sorted_follow_pages_and_leave_out_archived_ones(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    listing = respx.get(f"{SLACK}/conversations.list").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "ok": True,
                    "channels": [
                        _channel("C2", "voice-urgent"),
                        _channel("C9", "old", archived=True),
                        {"id": "C8"},
                    ],
                    "response_metadata": {"next_cursor": "page-2"},
                },
            ),
            httpx.Response(
                200,
                json={
                    "ok": True,
                    "channels": [
                        _channel("C1", "leadership", private=True),
                        _channel("C3", "voice-alerts"),
                    ],
                    "response_metadata": {"next_cursor": ""},
                },
            ),
        ]
    )

    r = client.get(_path(db, admin, connection, "/channels"), cookies=_web(db, admin))

    assert r.status_code == 200, r.text
    body = r.json()
    assert [(c["name"], c["private"]) for c in body["channels"]] == [
        ("leadership", True),
        ("voice-alerts", False),
        ("voice-urgent", False),
    ]
    assert body["more"] is False
    assert "invited" in body["note"]
    first, second = listing.calls
    assert first.request.headers["Authorization"] == f"Bearer {TOKEN}"
    assert first.request.url.params["types"] == "public_channel,private_channel"
    assert first.request.url.params["exclude_archived"] == "true"
    assert second.request.url.params["cursor"] == "page-2"


@respx.mock
def test_a_slack_with_no_channels_answers_an_empty_list(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    respx.get(f"{SLACK}/conversations.list").mock(
        return_value=httpx.Response(200, json={"ok": True, "channels": []})
    )

    r = client.get(_path(db, admin, connection, "/channels"), cookies=_web(db, admin))

    assert r.json()["channels"] == []
    assert r.json()["more"] is False


@respx.mock
def test_removed_access_makes_the_connection_need_reconnecting(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    respx.get(f"{SLACK}/conversations.list").mock(
        return_value=httpx.Response(
            200, json={"ok": False, "error": "account_inactive"}
        )
    )

    r = client.get(_path(db, admin, connection, "/channels"), cookies=_web(db, admin))

    assert r.status_code == 409
    assert r.json()["detail"] == "Slack access was removed. Alerts can't be delivered."
    [shown] = _section(client, db, admin)
    assert shown["state"] == "needs_reconnecting"
    assert (
        shown["state_reason"] == "Slack access was removed. Alerts can't be delivered."
    )

    with respx.mock:
        respx.post(f"{SLACK}/oauth.v2.access").mock(
            return_value=httpx.Response(200, json=_oauth_answer())
        )
        state = _start(client, db, admin)
        _landed(_callback(client, code="again", state=state))
    assert _section(client, db, admin)[0]["state"] == "connected"


@respx.mock
def test_timed_out_channels_answer_says_slack_did_not_respond(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    respx.get(f"{SLACK}/conversations.list").mock(side_effect=httpx.ReadTimeout("slow"))

    r = client.get(_path(db, admin, connection, "/channels"), cookies=_web(db, admin))

    assert r.status_code == 502
    assert r.json()["detail"] == "Slack didn't respond. Try again in a minute."


def test_starting_again_removes_the_admins_used_and_expired_attempts(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    _connect(client, db, admin)  # one attempt, used
    _start(client, db, admin)  # one attempt, open
    stale = SlackConnectState(
        state_hash=uuid.uuid4().hex,
        user_id=admin.id,
        agency_id=_agency_of(db, admin).id,
        created_at=datetime.now(UTC) - timedelta(minutes=11),
    )
    db.add(stale)
    db.commit()

    _start(client, db, admin)

    left = db.exec(
        select(SlackConnectState).where(SlackConnectState.user_id == admin.id)
    ).all()
    assert len(left) == 2
    assert all(a.used_at is None for a in left)


@respx.mock
def test_malformed_channels_answer_says_slack_did_not_respond(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    respx.get(f"{SLACK}/conversations.list").mock(
        return_value=httpx.Response(200, json={"ok": True, "channels": "nope"})
    )

    r = client.get(_path(db, admin, connection, "/channels"), cookies=_web(db, admin))

    assert r.status_code == 502
    assert r.json()["detail"] == "Slack didn't respond. Try again in a minute."
    assert _section(client, db, admin)[0]["state"] == "connected"


# ── The test message ──


@respx.mock
def test_a_test_message_is_marked_as_a_test_and_names_the_sender(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    admin.full_name = "Alex Morgan"
    db.add(admin)
    db.commit()
    connection = _connect(client, db, admin)
    post = respx.post(f"{SLACK}/chat.postMessage").mock(
        return_value=httpx.Response(
            200, json={"ok": True, "ts": "1.2", "channel": "C1"}
        )
    )

    r = client.post(
        _path(db, admin, connection, "/test"),
        json={"channel_id": "C1"},
        cookies=_web(db, admin),
    )

    assert r.status_code == 200, r.text
    assert r.json()["channel_id"] == "C1"
    sent = post.calls.last.request
    assert sent.headers["Authorization"] == f"Bearer {TOKEN}"
    body = json.loads(sent.content)
    assert body == {
        "channel": "C1",
        "text": "Test from Connexity, sent by Alex Morgan. This channel can now "
        "receive Connexity alerts. Nothing needs doing.",
    }


@pytest.mark.parametrize(
    ("answer", "status", "detail", "state"),
    [
        (
            httpx.Response(200, json={"ok": False, "error": "is_archived"}),
            409,
            "This channel was archived.",
            "connected",
        ),
        (
            httpx.Response(200, json={"ok": False, "error": "not_in_channel"}),
            409,
            "Invite Connexity to this channel in Slack first.",
            "connected",
        ),
        (
            httpx.Response(200, json={"ok": False, "error": "channel_not_found"}),
            409,
            "Invite Connexity to this channel in Slack first.",
            "connected",
        ),
        (
            httpx.Response(200, json={"ok": False, "error": "token_revoked"}),
            409,
            "Slack access was removed. Alerts can't be delivered.",
            "needs_reconnecting",
        ),
        (
            httpx.Response(200, json={"ok": False, "error": "missing_scope"}),
            409,
            "Connexity needs new permissions in Slack. Reconnect.",
            "needs_reconnecting",
        ),
        (
            httpx.Response(429, headers={"Retry-After": "30"}),
            429,
            "Slack asked us to wait 30 seconds. Try again then.",
            "connected",
        ),
        (
            httpx.Response(200, json={"ok": False, "error": "rate_limited"}),
            429,
            "Slack asked us to wait 60 seconds. Try again then.",
            "connected",
        ),
        (
            httpx.Response(200, content=b""),
            502,
            "Slack didn't respond. Try again in a minute.",
            "connected",
        ),
        (
            httpx.Response(200, json={"ok": False}),
            502,
            "Slack didn't respond. Try again in a minute.",
            "connected",
        ),
        (
            httpx.Response(503, text="down"),
            502,
            "Slack didn't respond. Try again in a minute.",
            "connected",
        ),
    ],
    ids=[
        "archived",
        "not-in-channel",
        "channel-not-found",
        "revoked",
        "missing-scope",
        "429",
        "rate-limited-code",
        "empty",
        "no-error-code",
        "5xx",
    ],
)
def test_slacks_errors_become_sentences_a_person_understands(
    client: TestClient,
    db: Session,
    answer: httpx.Response,
    status: int,
    detail: str,
    state: str,
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)

    with respx.mock:
        respx.post(f"{SLACK}/chat.postMessage").mock(return_value=answer)
        r = client.post(
            _path(db, admin, connection, "/test"),
            json={"channel_id": "C1"},
            cookies=_web(db, admin),
        )

    assert r.status_code == status
    assert r.json()["detail"] == detail
    if status == 429:
        assert r.headers["Retry-After"] in {"30", "60"}
    assert _section(client, db, admin)[0]["state"] == state


def test_a_timed_out_test_says_slack_did_not_respond(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)

    with respx.mock:
        respx.post(f"{SLACK}/chat.postMessage").mock(
            side_effect=httpx.ReadTimeout("slow")
        )
        r = client.post(
            _path(db, admin, connection, "/test"),
            json={"channel_id": "C1"},
            cookies=_web(db, admin),
        )

    assert r.status_code == 502
    assert r.json()["detail"] == "Slack didn't respond. Try again in a minute."


# ── Disconnecting ──


def test_disconnect_revokes_erases_the_token_and_clears_the_workspaces(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    cookies = _web(db, admin)
    client.put(
        _path(db, admin, connection, f"/workspaces/{admin.company_id}"),
        json={"allowed": True},
        cookies=cookies,
    )

    with respx.mock:
        revoke = respx.post(f"{SLACK}/auth.revoke").mock(
            return_value=httpx.Response(200, json={"ok": True, "revoked": True})
        )
        r = client.delete(_path(db, admin, connection), cookies=cookies)

    assert r.status_code == 204
    assert revoke.calls.last.request.headers["Authorization"] == f"Bearer {TOKEN}"
    row = db.get(SlackConnection, uuid.UUID(connection))
    assert row is not None
    db.refresh(row)
    assert row.state == SlackConnectionState.disconnected
    assert row.encrypted_token is None
    assert _section(client, db, admin) == []
    gone = client.get(_path(db, admin, connection, "/channels"), cookies=cookies)
    assert gone.status_code == 404

    again = _connect(client, db, admin)
    assert again == connection
    [shown] = _section(client, db, admin)
    assert not any(w["allowed"] for w in shown["workspaces"])


def test_disconnect_succeeds_when_slack_does_not_answer(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)

    with respx.mock:
        respx.post(f"{SLACK}/auth.revoke").mock(side_effect=httpx.ConnectTimeout("x"))
        r = client.delete(_path(db, admin, connection), cookies=_web(db, admin))

    assert r.status_code == 204
    assert _section(client, db, admin) == []


# ── Through MCP ──


def _assistant(db: Session, user: User) -> dict[str, str]:
    _, token = crud.create_personal_access_token(
        session=db, user_id=user.id, name="Claude Code"
    )
    return {"Authorization": f"Bearer {token}"}


def _member_of(db: Session, admin: User) -> User:
    """A Member of the admin's agency who reaches the admin's first workspace."""
    member = _person(db)
    agency = _agency_of(db, admin)
    db.add(
        AgencyMember(
            agency_id=agency.id,
            user_id=member.id,
            role=AgencyRole.member,
            all_workspaces=False,
        )
    )
    db.commit()
    crud.update_member(
        session=db,
        agency=agency,
        member=crud.get_membership(session=db, user_id=member.id, agency_id=agency.id),
        all_workspaces=False,
        workspace_ids=[admin.company_id],
    )
    return member


def _destinations(
    client: TestClient, db: Session, user: User, workspace_id: uuid.UUID, **query: str
) -> httpx.Response:
    return client.get(
        f"{API}/mcp/workspaces/{workspace_id}/destinations",
        params=query,
        headers=_assistant(db, user),
    )


def _allow(client: TestClient, db: Session, admin: User, connection: str) -> None:
    r = client.put(
        _path(db, admin, connection, f"/workspaces/{admin.company_id}"),
        json={"allowed": True},
        cookies=_web(db, admin),
    )
    assert r.status_code == 200, r.text


def test_mcp_without_slack_set_up_says_so(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin = _person(db)
    monkeypatch.setattr(settings, "SLACK_CLIENT_SECRET", "")

    r = _destinations(client, db, admin, admin.company_id)

    assert r.status_code == 404
    assert r.json()["detail"]["error"] == "Slack is not set up on this Connexity"


def test_mcp_with_no_slack_hands_an_admin_the_link(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    _connect(client, db, admin)  # connected, but this workspace is not switched on

    r = _destinations(client, db, admin, admin.company_id)

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["data"]["destinations"] == []
    assert body["data"]["you_are_admin"] is True
    assert body["data"]["connect_url"] == f"{SITE}/agency/?section=slack"
    assert f"{SITE}/agency/?section=slack" in body["next_steps"][0]
    assert "You cannot do it yourself" in body["next_steps"][0]
    assert any("call content" in rule for rule in body["rules"])
    assert body["guide"] == "connexity://guides/destinations"


def test_mcp_with_no_slack_names_the_admins_to_a_member(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    member = _member_of(db, admin)

    r = _destinations(client, db, member, admin.company_id)

    assert r.status_code == 200, r.text
    assert r.json()["data"]["you_are_admin"] is False
    assert admin.email in r.json()["next_steps"][0]


@respx.mock
def test_mcp_lists_the_workspaces_destinations_and_their_channels_by_page(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    _connect(client, db, admin, team_id="T2", team_name="Not given to it")
    _allow(client, db, admin, connection)
    member = _member_of(db, admin)
    listing = respx.get(f"{SLACK}/conversations.list").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "ok": True,
                    "channels": [_channel("C2", "voice-urgent"), _channel("C1", "a")],
                    "response_metadata": {"next_cursor": "page-2"},
                },
            ),
            httpx.Response(
                200,
                json={"ok": True, "channels": [_channel("C3", "zeta", private=True)]},
            ),
        ]
    )

    plain = _destinations(client, db, member, admin.company_id).json()
    first = _destinations(
        client, db, member, admin.company_id, connection_id=connection
    ).json()
    second = _destinations(
        client,
        db,
        member,
        admin.company_id,
        connection_id=connection,
        cursor=first["next_cursor"],
    ).json()

    assert [d["name"] for d in plain["data"]["destinations"]] == ["Northwind Agency"]
    assert plain["data"]["destinations"][0]["kind"] == "slack"
    assert plain["data"]["channels"] is None
    assert [c["name"] for c in first["data"]["channels"]] == ["a", "voice-urgent"]
    assert first["next_cursor"] == "page-2"
    assert [c["private"] for c in second["data"]["channels"]] == [True]
    assert second["next_cursor"] is None
    assert listing.calls[1].request.url.params["cursor"] == "page-2"


def test_mcp_cannot_reach_a_connection_not_given_to_the_workspace(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)

    listed = _destinations(
        client, db, admin, admin.company_id, connection_id=connection
    )
    sent = client.post(
        f"{API}/mcp/workspaces/{admin.company_id}/destinations/test",
        json={"connection_id": connection, "channel_id": "C1"},
        headers=_assistant(db, admin),
    )

    assert listed.status_code == sent.status_code == 404
    assert "list_destinations" in sent.json()["detail"]["next_steps"][0]


@respx.mock
def test_mcp_sends_a_test_naming_its_person(client: TestClient, db: Session) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    _allow(client, db, admin, connection)
    member = _member_of(db, admin)
    post = respx.post(f"{SLACK}/chat.postMessage").mock(
        return_value=httpx.Response(200, json={"ok": True, "ts": "1.2"})
    )

    r = client.post(
        f"{API}/mcp/workspaces/{admin.company_id}/destinations/test",
        json={"connection_id": connection, "channel_id": "C1"},
        headers=_assistant(db, member),
    )

    assert r.status_code == 200, r.text
    assert r.json()["data"]["sent_by"] == member.email
    assert member.email in json.loads(post.calls.last.request.content)["text"]


@respx.mock
def test_mcp_test_to_a_private_channel_says_to_invite_connexity(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    _allow(client, db, admin, connection)
    respx.post(f"{SLACK}/chat.postMessage").mock(
        return_value=httpx.Response(200, json={"ok": False, "error": "not_in_channel"})
    )

    r = client.post(
        f"{API}/mcp/workspaces/{admin.company_id}/destinations/test",
        json={"connection_id": connection, "channel_id": "G1"},
        headers=_assistant(db, admin),
    )

    assert r.status_code == 409
    detail = r.json()["detail"]
    assert detail["error"] == "Invite Connexity to this channel in Slack first."
    assert "/invite @Connexity" in detail["next_steps"][0]


@respx.mock
def test_mcp_shows_a_connection_that_needs_reconnecting(
    client: TestClient, db: Session
) -> None:
    admin = _person(db)
    connection = _connect(client, db, admin)
    _allow(client, db, admin, connection)
    respx.get(f"{SLACK}/conversations.list").mock(
        return_value=httpx.Response(200, json={"ok": False, "error": "invalid_auth"})
    )

    failed = _destinations(
        client, db, admin, admin.company_id, connection_id=connection
    )
    after = _destinations(client, db, admin, admin.company_id).json()

    assert failed.status_code == 409
    assert f"{SITE}/agency/?section=slack" in failed.json()["detail"]["next_steps"][0]
    [shown] = after["data"]["destinations"]
    assert shown["state"] == "needs_reconnecting"
    assert any("needs reconnecting" in step for step in after["next_steps"])
