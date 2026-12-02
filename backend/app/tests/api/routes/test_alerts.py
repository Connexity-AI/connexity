"""Issue events and alerts through the API (plans/2026-12-02-alerts.md).

Calls are invented and stored the way the webhook (live) or a first scan (not live)
stores them; Slack is answered by `respx`. Nothing is sent to Slack in this change.
"""

import time
import uuid
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

from app import crud
from app.core.config import settings
from app.core.encryption import encrypt
from app.models import Agent, User
from app.models.alert import Alert, IssueEvent, IssueEventKind
from app.models.check import DecisionRecord
from app.models.enums import DecisionKind
from app.models.slack import SlackConnection, SlackConnectionWorkspace
from app.services.alerts import record_spikes
from app.services.checks.engine import check_call_safely
from app.services.mappings.retell import retell_call_to_trace
from app.tests.api.routes.test_mcp_issues import (  # noqa: F401
    API,
    DAY_MS,
    FULL,
    GREETING,
    _agent,
    _booking,
    _headers,
    _issues,
    _person,
    _settings,  # the autouse fixture that sets an encryption key
)
from app.tests.utils.retell_payloads import retell_call, speech

MISSING_ZIP = FULL | {"postalCode": ""}
SLACK = "https://slack.com/api"


@pytest.fixture(autouse=True)
def _slack(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "SLACK_CLIENT_ID", "111.222")
    monkeypatch.setattr(settings, "SLACK_CLIENT_SECRET", "slack-secret")
    monkeypatch.setattr(settings, "SITE_URL", "https://app.example.com")


def _call(
    db: Session,
    agent: Agent,
    *bookings: list[dict[str, Any]],
    days_ago: float = 0,
    live: bool = True,
    version: int | None = None,
) -> uuid.UUID:
    payload = retell_call(
        f"call_{uuid.uuid4().hex[:8]}",
        agent_id=agent.platform_agent_id or "",
        timeline=[speech("agent", GREETING, 0.5)] + [e for b in bookings for e in b],
        start_ms=int(time.time() * 1000 - days_ago * DAY_MS),
        **({"agent_version": version} if version is not None else {}),
    )
    stored = crud.store_trace(
        session=db,
        trace=retell_call_to_trace(payload),
        agent_id=agent.id,
        company_id=agent.company_id,
        integration_id=agent.integration_id,
        raw=payload,
        live=live,
    )
    db.commit()
    check_call_safely(session=db, call=stored.call)
    return stored.call.id


def _events(db: Session, agent: Agent) -> list[IssueEvent]:
    db.expire_all()
    return list(
        db.exec(
            select(IssueEvent)
            .where(IssueEvent.agent_id == agent.id)
            .order_by(col(IssueEvent.created_at))
        ).all()
    )


def _connection(db: Session, user: User) -> SlackConnection:
    workspace = crud.get_company(session=db, company_id=user.company_id)
    assert workspace is not None
    connection = SlackConnection(
        agency_id=workspace.agency_id,
        team_id=f"T{uuid.uuid4().hex[:8]}",
        team_name="Northwind Agency",
        encrypted_token=encrypt("xoxb-test"),
    )
    db.add(connection)
    db.flush()
    db.add(
        SlackConnectionWorkspace(
            connection_id=connection.id, company_id=user.company_id
        )
    )
    db.commit()
    return connection


def _alerts_url(user: User) -> str:
    return f"{API}/mcp/workspaces/{user.company_id}/alerts"


def _write(client: TestClient, user: User, **body: Any) -> httpx.Response:
    return client.post(_alerts_url(user), headers=_headers(user), json=body)


def _channel_info(name: str = "voice-alerts", **extra: Any) -> httpx.Response:
    return httpx.Response(
        200,
        json={"ok": True, "channel": {"id": "C1", "name": name, "is_private": False}}
        | extra,
    )


def _create(
    client: TestClient, user: User, connection: SlackConnection, **body: Any
) -> dict[str, Any]:
    with respx.mock:
        respx.get(f"{SLACK}/conversations.info").mock(return_value=_channel_info())
        r = _write(
            client,
            user,
            where=[{"connection_id": str(connection.id), "channel_id": "C1"}],
            **({"when": ["new", "reopened"]} | body),
        )
    assert r.status_code == 200, r.text
    return r.json()


# ── Issue events ──


def test_a_live_call_records_new_and_a_backfill_never_does(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    live_agent = _agent(db, user, "Front desk")
    old_agent = _agent(db, user, "Night line")

    _call(db, live_agent, _booking(1, MISSING_ZIP))
    _call(db, old_agent, _booking(1, MISSING_ZIP), live=False)
    _call(db, old_agent, _booking(2, MISSING_ZIP))

    [new] = _events(db, live_agent)
    assert (new.kind, new.live) == (IssueEventKind.new, True)
    assert new.call_id is not None
    # Found first by a backfill: New, not live, and not New again when found live.
    [backfilled] = _events(db, old_agent)
    assert (backfilled.kind, backfilled.live) == (IssueEventKind.new, False)


def test_an_old_or_retroactive_call_is_not_live(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")

    _call(db, agent, _booking(1, MISSING_ZIP), days_ago=2)

    [event] = _events(db, agent)
    assert event.live is False


def test_reopened_and_fixed_are_recorded(client: TestClient, db: Session) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    _call(db, agent, _booking(1, MISSING_ZIP), version=15)
    (issue,) = _issues(client, user).json()["data"]["issues"]
    url = f"{API}/mcp/workspaces/{user.company_id}/issues/{issue['id']}"
    assert (
        client.post(f"{url}/fixed", headers=_headers(user), json={"version": "16"})
    ).status_code == 200
    _call(db, agent, _booking(2, FULL), version=16)
    _call(db, agent, _booking(3, MISSING_ZIP), version=17)

    kinds = [(e.kind, e.live) for e in _events(db, agent)]
    assert kinds == [
        (IssueEventKind.new, True),
        (IssueEventKind.fixed, True),
        (IssueEventKind.reopened, True),
    ]
    reopened = _events(db, agent)[-1]
    assert reopened.reason == (
        "Came back on version 17, after the fix in version 16 went live"
    )


# ── Alerts ──


def test_creating_an_alert_needs_when_and_where(
    client: TestClient, db: Session
) -> None:
    user = _person(db)

    r = _write(client, user, when=["new"])

    assert r.status_code == 422
    assert r.json()["detail"]["error"] == "A new alert needs at least one channel."
    assert "`where`" in r.json()["detail"]["next_steps"][0]


def test_an_alert_is_created_recorded_and_shows_what_it_would_send(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    _call(db, agent, _booking(1, MISSING_ZIP))

    body = _create(client, user, connection, severities=["critical", "warning"])

    alert = body["data"]["alert"]
    assert alert["state"] == "on"
    assert alert["where"][0]["channel_name"] == "voice-alerts"
    assert alert["sentence"].startswith(
        "When a critical or warning issue is New or Reopened on any agent, tell "
        "#voice-alerts."
    )
    assert body["data"]["preview"]["issues"] == 1
    assert "one Slack thread per issue" in body["rules"][0]
    decision = db.exec(
        select(DecisionRecord).where(
            DecisionRecord.kind == DecisionKind.ALERT,
            DecisionRecord.subject == alert["id"],
        )
    ).one()
    assert decision.agent_id is None
    assert decision.new_value == "created"
    assert decision.decided_by == user.id

    listed = client.get(_alerts_url(user), headers=_headers(user)).json()
    [shown] = listed["data"]["alerts"]
    assert [w["event"] for w in shown["would_send"]] == ["new"]


def test_a_change_that_sends_less_needs_the_persons_yes(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    connection = _connection(db, user)
    alert_id = _create(client, user, connection)["data"]["alert"]["id"]

    broader = _write(
        client, user, alert_id=alert_id, when=["new", "reopened", "spiking"]
    )
    narrower = _write(client, user, alert_id=alert_id, when=["new"])
    off = _write(client, user, alert_id=alert_id, enabled=False)
    gone = _write(client, user, alert_id=alert_id, delete=True)

    assert broader.status_code == 200, broader.text
    assert narrower.status_code == off.status_code == gone.status_code == 409
    assert "removes an event" in narrower.json()["detail"]["error"]
    assert "turns the alert off" in off.json()["detail"]["error"]

    approved = _write(client, user, alert_id=alert_id, when=["new"], approved=True)
    assert approved.status_code == 200, approved.text
    assert approved.json()["data"]["alert"]["when"] == ["new"]
    deleted = _write(client, user, alert_id=alert_id, delete=True, approved=True)
    assert deleted.json()["data"]["deleted"] is True
    assert db.get(Alert, uuid.UUID(alert_id)) is None


def test_the_filters_choose_which_issues_an_alert_takes(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    front = _agent(db, user, "Front desk")
    night = _agent(db, user, "Night line")
    connection = _connection(db, user)
    _call(db, front, _booking(1, MISSING_ZIP))
    _call(db, night, _booking(1, MISSING_ZIP))
    issues = {
        i["agent_name"]: i["id"] for i in _issues(client, user).json()["data"]["issues"]
    }

    by_agent = _create(client, user, connection, agent_ids=[str(night.id)])
    everything = _create(client, user, connection)
    named = _create(
        client,
        user,
        connection,
        agent_ids=[str(night.id)],
        issue_ids=[issues["Front desk"]],
    )

    listed = {
        a["id"]: {w["issue_id"] for w in a["would_send"]}
        for a in client.get(_alerts_url(user), headers=_headers(user)).json()["data"][
            "alerts"
        ]
    }
    assert listed[by_agent["data"]["alert"]["id"]] == {issues["Night line"]}
    assert len(listed[everything["data"]["alert"]["id"]]) == 2
    # Named issues replace the other filters.
    assert listed[named["data"]["alert"]["id"]] == {issues["Front desk"]}


def test_unknown_choices_are_refused(client: TestClient, db: Session) -> None:
    user = _person(db)
    stranger = _agent(db, _person(db), "Elsewhere")

    r = _write(
        client,
        user,
        when=["new"],
        kinds=["not_a_kind"],
        agent_ids=[str(stranger.id)],
        save=False,
    )

    assert r.status_code == 422
    steps = " ".join(r.json()["detail"]["next_steps"])
    assert "not_a_kind" in steps and str(stranger.id) in steps


def test_a_channel_connexity_cannot_post_to_is_refused(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    connection = _connection(db, user)

    with respx.mock:
        respx.get(f"{SLACK}/conversations.info").mock(
            return_value=httpx.Response(
                200, json={"ok": False, "error": "channel_not_found"}
            )
        )
        r = _write(
            client,
            user,
            when=["new"],
            where=[{"connection_id": str(connection.id), "channel_id": "G9"}],
        )

    assert r.status_code == 409
    assert (
        r.json()["detail"]["error"]
        == "Invite Connexity to this channel in Slack first."
    )


def test_a_preview_without_saving(client: TestClient, db: Session) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    # Two calls a few hours apart cross a line of 2 in 24 hours; the first, days
    # earlier, made the issue New.
    for n, days_ago in enumerate((5, 1.2, 1)):
        _call(db, agent, _booking(n, MISSING_ZIP), live=False, days_ago=days_ago)

    r = _write(
        client,
        user,
        when=["new", "spiking"],
        spike_calls=2,
        no_spike_share=True,
        save=False,
    )

    assert r.status_code == 200, r.text
    preview = r.json()["data"]["preview"]
    assert r.json()["data"]["saved"] is False
    assert preview["issues"] == 1
    assert preview["by_event"] == {"new": 1, "spiking": 1}
    assert "An estimate" in preview["sentence"]
    assert db.exec(select(Alert).where(Alert.company_id == user.company_id)).all() == []


# ── Muting ──


def test_muting_needs_a_yes_and_silences_every_alert(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    _call(db, agent, _booking(1, MISSING_ZIP))
    (issue,) = _issues(client, user).json()["data"]["issues"]
    _create(client, user, connection)
    url = f"{API}/mcp/workspaces/{user.company_id}/issues/{issue['id']}/mute"

    refused = client.post(url, headers=_headers(user), json={"duration": "week"})
    muted = client.post(
        url, headers=_headers(user), json={"duration": "week", "approved": True}
    )
    listed = client.get(_alerts_url(user), headers=_headers(user)).json()["data"]

    assert refused.status_code == 409
    assert muted.status_code == 200, muted.text
    assert muted.json()["data"]["muted"] is True
    assert muted.json()["data"]["muted_until"] is not None
    assert listed["alerts"][0]["would_send"] == []
    assert [m["id"] for m in listed["muted_issues"]] == [issue["id"]]

    unmuted = client.post(url, headers=_headers(user), json={"duration": "unmute"})
    assert unmuted.status_code == 200
    assert unmuted.json()["data"]["muted"] is False


# ── Spiking ──


def test_spiking_fires_on_crossing_and_stays_quiet_while_above(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    alert_id = _create(
        client,
        user,
        connection,
        when=["spiking"],
        spike_calls=2,
        no_spike_share=True,
    )["data"]["alert"]["id"]

    _call(db, agent, _booking(1, MISSING_ZIP))
    assert record_spikes(db) == 0
    _call(db, agent, _booking(2, MISSING_ZIP))
    assert record_spikes(db) == 1
    _call(db, agent, _booking(3, MISSING_ZIP))
    assert record_spikes(db) == 0

    spiking = [e for e in _events(db, agent) if e.kind is IssueEventKind.spiking]
    assert [str(e.alert_id) for e in spiking] == [alert_id]
    assert spiking[0].reason and spiking[0].reason.startswith("2 of 2 calls")
    listed = client.get(_alerts_url(user), headers=_headers(user)).json()["data"]
    assert [w["event"] for w in listed["alerts"][0]["would_send"]] == ["spiking"]


@pytest.mark.parametrize(
    "answer",
    [
        httpx.ConnectTimeout("slow"),
        httpx.Response(200, content=b""),
        httpx.Response(200, json={"ok": True, "channel": "not an object"}),
        httpx.Response(200, json={"ok": True, "channel": {"id": "C1"}}),
    ],
    ids=["timeout", "empty", "malformed", "no-name"],
)
def test_slack_not_answering_about_a_channel_saves_nothing(
    client: TestClient, db: Session, answer: httpx.Response | Exception
) -> None:
    user = _person(db)
    connection = _connection(db, user)

    with respx.mock:
        route = respx.get(f"{SLACK}/conversations.info")
        if isinstance(answer, Exception):
            route.mock(side_effect=answer)
        else:
            route.mock(return_value=answer)
        r = _write(
            client,
            user,
            when=["new"],
            where=[{"connection_id": str(connection.id), "channel_id": "C1"}],
        )

    assert r.status_code == 502
    assert r.json()["detail"]["error"] == "Slack didn't respond. Try again in a minute."
    assert db.exec(select(Alert).where(Alert.company_id == user.company_id)).all() == []


def test_deleting_an_alert_keeps_the_spikes_it_recorded(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    connection = _connection(db, user)
    alert_id = _create(
        client, user, connection, when=["spiking"], spike_calls=2, no_spike_share=True
    )["data"]["alert"]["id"]
    _call(db, agent, _booking(1, MISSING_ZIP))
    _call(db, agent, _booking(2, MISSING_ZIP))
    assert record_spikes(db) == 1

    r = _write(client, user, alert_id=alert_id, delete=True, approved=True)

    assert r.status_code == 200, r.text
    spiking = [e for e in _events(db, agent) if e.kind is IssueEventKind.spiking]
    assert len(spiking) == 1
    assert spiking[0].alert_id is None
