"""Settings › Alerts and the issue page's alerts, through the web API
(plans/2026-12-02-alerts-screens.md). Slack is answered by `respx`."""

import asyncio
import uuid
from typing import Any

import httpx
import respx
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.models import User
from app.services.alert_sending import run_alerts
from app.tests.api.routes.test_alerts import (  # noqa: F401
    API,
    MISSING_ZIP,
    SLACK,
    _agent,
    _booking,
    _call,
    _connection,
    _person,
    _settings,  # the autouse fixture that sets an encryption key
    _slack,  # the autouse fixture that sets up Slack
)


def _web(db: Session, user: User) -> dict[str, str]:
    db.refresh(user)
    token, _ = security.create_session_token(
        user_id=user.id,
        company_id=user.company_id,
        session_version=user.session_version,
    )
    return {settings.AUTH_COOKIE: token}


def _channel() -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "ok": True,
            "channel": {"id": "C1", "name": "voice-alerts", "is_private": False},
        },
    )


def _create(
    client: TestClient, db: Session, user: User, connection_id: uuid.UUID, **body: Any
) -> dict[str, Any]:
    with respx.mock(assert_all_called=False) as slack:
        slack.get(f"{SLACK}/conversations.info").mock(return_value=_channel())
        r = client.post(
            f"{API}/alerts",
            cookies=_web(db, user),
            json={
                "when": ["new"],
                "where": [{"connection_id": str(connection_id), "channel_id": "C1"}],
            }
            | body,
        )
    assert r.status_code == 200, r.text
    return r.json()


def test_the_list_says_when_this_workspace_has_no_slack(
    client: TestClient, db: Session
) -> None:
    user = _person(db)

    r = client.get(f"{API}/alerts", cookies=_web(db, user))

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["alerts"] == []
    assert body["slack"] == {"set_up": True, "connected": False, "is_admin": True}
    assert body["workspace_name"]


def test_anyone_creates_narrows_turns_off_and_deletes_on_the_web(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    _call(db, agent, _booking(1, MISSING_ZIP))

    created = _create(client, db, user, connection.id, when=["new", "reopened"])
    alert_id = created["id"]
    narrowed = client.put(
        f"{API}/alerts/{alert_id}", cookies=_web(db, user), json={"when": ["new"]}
    )
    off = client.put(
        f"{API}/alerts/{alert_id}", cookies=_web(db, user), json={"enabled": False}
    )
    listed = client.get(f"{API}/alerts", cookies=_web(db, user)).json()
    gone = client.delete(f"{API}/alerts/{alert_id}", cookies=_web(db, user))

    assert created["sentence"] == (
        "When any issue is New or Reopened on any agent, tell #voice-alerts."
    )
    assert created["where"][0]["channel_name"] == "voice-alerts"
    assert narrowed.status_code == 200, narrowed.text
    assert narrowed.json()["when"] == ["new"]
    assert off.json()["state"] == "off"
    assert listed["alerts"][0]["state"] == "off"
    assert listed["slack"]["connected"] is True
    assert gone.status_code == 204
    assert (
        client.get(f"{API}/alerts/{alert_id}", cookies=_web(db, user)).status_code
        == 404
    )


def test_the_preview_of_unsaved_parts(client: TestClient, db: Session) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    for n, days_ago in enumerate((3, 2)):
        _call(db, agent, _booking(n, MISSING_ZIP), live=False, days_ago=days_ago)

    r = client.post(
        f"{API}/alerts/preview", cookies=_web(db, user), json={"when": ["new"]}
    )

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["messages"] == 1
    assert body["summary"].startswith(
        "In the last 30 days this alert would have sent 1"
    )
    assert len(body["by_day"]) == 31
    assert sum(d["messages"] for d in body["by_day"]) == 1
    assert [i["messages"] for i in body["by_issue"]] == [1]
    assert body["critical_only"] in (0, 1)
    assert body["sentence"].endswith("tell a channel.")


def test_choices_and_channels(client: TestClient, db: Session) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    _connection(db, user)
    _call(db, agent, _booking(1, MISSING_ZIP))

    choices = client.get(f"{API}/alerts/choices", cookies=_web(db, user)).json()
    with respx.mock:
        respx.get(f"{SLACK}/conversations.list").mock(
            return_value=httpx.Response(
                200,
                json={
                    "ok": True,
                    "channels": [
                        {"id": "C1", "name": "voice-alerts", "is_private": False}
                    ],
                },
            )
        )
        channels = client.get(f"{API}/alerts/channels", cookies=_web(db, user)).json()

    assert [a["name"] for a in choices["agents"]] == ["Front desk"]
    assert any(k["id"] == "booking_details_missing" for k in choices["kinds"])
    assert len(choices["issues"]) == 1
    assert channels[0]["name"] == "Northwind Agency"
    assert channels[0]["channels"] == [
        {"id": "C1", "name": "voice-alerts", "private": False}
    ]


def test_another_workspaces_alert_is_not_found(client: TestClient, db: Session) -> None:
    user = _person(db)
    connection = _connection(db, user)
    alert_id = _create(client, db, user, connection.id)["id"]
    other = _person(db)

    r = client.get(f"{API}/alerts/{alert_id}", cookies=_web(db, other))

    assert r.status_code == 404


@respx.mock
def test_a_test_from_the_web(client: TestClient, db: Session) -> None:
    user = _person(db)
    connection = _connection(db, user)
    alert_id = _create(client, db, user, connection.id)["id"]
    post = respx.post(f"{SLACK}/chat.postMessage").mock(
        return_value=httpx.Response(200, json={"ok": True, "ts": "1.1"})
    )

    r = client.post(f"{API}/alerts/{alert_id}/test", cookies=_web(db, user))

    assert r.status_code == 200, r.text
    assert r.json() == {"channels": ["voice-alerts"]}
    assert post.called


def test_the_issue_page_shows_coverage_mute_and_what_was_sent(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    _create(client, db, user, connection.id)
    with respx.mock:
        respx.post(f"{SLACK}/chat.postMessage").mock(
            return_value=httpx.Response(200, json={"ok": True, "ts": "1.1"})
        )
        _call(db, agent, _booking(1, MISSING_ZIP))
        asyncio.run(run_alerts(db))
    groups = client.get(f"{API}/issues", cookies=_web(db, user)).json()["groups"]
    issue_id = groups[0]["issues"][0]["id"]

    page = client.get(f"{API}/issues/{issue_id}", cookies=_web(db, user)).json()
    muted = client.post(
        f"{API}/issues/{issue_id}/mute",
        cookies=_web(db, user),
        json={"duration": "week"},
    )
    unmuted = client.post(
        f"{API}/issues/{issue_id}/mute",
        cookies=_web(db, user),
        json={"duration": "unmute"},
    )

    assert [c["sentence"] for c in page["covered_by"]] == [
        page["covered_by"][0]["sentence"]
    ]
    assert page["covered_by"][0]["sentence"].endswith("tell #voice-alerts.")
    assert any(
        h["kind"] == "alert_sent" and h["what"] == "Alert sent to #voice-alerts: New"
        for h in page["history"]
    )
    assert muted.status_code == 200, muted.text
    assert muted.json()["muted"] is True
    assert muted.json()["history"][0]["what"] == "Muted for a week"
    assert unmuted.json()["muted"] is False
    assert unmuted.json()["history"][0]["what"] == "Unmuted"


def test_a_preview_never_calls_slack_for_a_channel_name(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    connection = _connection(db, user)

    with respx.mock(assert_all_called=False) as slack:
        info = slack.get(f"{SLACK}/conversations.info").mock(return_value=_channel())
        r = client.post(
            f"{API}/alerts/preview",
            cookies=_web(db, user),
            json={
                "when": ["new"],
                "where": [
                    {
                        "connection_id": str(connection.id),
                        "channel_id": "C9",
                        "channel_name": "voice-urgent",
                    }
                ],
            },
        )

    assert r.status_code == 200, r.text
    assert r.json()["sentence"].endswith("tell #voice-urgent.")
    assert not info.called


def test_the_sentence_is_worded_as_the_design_words_it(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    cases = [
        ({"when": ["new"], "severities": ["critical"]}, "When a Critical issue is New"),
        (
            {"when": ["new", "reopened", "spiking"]},
            "When any issue is New, Reopened or Spiking",
        ),
        (
            {"when": ["new"], "kinds": ["booking_details_missing", "slow_response"]},
            "When any issue of 2 kinds is New",
        ),
        (
            {"when": [], "agent_ids": [str(agent.id)]},
            "When any issue is … on Front desk",
        ),
    ]
    for body, start in cases:
        r = client.post(f"{API}/alerts/preview", cookies=_web(db, user), json=body)
        assert r.status_code == 200, r.text
        assert r.json()["sentence"].startswith(start), r.json()["sentence"]
    spiking = client.post(
        f"{API}/alerts/preview",
        cookies=_web(db, user),
        json={"when": ["spiking"], "how_often": "week"},
    ).json()["sentence"]
    assert spiking.endswith("tell a channel, at most once per issue per week.")


@respx.mock
def test_a_draft_can_be_tested(client: TestClient, db: Session) -> None:
    user = _person(db)
    connection = _connection(db, user)
    post = respx.post(f"{SLACK}/chat.postMessage").mock(
        return_value=httpx.Response(200, json={"ok": True, "ts": "1.1"})
    )

    r = client.post(
        f"{API}/alerts/test",
        cookies=_web(db, user),
        json={
            "when": ["new"],
            "where": [
                {
                    "connection_id": str(connection.id),
                    "channel_id": "C7",
                    "channel_name": "voice-test",
                }
            ],
        },
    )

    assert r.status_code == 200, r.text
    assert r.json() == {"channels": ["voice-test"]}
    assert post.called
