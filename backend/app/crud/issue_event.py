"""Issue events: recorded whether or not any alert exists (plans/2026-12-02-alerts.md).

New when the issue is created, Reopened when Connexity reopens it, Fixed when it is
marked fixed, Spiking when one alert's line is crossed (`app/services/alerts.py`).
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlmodel import Session

from app.models.alert import LIVE_HOURS, IssueEvent, IssueEventKind
from app.models.call import Call
from app.models.check import Issue
from app.models.enums import TraceSource


def is_live(call: Call, *, retroactive: bool, now: datetime | None = None) -> bool:
    """Whether a finding on ``call`` can alert: not retroactive, on a production call
    that arrived live and ended in the last 24 hours. A first scan, a sync, a test call
    and a re-check of an old call never alert."""
    if retroactive or not call.arrived_live or call.source != TraceSource.PRODUCTION:
        return False
    if call.ended_at is None:
        return False
    now = now or datetime.now(UTC)
    ended = call.ended_at.replace(tzinfo=UTC)
    return ended >= now - timedelta(hours=LIVE_HOURS)


def record_event(
    *,
    session: Session,
    issue: Issue,
    kind: IssueEventKind,
    live: bool,
    call_id: uuid.UUID | None = None,
    alert_id: uuid.UUID | None = None,
    reason: str | None = None,
    detail: dict[str, Any] | None = None,
) -> IssueEvent:
    """Add the event to the session; the caller commits."""
    event = IssueEvent(
        company_id=issue.company_id,
        issue_id=issue.id,
        agent_id=issue.agent_id,
        kind=kind,
        live=live,
        call_id=call_id,
        alert_id=alert_id,
        reason=reason,
        detail=detail,
    )
    session.add(event)
    return event
