"""What the issue page says about alerts: which alerts take an issue, and what was
sent about it (plans/2026-12-02-alerts-screens.md)."""

from datetime import UTC, datetime

from sqlmodel import Session, col, select

from app.crud import alert as crud_alert
from app.models.alert import (
    Alert,
    Destination,
    Notification,
    NotificationKind,
    NotificationState,
)
from app.models.check import Issue
from app.services.alerts import AlertSpec, facts, filters_match


def alerts_covering(*, session: Session, issue: Issue) -> list[tuple[Alert, str]]:
    """The alerts that are on and whose Which takes this issue, with their sentences."""
    from app.services.alert_writing import describe

    alerts = [
        a
        for a in crud_alert.list_alerts(session=session, company_id=issue.company_id)
        if a.enabled
    ]
    if not alerts:
        return []
    [fact] = facts(session, [issue])
    where = crud_alert.destinations_of(
        session=session, alert_ids=[a.id for a in alerts]
    )
    return [
        (a, describe(session, issue.company_id, a, where[a.id]))
        for a in alerts
        if filters_match(AlertSpec.of(a, len(where[a.id])), fact)
    ]


def notifications_sent(
    *, session: Session, issue: Issue
) -> list[tuple[datetime, str, str]]:
    """(when, channel, event) for each message sent about this issue."""
    rows = session.exec(
        select(Notification, Destination)
        .join(Destination, col(Destination.id) == Notification.destination_id)
        .where(
            Notification.issue_id == issue.id,
            Notification.kind == NotificationKind.event,
            Notification.state == NotificationState.sent,
        )
    ).all()
    return [
        (
            (n.sent_at or n.created_at).astimezone(UTC),
            d.channel_name,
            n.event_kind or "new",
        )
        for n, d in rows
    ]
