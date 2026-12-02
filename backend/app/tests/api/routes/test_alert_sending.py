"""Sending alerts to Slack from the scheduled run (plans/2026-12-02-alert-sending.md).

Calls are invented and stored as live; Slack is answered by `respx`. The run's step is
called the way the every-minute run calls it.
"""

import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models import User
from app.models.alert import (
    IssueThread,
    Notification,
    NotificationKind,
    NotificationState,
)
from app.models.slack import SlackConnection, SlackConnectionState
from app.services.alert_sending import match_events, run_alerts, send_due
from app.services.alerts import record_spikes
from app.tests.api.routes.test_alerts import (  # noqa: F401
    API,
    FULL,
    GREETING,
    MISSING_ZIP,
    SLACK,
    _agent,
    _booking,
    _call,
    _connection,
    _create,
    _headers,
    _issues,
    _person,
    _settings,  # the autouse fixture that sets an encryption key
    _slack,  # the autouse fixture that sets up Slack
)


def _run(db: Session, now: datetime | None = None) -> Any:
    return asyncio.run(run_alerts(db, now=now))


def _posted(route: respx.Route) -> list[dict[str, Any]]:
    return [json.loads(c.request.content) for c in route.calls]


def _slack_mock() -> tuple[respx.Route, respx.Route]:
    counter = iter(range(1, 1000))
    post = respx.post(f"{SLACK}/chat.postMessage").mock(
        side_effect=lambda _r: httpx.Response(
            200, json={"ok": True, "ts": f"1700000000.{next(counter):06d}"}
        )
    )
    update = respx.post(f"{SLACK}/chat.update").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )
    return post, update


def _notifications(db: Session, user: User) -> list[Notification]:
    db.expire_all()
    return list(
        db.exec(
            select(Notification).where(Notification.company_id == user.company_id)
        ).all()
    )


@respx.mock
def test_two_alerts_on_one_channel_send_one_card_that_starts_a_thread(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    _create(client, user, connection)
    _create(client, user, connection, severities=["critical", "warning"])
    post, _ = _slack_mock()

    _call(db, agent, _booking(1, MISSING_ZIP))
    run = _run(db)

    assert (run.matched, run.sent) == (1, 1)
    [message] = _posted(post)
    assert message["channel"] == "C1"
    assert "· New*" in message["text"]
    assert f"/{user.company_id}/issues/" in message["text"]
    assert "Front desk" in message["text"]
    assert GREETING not in message["text"]
    [n] = _notifications(db, user)
    assert n.state is NotificationState.sent
    assert len(n.alert_ids) == 2
    thread = db.exec(select(IssueThread)).all()
    assert [t.root_ts for t in thread if t.company_id == user.company_id] == [
        n.slack_ts
    ]


@respx.mock
def test_later_events_reply_in_the_thread_and_edit_the_card(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    _create(client, user, connection, when=["new", "reopened"])
    post, update = _slack_mock()
    _call(db, agent, _booking(1, MISSING_ZIP), version=15)
    _run(db)
    (issue,) = _issues(client, user).json()["data"]["issues"]
    url = f"{API}/mcp/workspaces/{user.company_id}/issues/{issue['id']}"
    client.post(f"{url}/fixed", headers=_headers(user), json={"version": "16"})
    _call(db, agent, _booking(2, FULL), version=16)
    _call(db, agent, _booking(3, MISSING_ZIP), version=17)

    _run(db)

    root, *replies = _posted(post)
    assert all(r["thread_ts"] == _notifications(db, user)[0].slack_ts for r in replies)
    texts = [r["text"] for r in replies]
    assert any(t.startswith("Marked fixed in version 16") for t in texts)
    reopened = next(r for r in replies if r["text"].startswith("Reopened"))
    assert reopened["reply_broadcast"] is True
    assert update.called
    assert "now Reopened" in json.loads(update.calls.last.request.content)["text"]
    assert "thread_ts" not in root


@respx.mock
def test_an_issue_muted_after_matching_is_dropped_with_the_reason(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    _create(client, user, connection)
    post, _ = _slack_mock()
    _call(db, agent, _booking(1, MISSING_ZIP))
    now = datetime.now(UTC)
    assert match_events(db, now) == 1
    (issue,) = _issues(client, user).json()["data"]["issues"]
    client.post(
        f"{API}/mcp/workspaces/{user.company_id}/issues/{issue['id']}/mute",
        headers=_headers(user),
        json={"duration": "day", "approved": True},
    )

    run = asyncio.run(send_due(db, now, deadline=1e12))

    assert (run.sent, run.dropped) == (0, 1)
    assert not post.called
    [n] = _notifications(db, user)
    assert (n.state, n.reason) == (NotificationState.dropped, "The issue is muted")


@respx.mock
def test_a_burst_becomes_one_message_when_its_ten_minutes_end(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    connection = _connection(db, user)
    _create(client, user, connection)
    post, _ = _slack_mock()
    for n in range(7):
        _call(db, _agent(db, user, f"Agent {n}"), _booking(1, MISSING_ZIP))

    _run(db)
    assert len(_posted(post)) == 5
    held = [n for n in _notifications(db, user) if n.state is NotificationState.held]
    assert len(held) == 2

    _run(db, now=datetime.now(UTC) + timedelta(minutes=11))

    burst = _posted(post)[-1]
    assert burst["text"].startswith("2 more events in 10 minutes: 2 New, in 2 issues.")
    kinds = [n.kind for n in _notifications(db, user)]
    assert kinds.count(NotificationKind.burst) == 1


@respx.mock
def test_slack_not_answering_retries_and_removed_access_fails_and_is_told(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    alert_id = _create(client, user, connection)["data"]["alert"]["id"]
    route = respx.post(f"{SLACK}/chat.postMessage").mock(
        side_effect=httpx.ReadTimeout("slow")
    )
    _call(db, agent, _booking(1, MISSING_ZIP))

    _run(db)
    [n] = _notifications(db, user)
    assert n.state is NotificationState.waiting
    assert n.tries == 1
    assert n.next_try_at > datetime.now(UTC)

    route.mock(
        return_value=httpx.Response(200, json={"ok": False, "error": "token_revoked"})
    )
    _run(db, now=datetime.now(UTC) + timedelta(minutes=2))

    [n] = _notifications(db, user)
    assert n.state is NotificationState.failed
    assert n.reason == "Slack access was removed. Alerts can't be delivered."
    db.refresh(connection)
    assert connection.state is SlackConnectionState.needs_reconnecting
    listed = client.get(
        f"{API}/mcp/workspaces/{user.company_id}/alerts", headers=_headers(user)
    ).json()["data"]["alerts"]
    assert "Slack access was removed" in (listed[0]["cannot_deliver"] or "")
    assert listed[0]["sent"][0]["state"] == "failed"
    task = client.get(
        f"{API}/mcp/workspaces/{user.company_id}/next-task", headers=_headers(user)
    ).json()
    assert task["next_steps"][0].startswith(f"Alert {alert_id} cannot deliver")


@respx.mock
def test_an_empty_or_malformed_answer_is_retried(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    _create(client, user, connection)
    respx.post(f"{SLACK}/chat.postMessage").mock(
        side_effect=[
            httpx.Response(200, content=b""),
            httpx.Response(200, json={"ok": True}),
        ]
    )
    _call(db, agent, _booking(1, MISSING_ZIP))

    _run(db)
    _run(db, now=datetime.now(UTC) + timedelta(minutes=2))

    [n] = _notifications(db, user)
    assert (n.state, n.tries) == (NotificationState.waiting, 2)
    assert n.reason == "Slack didn't respond. Try again in a minute."


@respx.mock
def test_a_channel_connexity_is_not_in_fails_at_once(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    _create(client, user, connection)
    respx.post(f"{SLACK}/chat.postMessage").mock(
        return_value=httpx.Response(200, json={"ok": False, "error": "not_in_channel"})
    )
    _call(db, agent, _booking(1, MISSING_ZIP))

    _run(db)

    [n] = _notifications(db, user)
    assert n.state is NotificationState.failed
    assert n.reason == "Invite Connexity to this channel in Slack first."
    db.refresh(connection)
    assert connection.state is SlackConnectionState.connected


@respx.mock
def test_a_notification_is_sent_once(client: TestClient, db: Session) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    _create(client, user, connection)
    post, _ = _slack_mock()
    _call(db, agent, _booking(1, MISSING_ZIP))

    _run(db)
    again = asyncio.run(send_due(db, datetime.now(UTC), deadline=1e12))

    assert again.sent == 0
    assert len(_posted(post)) == 1


@respx.mock
def test_a_test_of_an_alert_goes_to_each_of_its_channels(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    connection = _connection(db, user)
    alert_id = _create(client, user, connection)["data"]["alert"]["id"]
    post, _ = _slack_mock()

    r = client.post(
        f"{API}/mcp/workspaces/{user.company_id}/destinations/test",
        headers=_headers(user),
        json={"alert_id": alert_id},
    )

    assert r.status_code == 200, r.text
    assert r.json()["data"]["channels"] == ["voice-alerts"]
    [message] = _posted(post)
    assert message["text"].startswith("🧪 *Test from Connexity*")
    assert (
        db.exec(
            select(IssueThread).where(IssueThread.company_id == user.company_id)
        ).all()
        == []
    )


def test_a_disconnected_slack_fails_with_its_reason(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    _create(client, user, connection)
    _call(db, agent, _booking(1, MISSING_ZIP))
    connection.state = SlackConnectionState.disconnected
    db.add(connection)
    db.commit()

    _run(db)

    [n] = _notifications(db, user)
    assert n.state is NotificationState.failed
    assert "disconnected" in (n.reason or "")
    assert uuid.UUID(n.alert_ids[0])
    assert isinstance(db.get(SlackConnection, connection.id), SlackConnection)


@respx.mock
def test_two_spiking_alerts_on_one_channel_send_once_that_day(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    for calls in (2, 3):
        _create(
            client,
            user,
            connection,
            when=["spiking"],
            spike_calls=calls,
            no_spike_share=True,
        )
    post, _ = _slack_mock()

    for n in range(3):
        _call(db, agent, _booking(n, MISSING_ZIP))
        record_spikes(db)
        _run(db)

    spiking = [
        n
        for n in _notifications(db, user)
        if n.event_kind == "spiking" and n.state is not NotificationState.dropped
    ]
    assert len(spiking) == 1
    assert len(_posted(post)) == 2  # the card, then the Spiking reply in its thread


@pytest.mark.parametrize(
    "answer",
    [
        httpx.ReadTimeout("slow"),
        httpx.Response(200, content=b""),
        httpx.Response(200, json=["not", "an", "object"]),
    ],
    ids=["timeout", "empty", "malformed"],
)
def test_a_failed_card_edit_does_not_send_the_reply_twice(
    client: TestClient, db: Session, answer: httpx.Response | Exception
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    _create(client, user, connection, when=["new", "spiking"], spike_calls=2)
    with respx.mock:
        post, update = _slack_mock()
        if isinstance(answer, Exception):
            update.mock(side_effect=answer)
        else:
            update.mock(return_value=answer)

        _call(db, agent, _booking(1, MISSING_ZIP))
        _run(db)
        _call(db, agent, _booking(2, MISSING_ZIP))
        record_spikes(db)
        _run(db)
        _run(db, now=datetime.now(UTC) + timedelta(minutes=2))

    replies = [m for m in _posted(post) if "thread_ts" in m]
    assert len(replies) == 1
    assert update.called
    sent = [n for n in _notifications(db, user) if n.state is NotificationState.sent]
    assert len(sent) == 2


@respx.mock
def test_an_alert_with_two_channels_bursts_after_five_events(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    connection = _connection(db, user)
    with respx.mock(assert_all_called=False) as slack:
        slack.get(f"{SLACK}/conversations.info").mock(
            side_effect=lambda r: httpx.Response(
                200,
                json={
                    "ok": True,
                    "channel": {
                        "id": r.url.params["channel"],
                        "name": r.url.params["channel"].lower(),
                        "is_private": False,
                    },
                },
            )
        )
        r = client.post(
            f"{API}/mcp/workspaces/{user.company_id}/alerts",
            headers=_headers(user),
            json={
                "when": ["new"],
                "where": [
                    {"connection_id": str(connection.id), "channel_id": "CA"},
                    {"connection_id": str(connection.id), "channel_id": "CB"},
                ],
            },
        )
    assert r.status_code == 200, r.text
    post, _ = _slack_mock()
    for n in range(5):
        _call(db, _agent(db, user, f"Agent {n}"), _booking(1, MISSING_ZIP))

    _run(db)

    assert len(_posted(post)) == 10
    assert not [
        n for n in _notifications(db, user) if n.state is NotificationState.held
    ]
