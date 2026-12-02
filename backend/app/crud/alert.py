"""A workspace's alerts, their destinations, muted issues (plans/2026-12-02-alerts.md)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete
from sqlmodel import Session, col, select

from app.models.agent import Agent
from app.models.alert import (
    Alert,
    AlertDestination,
    Destination,
    IssueEvent,
    Notification,
    NotificationState,
)
from app.models.category import Category
from app.models.check import DecisionRecord, Issue
from app.models.enums import DecisionKind, IssueState
from app.models.slack import SlackConnection
from app.models.user import User

MUTE_FOR = {"day": timedelta(days=1), "week": timedelta(weeks=1)}


def list_alerts(*, session: Session, company_id: uuid.UUID) -> list[Alert]:
    return list(
        session.exec(
            select(Alert)
            .where(Alert.company_id == company_id)
            .order_by(col(Alert.created_at), col(Alert.id))
        ).all()
    )


def get_alert(
    *, session: Session, company_id: uuid.UUID, alert_id: uuid.UUID
) -> Alert | None:
    alert = session.get(Alert, alert_id)
    return alert if alert is not None and alert.company_id == company_id else None


def destinations_of(
    *, session: Session, alert_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[Destination]]:
    found: dict[uuid.UUID, list[Destination]] = {a: [] for a in alert_ids}
    if not alert_ids:
        return found
    rows = session.exec(
        select(AlertDestination.alert_id, Destination)
        .join(Destination, col(Destination.id) == AlertDestination.destination_id)
        .where(col(AlertDestination.alert_id).in_(alert_ids))
        .order_by(col(Destination.channel_name))
    ).all()
    for alert_id, destination in rows:
        found[alert_id].append(destination)
    return found


def destination(
    *,
    session: Session,
    company_id: uuid.UUID,
    connection_id: uuid.UUID,
    channel_id: str,
    channel_name: str,
) -> Destination:
    """The workspace's destination for this channel, made when missing; its name is
    kept up to date."""
    found = session.exec(
        select(Destination).where(
            Destination.company_id == company_id,
            Destination.slack_connection_id == connection_id,
            Destination.channel_id == channel_id,
        )
    ).first()
    if found is None:
        found = Destination(
            company_id=company_id,
            slack_connection_id=connection_id,
            channel_id=channel_id,
            channel_name=channel_name,
        )
    found.channel_name = channel_name
    session.add(found)
    session.flush()
    return found


def set_destinations(
    *, session: Session, alert: Alert, destination_ids: list[uuid.UUID]
) -> None:
    session.execute(
        delete(AlertDestination).where(col(AlertDestination.alert_id) == alert.id)
    )
    for destination_id in dict.fromkeys(destination_ids):
        session.add(
            AlertDestination(
                alert_id=alert.id,
                destination_id=destination_id,
                company_id=alert.company_id,
            )
        )


def alert_decision(
    *,
    alert: Alert,
    change: str,
    by: User,
    assistant_name: str | None,
    reason: str | None,
    detail: dict[str, Any],
) -> DecisionRecord:
    """An alert created, changed, turned on or off, or deleted: a decision record
    with who made it, about the workspace rather than one agent."""
    return DecisionRecord(
        company_id=alert.company_id,
        agent_id=None,
        kind=DecisionKind.ALERT,
        subject=str(alert.id),
        new_value=change,
        reason=reason,
        decided_by=by.id,
        decided_by_email=by.email,
        assistant_name=assistant_name,
        detail=detail,
    )


def live_events_since(
    *, session: Session, company_id: uuid.UUID, since: datetime
) -> list[IssueEvent]:
    return list(
        session.exec(
            select(IssueEvent)
            .where(
                IssueEvent.company_id == company_id,
                col(IssueEvent.live).is_(True),
                IssueEvent.created_at >= since,
            )
            .order_by(col(IssueEvent.created_at).desc())
        ).all()
    )


def mute_issue(
    *,
    session: Session,
    issue: Issue,
    duration: str,
    by: User,
    assistant_name: str | None,
    reason: str | None,
) -> Issue:
    """Mute for a day, a week or until unmuted, or unmute. A decision record either
    way."""
    now = datetime.now(UTC)
    old = "muted" if issue.muted_at is not None else "unmuted"
    if duration == "unmute":
        issue.muted_at = None
        issue.muted_until = None
        new = "unmuted"
    else:
        issue.muted_at = now
        issue.muted_until = now + MUTE_FOR[duration] if duration in MUTE_FOR else None
        new = "muted"
    session.add(issue)
    session.add(
        DecisionRecord(
            company_id=issue.company_id,
            agent_id=issue.agent_id,
            kind=DecisionKind.ISSUE_MUTED,
            subject=str(issue.id),
            old_value=old,
            new_value=new,
            reason=reason,
            decided_by=by.id,
            decided_by_email=by.email,
            assistant_name=assistant_name,
            detail={"duration": duration},
        )
    )
    session.commit()
    session.refresh(issue)
    return issue


def notifications_for_alert(
    *, session: Session, alert_id: uuid.UUID, limit: int = 20
) -> list[tuple[Notification, Destination]]:
    return list(
        session.exec(
            select(Notification, Destination)
            .join(Destination, col(Destination.id) == Notification.destination_id)
            .where(col(Notification.alert_ids).contains([str(alert_id)]))
            .order_by(col(Notification.created_at).desc())
            .limit(limit)
        ).all()
    )


def agent_names(*, session: Session, company_id: uuid.UUID) -> dict[str, str]:
    return {
        str(a.id): a.name
        for a in session.exec(select(Agent).where(Agent.company_id == company_id)).all()
    }


def live_agent_ids(*, session: Session, company_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        session.exec(
            select(Agent.id).where(
                Agent.company_id == company_id, col(Agent.deleted_at).is_(None)
            )
        ).all()
    )


def issues_by_id(
    *, session: Session, company_id: uuid.UUID, issue_ids: list[uuid.UUID]
) -> dict[uuid.UUID, Issue]:
    if not issue_ids:
        return {}
    return {
        i.id: i
        for i in session.exec(
            select(Issue).where(
                Issue.company_id == company_id, col(Issue.id).in_(issue_ids)
            )
        ).all()
    }


def connections_by_id(
    *, session: Session, connection_ids: set[uuid.UUID]
) -> dict[uuid.UUID, SlackConnection]:
    if not connection_ids:
        return {}
    return {
        c.id: c
        for c in session.exec(
            select(SlackConnection).where(col(SlackConnection.id).in_(connection_ids))
        ).all()
    }


def muted_issues(*, session: Session, company_id: uuid.UUID) -> list[Issue]:
    """Issues with a mute set; the caller checks it has not ended."""
    return list(
        session.exec(
            select(Issue).where(
                Issue.company_id == company_id, col(Issue.muted_at).is_not(None)
            )
        ).all()
    )


def known_kinds(*, session: Session, company_id: uuid.UUID) -> set[str]:
    """Category keys and check types an alert's kind filter may name."""
    kinds = set(session.exec(select(Category.key)).all())
    kinds |= set(
        session.exec(
            select(Issue.check_type).where(Issue.company_id == company_id).distinct()
        ).all()
    )
    return kinds


def sent_counts(
    *, session: Session, alert_ids: list[uuid.UUID], since: datetime
) -> dict[uuid.UUID, tuple[int, datetime | None]]:
    """For each alert, messages sent since ``since`` and when it last sent."""
    found: dict[uuid.UUID, tuple[int, datetime | None]] = {
        a: (0, None) for a in alert_ids
    }
    for alert_id in alert_ids:
        rows = session.exec(
            select(Notification.sent_at).where(
                col(Notification.alert_ids).contains([str(alert_id)]),
                Notification.state == NotificationState.sent,
            )
        ).all()
        times = [t for t in rows if t is not None]
        found[alert_id] = (
            sum(1 for t in times if t >= since),
            max(times) if times else None,
        )
    return found


def open_issues(*, session: Session, company_id: uuid.UUID) -> list[Issue]:
    """The workspace's issues that are open or reopened, of agents not deleted."""
    return list(
        session.exec(
            select(Issue)
            .join(Agent, col(Agent.id) == Issue.agent_id)
            .where(
                Issue.company_id == company_id,
                col(Issue.state).in_([IssueState.OPEN, IssueState.REOPENED]),
                col(Agent.deleted_at).is_(None),
            )
            .order_by(col(Issue.created_at).desc())
        ).all()
    )


def kind_names(*, session: Session) -> dict[str, str]:
    """A kind's name: a category's, or a check's title."""
    from app.services.checks.registry import CHECKS

    names = {c.type: c.title for c in CHECKS}
    names.update(dict(session.exec(select(Category.key, Category.name)).all()))
    return names
