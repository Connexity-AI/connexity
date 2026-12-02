"""Sending alerts to Slack from the scheduled run (plans/2026-12-02-alert-sending.md).

Each minute: match the live events not yet matched to the alerts that take them (one
notification per event per channel), turn bursts into one message, then send what is
due, one Slack thread per issue per channel. Never inside a request that stores a call.
"""

import logging
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import exists, func
from sqlmodel import Session, col, select

from app.crud import slack as crud_slack
from app.crud.check import counted_finding
from app.crud.issue_page import latest_agent_version
from app.models.agent import Agent
from app.models.alert import (
    LIVE_HOURS,
    Alert,
    AlertDestination,
    Destination,
    IssueEvent,
    IssueEventKind,
    IssueThread,
    Notification,
    NotificationKind,
    NotificationState,
)
from app.models.check import CheckRelease, Finding, Issue
from app.models.company import Company
from app.models.enums import IssueState
from app.models.slack import SlackConnection, SlackConnectionState
from app.services import slack
from app.services.alerts import (
    AlertSpec,
    alerts_for_event,
    can_alert_about,
    facts,
    filters_match,
    issue_counts,
    severities,
)
from app.services.assistant_connection import site_url
from app.services.issue_list import issue_title

logger = logging.getLogger(__name__)

SEND_SECONDS = 15.0
BURST_WINDOW = timedelta(minutes=10)
# An alert's events in one window that send at once; later ones join the burst.
BURST_FIRST = 5
RETRY_AFTER = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=15),
    timedelta(minutes=60),
)
# Two Spiking alerts with different lines on one channel: one message a day.
SPIKE_ONCE_PER = timedelta(hours=24)
EVENT_WORD = {
    "new": "New",
    "reopened": "Reopened",
    "spiking": "Spiking",
    "fixed": "Fixed",
}
STATE_WORD = {
    IssueState.OPEN: "Open",
    IssueState.REOPENED: "Reopened",
    IssueState.RESOLVED: "Fixed",
    IssueState.ARCHIVED: "Archived",
}


@dataclass
class SendRun:
    matched: int = 0
    sent: int = 0
    failed: int = 0
    dropped: int = 0


# --- Matching --------------------------------------------------------------------


def _alerts_of(n: Notification) -> list[uuid.UUID]:
    return [uuid.UUID(a) for a in n.alert_ids]


def _bursting(session: Session, alert_id: uuid.UUID, now: datetime) -> datetime | None:
    """When an alert already has five events in its last 10 minutes, the end of that
    window: the next one is held until then."""
    since = now - BURST_WINDOW
    rows = session.exec(
        select(Notification.created_at, Notification.event_ids)
        .where(
            Notification.kind == NotificationKind.event,
            col(Notification.alert_ids).contains([str(alert_id)]),
            Notification.created_at >= since,
        )
        .order_by(col(Notification.created_at))
    ).all()
    # Events, not messages: one event to two channels is still one event.
    events = {e for _, ids in rows for e in ids}
    if len(events) < BURST_FIRST:
        return None
    return rows[0][0] + BURST_WINDOW


def _spiked_today(
    session: Session, destination_id: uuid.UUID, issue_id: uuid.UUID, now: datetime
) -> bool:
    return (
        session.exec(
            select(Notification.id).where(
                Notification.destination_id == destination_id,
                Notification.issue_id == issue_id,
                Notification.event_kind == IssueEventKind.spiking.value,
                Notification.state != NotificationState.dropped,
                Notification.created_at >= now - SPIKE_ONCE_PER,
            )
        ).first()
        is not None
    )


def match_events(session: Session, now: datetime) -> int:
    """One notification per live event per channel, naming every alert that took it.
    Fixed follows the issue's existing threads. Commits."""
    events = session.exec(
        select(IssueEvent)
        .where(
            col(IssueEvent.matched_at).is_(None),
            IssueEvent.created_at >= now - timedelta(hours=LIVE_HOURS),
        )
        .order_by(col(IssueEvent.created_at))
        .limit(500)
        # A second run at the same time skips the events this one is matching.
        .with_for_update(skip_locked=True)
    ).all()
    made = 0
    for event in events:
        event.matched_at = now
        session.add(event)
        if not event.live:
            continue
        by_place: dict[uuid.UUID, list[str]] = {}
        if event.kind is IssueEventKind.fixed:
            for thread in session.exec(
                select(IssueThread).where(IssueThread.issue_id == event.issue_id)
            ).all():
                by_place[thread.destination_id] = []
        else:
            for alert in alerts_for_event(session, event, now):
                for place in session.exec(
                    select(AlertDestination.destination_id).where(
                        AlertDestination.alert_id == alert.id
                    )
                ).all():
                    by_place.setdefault(place, []).append(str(alert.id))
        # Worked out before this event's own notifications are made.
        bursts = {
            a: _bursting(session, uuid.UUID(a), now)
            for a in {a for ids in by_place.values() for a in ids}
        }
        for destination_id, alert_ids in by_place.items():
            if event.kind is IssueEventKind.spiking and _spiked_today(
                session, destination_id, event.issue_id, now
            ):
                continue
            held = next(
                (bursts[a] for a in alert_ids if bursts.get(a) is not None), None
            )
            session.add(
                Notification(
                    company_id=event.company_id,
                    destination_id=destination_id,
                    issue_id=event.issue_id,
                    kind=NotificationKind.event,
                    event_kind=event.kind.value,
                    event_ids=[str(event.id)],
                    alert_ids=alert_ids,
                    state=NotificationState.held if held else NotificationState.waiting,
                    held_until=held,
                    created_at=now,
                    next_try_at=now,
                )
            )
            session.flush()
            made += 1
    session.commit()
    return made


def release_bursts(session: Session, now: datetime) -> int:
    """Held notifications whose 10 minutes ended become one message per alert and
    channel. Commits."""
    held = session.exec(
        select(Notification).where(
            Notification.state == NotificationState.held,
            col(Notification.held_until) <= now,
        )
    ).all()
    groups: dict[tuple[uuid.UUID, str], list[Notification]] = {}
    for n in held:
        key = (n.destination_id, n.alert_ids[0] if n.alert_ids else "")
        groups.setdefault(key, []).append(n)
    for (destination_id, alert_id), members in groups.items():
        burst = Notification(
            company_id=members[0].company_id,
            destination_id=destination_id,
            kind=NotificationKind.burst,
            event_ids=[e for m in members for e in m.event_ids],
            alert_ids=[alert_id] if alert_id else [],
            next_try_at=now,
            created_at=now,
        )
        session.add(burst)
        for m in members:
            m.state = NotificationState.dropped
            m.reason = "Sent in one message with the rest of a burst"
            session.add(m)
    session.commit()
    return len(groups)


# --- Words -----------------------------------------------------------------------


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def issue_link(issue: Issue) -> str:
    return f"{site_url()}/{issue.company_id}/issues/{issue.id}"


def card(session: Session, issue: Issue, event_kind: str, now: datetime) -> str:
    """The thread's first message: the issue as it is now. No call content."""
    level = severities(session, [issue.id])[issue.id]
    agent = session.get(Agent, issue.agent_id)
    company = session.get(Company, issue.company_id)
    calls, total, _ = issue_counts(session, issue, now - timedelta(hours=24), now)
    agent_version = latest_agent_version(session=session, agent_id=issue.agent_id)
    title = _escape(issue_title(issue.check_type, issue.key, issue.subject))
    state = STATE_WORD[issue.state]
    if issue.state is IssueState.RESOLVED and issue.resolved_version:
        state = f"Fixed in version {issue.resolved_version}"
    where = " · ".join(
        part
        for part in (
            agent.name if agent else None,
            f"version {agent_version}" if agent_version else None,
            company.name if company else None,
        )
        if part
    )
    dot = "🔴" if level == "critical" else "🟡"
    return (
        f"{dot} *{level.capitalize()} · {EVENT_WORD.get(event_kind, event_kind)}*\n"
        f"<{issue_link(issue)}|{title}>\n"
        f"{_escape(where)}\n"
        f"{calls} of {total} calls in the last 24 hours · now {state}"
    )


def reply(event: IssueEvent | None, event_kind: str, alerts: int) -> str:
    line = EVENT_WORD.get(event_kind, event_kind)
    reason = event.reason if event is not None else None
    text = f"{line}: {_escape(reason)}." if reason else f"{line}."
    if event_kind == IssueEventKind.fixed.value and reason:
        text = f"{_escape(reason)}."
    if alerts > 1:
        text += f" (for {alerts} alerts)"
    return text


def burst_text(session: Session, n: Notification) -> str:
    events = session.exec(
        select(IssueEvent).where(
            col(IssueEvent.id).in_([uuid.UUID(e) for e in n.event_ids])
        )
    ).all()
    counts: dict[str, int] = {}
    for e in events:
        counts[e.kind.value] = counts.get(e.kind.value, 0) + 1
    issue_ids = {e.issue_id for e in events}
    kinds = ", ".join(f"{c} {EVENT_WORD[k]}" for k, c in sorted(counts.items()))
    issues = session.exec(select(Issue).where(col(Issue.id).in_(issue_ids))).all()
    company_id = n.company_id
    link = f"{site_url()}/{company_id}/issues"
    text = (
        f"{len(events)} more events in 10 minutes: {kinds}, in {len(issue_ids)} "
        f"issue{'s' if len(issue_ids) != 1 else ''}. <{link}|See the issues>"
    )
    check_types = {i.check_type for i in issues}
    if check_types:
        first_seen = session.exec(
            select(CheckRelease.check_type, func.min(CheckRelease.first_seen_at))
            .where(col(CheckRelease.check_type).in_(check_types))
            .group_by(col(CheckRelease.check_type))
        ).all()
        recent = datetime.now(UTC) - timedelta(days=1)
        if first_seen and all(seen >= recent for _, seen in first_seen):
            text += (
                "\nThese come from a check added today: the agent did not get worse "
                "today, Connexity started looking."
            )
    return text


# --- Sending ---------------------------------------------------------------------


def _drop_reason(session: Session, n: Notification, now: datetime) -> str | None:
    """Why a waiting notification should not go out any more, if it should not."""
    company = session.get(Company, n.company_id)
    if company is None or company.deleted_at is not None:
        return "The workspace was deleted"
    if n.kind is NotificationKind.burst:
        return None
    issue = session.get(Issue, n.issue_id) if n.issue_id else None
    if issue is None:
        return "The issue is gone"
    if n.event_kind == IssueEventKind.fixed.value:
        return None
    if issue.state is IssueState.ARCHIVED:
        return "The issue was archived"
    if not can_alert_about(issue, session.get(Agent, issue.agent_id), now):
        return "The issue is muted" if issue.muted_at else "The agent was deleted"
    alerts = [session.get(Alert, a) for a in _alerts_of(n)]
    if not any(a is not None and a.enabled for a in alerts):
        return "Every alert that took it was turned off or deleted"
    events = session.exec(
        select(IssueEvent).where(
            col(IssueEvent.id).in_([uuid.UUID(e) for e in n.event_ids])
        )
    ).all()
    calls = [e.call_id for e in events if e.call_id is not None]
    if (
        calls
        and not session.exec(
            select(
                exists().where(
                    col(Finding.call_id).in_(calls),
                    Finding.issue_id == issue.id,
                    counted_finding(),
                )
            )
        ).one()
    ):
        return "Its finding was marked as a false positive"
    return None


def _fail(n: Notification, reason: str) -> None:
    n.state = NotificationState.failed
    n.reason = reason


def _retry(n: Notification, now: datetime, error: slack.SlackError) -> None:
    if error.problem is slack.SlackProblem.rate_limited:
        n.next_try_at = now + timedelta(seconds=error.retry_after or 60)
        n.reason = error.message
        return
    if n.tries > len(RETRY_AFTER):
        _fail(n, error.message)
        return
    n.next_try_at = now + RETRY_AFTER[n.tries - 1]
    n.reason = error.message


async def _send_one(session: Session, n: Notification, now: datetime) -> None:
    destination = session.get(Destination, n.destination_id)
    connection = (
        session.get(SlackConnection, destination.slack_connection_id)
        if destination
        else None
    )
    if destination is None or connection is None:
        _fail(n, "The channel is no longer an alert's destination")
        return
    if connection.state is not SlackConnectionState.connected:
        _fail(
            n,
            connection.state_reason
            or f"{connection.team_name} was disconnected from Connexity",
        )
        return
    token = crud_slack.token_of(connection)
    if token is None:
        _fail(n, slack.ACCESS_REMOVED)
        return
    n.tries += 1
    try:
        if n.kind is NotificationKind.burst:
            n.slack_ts = await slack.post_message(
                token, channel_id=destination.channel_id, text=burst_text(session, n)
            )
        else:
            await _send_event(session, n, destination, token, now)
    except slack.SlackError as error:
        if error.needs_reconnecting:
            crud_slack.mark_needs_reconnecting(
                session=session, connection=connection, reason=error.message
            )
            _fail(n, error.message)
            _fail_waiting_for(session, connection, error.message)
        elif error.problem in (
            slack.SlackProblem.not_in_channel,
            slack.SlackProblem.channel_archived,
        ):
            _fail(n, error.message)
        else:
            _retry(n, now, error)
        return
    n.state = NotificationState.sent
    n.sent_at = now
    n.reason = None


async def _send_event(
    session: Session,
    n: Notification,
    destination: Destination,
    token: str,
    now: datetime,
) -> None:
    issue = session.get(Issue, n.issue_id)
    assert issue is not None
    event_kind = n.event_kind or IssueEventKind.new.value
    event = session.get(IssueEvent, uuid.UUID(n.event_ids[0])) if n.event_ids else None
    thread = session.get(IssueThread, (destination.id, issue.id))
    text = card(session, issue, event_kind, now)
    if thread is None:
        if event_kind == IssueEventKind.fixed.value:
            return
        ts = await slack.post_message(
            token, channel_id=destination.channel_id, text=text
        )
        n.slack_ts = ts
        session.add(
            IssueThread(
                destination_id=destination.id,
                issue_id=issue.id,
                company_id=issue.company_id,
                root_ts=ts,
            )
        )
        if event is not None and event.reason and event_kind != "new":
            await slack.post_message(
                token,
                channel_id=destination.channel_id,
                text=reply(event, event_kind, len(n.alert_ids)),
                thread_ts=ts,
            )
        return
    n.slack_ts = await slack.post_message(
        token,
        channel_id=destination.channel_id,
        text=reply(event, event_kind, len(n.alert_ids)),
        thread_ts=thread.root_ts,
        broadcast=event_kind == IssueEventKind.reopened.value,
    )
    # The reply is out: a failed edit of the card must not send it again. The next
    # event edits the card.
    try:
        await slack.update_message(
            token, channel_id=destination.channel_id, ts=thread.root_ts, text=text
        )
    except slack.SlackError as error:
        logger.warning("Editing an issue's card failed: %s", error.problem.value)


def _fail_waiting_for(
    session: Session, connection: SlackConnection, reason: str
) -> None:
    rows = session.exec(
        select(Notification)
        .join(Destination, col(Destination.id) == Notification.destination_id)
        .where(
            Destination.slack_connection_id == connection.id,
            col(Notification.state).in_(
                [NotificationState.waiting, NotificationState.held]
            ),
        )
    ).all()
    for row in rows:
        _fail(row, reason)
        session.add(row)


async def send_due(session: Session, now: datetime, deadline: float) -> SendRun:
    """Send what is due, each notification once even when runs overlap."""
    run = SendRun()
    while time.monotonic() < deadline:
        n = session.exec(
            select(Notification)
            .where(
                Notification.state == NotificationState.waiting,
                Notification.next_try_at <= now,
            )
            .order_by(col(Notification.created_at))
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if n is None:
            break
        reason = _drop_reason(session, n, now)
        if reason is not None:
            n.state = NotificationState.dropped
            n.reason = reason
            run.dropped += 1
        else:
            await _send_one(session, n, now)
            if n.state is NotificationState.sent:
                run.sent += 1
            elif n.state is NotificationState.failed:
                run.failed += 1
            elif n.next_try_at <= now:
                # Not sent and not rescheduled: never loop on it in this run.
                n.next_try_at = now + RETRY_AFTER[0]
        session.add(n)
        session.commit()
    return run


async def run_alerts(session: Session, now: datetime | None = None) -> SendRun:
    """The scheduled run's alerts step: match, bursts, send, within 15 seconds."""
    now = now or datetime.now(UTC)
    deadline = time.monotonic() + SEND_SECONDS
    matched = match_events(session, now)
    release_bursts(session, now)
    run = await send_due(session, now, deadline)
    run.matched = matched
    return run


# --- Delivery, for the assistant ---------------------------------------------------


def cannot_deliver(session: Session, alert: Alert) -> str | None:
    """Why an alert cannot deliver now, or None. A channel whose Slack needs
    reconnecting, or whose last message since the alert last changed failed."""
    places = session.exec(
        select(Destination)
        .join(AlertDestination, col(AlertDestination.destination_id) == Destination.id)
        .where(AlertDestination.alert_id == alert.id)
    ).all()
    for place in places:
        connection = session.get(SlackConnection, place.slack_connection_id)
        if connection is None or connection.state is not SlackConnectionState.connected:
            why = (
                connection.state_reason
                if connection and connection.state_reason
                else "the Slack connection was disconnected"
            )
            return f"#{place.channel_name}: {why}"
        last = session.exec(
            select(Notification)
            .where(
                Notification.destination_id == place.id,
                col(Notification.state).in_(
                    [NotificationState.sent, NotificationState.failed]
                ),
                Notification.created_at >= alert.updated_at,
            )
            .order_by(col(Notification.created_at).desc())
            .limit(1)
        ).first()
        if last is not None and last.state is NotificationState.failed:
            return f"#{place.channel_name}: {last.reason}"
    return None


def test_card(session: Session, alert: Alert, sent_by: str, now: datetime) -> str:
    """A test of an alert: the card of its latest matching issue, or an example, marked
    as a test. Never threaded."""
    return test_card_for(
        session, alert.company_id, AlertSpec.of(alert, 0), sent_by, now
    )


def test_card_for(
    session: Session,
    company_id: uuid.UUID,
    spec: AlertSpec,
    sent_by: str,
    now: datetime,
) -> str:
    """A test of an alert's parts, saved or not: the card of the latest live event they
    take, or an example."""
    head = f"🧪 *Test from Connexity*, sent by {_escape(sent_by)}. Nothing is wrong.\n"
    events = session.exec(
        select(IssueEvent)
        .where(
            IssueEvent.company_id == company_id,
            col(IssueEvent.live).is_(True),
            IssueEvent.created_at >= now - timedelta(days=30),
        )
        .order_by(col(IssueEvent.created_at).desc())
        .limit(200)
    ).all()
    for event in events:
        if event.kind.value not in spec.events:
            continue
        issue = session.get(Issue, event.issue_id)
        if issue is None or not can_alert_about(
            issue, session.get(Agent, issue.agent_id), now
        ):
            continue
        [fact] = facts(session, [issue])
        if filters_match(spec, fact):
            return head + card(session, issue, event.kind.value, now)
    return head + (
        "🔴 *Critical · New*\nAn example issue\nAn agent · version 1 · this workspace\n"
        "3 of 41 calls in the last 24 hours · now Open"
    )


def burst_label(session: Session, notification: Notification) -> str | None:
    """A burst in words: "3 new issues on Car service booking" when its events share
    one event and one agent, else "9 issues on 2 agents"."""
    if notification.kind is not NotificationKind.burst:
        return None
    events = session.exec(
        select(IssueEvent).where(
            col(IssueEvent.id).in_([uuid.UUID(e) for e in notification.event_ids])
        )
    ).all()
    kinds = {e.kind.value for e in events}
    agents = {e.agent_id for e in events}
    n = len(events)
    if len(agents) == 1:
        agent = session.get(Agent, next(iter(agents)))
        name = agent.name if agent else "an agent"
        word = f"{EVENT_WORD[next(iter(kinds))].lower()} " if len(kinds) == 1 else ""
        return f"{n} {word}issue{'s' if n != 1 else ''} on {name}"
    return f"{n} issues on {len(agents)} agents"
