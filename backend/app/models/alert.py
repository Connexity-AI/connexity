"""Issue events and alerts (plans/2026-12-02-alerts.md).

findings → issue events → alert → destination. An issue event is recorded whether or
not any alert exists. An alert is what a person defines, in four parts: When (events),
Which (issues), Where (destinations) and How often. Sending is the second pull request.
"""

import enum
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.models.columns import enum_type

# The Spiking defaults (Decided by Dmytro, 2026-12-01): at least 5 calls and 20% of the
# agent's calls in 24 hours.
SPIKE_CALLS = 5
SPIKE_SHARE = 20
SPIKE_HOURS = 24
# Only calls that ended this long ago or less can alert.
LIVE_HOURS = 24


def _now() -> datetime:
    return datetime.now(UTC)


class IssueEventKind(str, enum.Enum):
    new = "new"
    reopened = "reopened"
    spiking = "spiking"
    # Only a line in the issue's threads: no alert chooses it.
    fixed = "fixed"


# The events an alert may choose.
ALERT_EVENTS = (IssueEventKind.new, IssueEventKind.reopened, IssueEventKind.spiking)


class SpikeEvery(str, enum.Enum):
    """How often Spiking may send about one issue. New and Reopened always send."""

    hour = "hour"
    day = "day"
    week = "week"


class DestinationKind(str, enum.Enum):
    slack = "slack"


class IssueEvent(SQLModel, table=True):
    """Something that happened to an issue that a person may want to hear about."""

    __tablename__ = "issue_event"
    __table_args__ = (
        Index("ix_issue_event_company_created", "company_id", "created_at"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    company_id: uuid.UUID = Field(foreign_key="company.id")
    issue_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("issue.id", ondelete="CASCADE"), nullable=False, index=True
        )
    )
    agent_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("agent.id", ondelete="CASCADE"), nullable=False)
    )
    kind: IssueEventKind = Field(sa_type=enum_type(IssueEventKind))
    # Spiking only: the alert whose line was crossed. Kept, emptied, when the alert
    # is deleted: the issue still spiked.
    alert_id: uuid.UUID | None = Field(
        default=None,
        sa_column=Column(ForeignKey("alert.id", ondelete="SET NULL"), nullable=True),
    )
    # The call that caused it; empty for Fixed and Spiking.
    call_id: uuid.UUID | None = Field(
        default=None,
        sa_column=Column(ForeignKey("call.id", ondelete="SET NULL"), nullable=True),
    )
    # Only a live event can alert: a production call that arrived live and ended in
    # the last 24 hours, with a finding that is not retroactive.
    live: bool
    reason: str | None = Field(default=None, sa_column=Column("reason", Text))
    detail: dict[str, Any] | None = Field(
        default=None, sa_column=Column("detail", JSONB(none_as_null=True))
    )
    created_at: datetime = Field(
        default_factory=_now,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    # When the scheduled run matched it to alerts; empty until then. Each event is
    # matched once.
    matched_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )


class Alert(SQLModel, table=True):
    """When, Which, Where and How often. Belongs to a workspace; stored so that an
    agency can own one later (Decided by Dmytro, 2026-12-01)."""

    __tablename__ = "alert"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    company_id: uuid.UUID = Field(foreign_key="company.id", index=True)
    enabled: bool = Field(default=True)
    # When: some of `ALERT_EVENTS`.
    events: list[str] = Field(
        default_factory=list, sa_column=Column("events", JSONB, nullable=False)
    )
    spike_calls: int = Field(default=SPIKE_CALLS)
    # Empty: no share is needed.
    spike_share: int | None = Field(default=SPIKE_SHARE)
    spike_hours: int = Field(default=SPIKE_HOURS)
    spike_every: SpikeEvery = Field(
        default=SpikeEvery.day, sa_type=enum_type(SpikeEvery)
    )
    # Which: every filter that has choices must match, any choice within one. Empty is
    # no filter. Named issues replace the other three.
    severities: list[str] = Field(
        default_factory=list, sa_column=Column("severities", JSONB, nullable=False)
    )
    agent_ids: list[str] = Field(
        default_factory=list, sa_column=Column("agent_ids", JSONB, nullable=False)
    )
    # Category keys and check types.
    kinds: list[str] = Field(
        default_factory=list, sa_column=Column("kinds", JSONB, nullable=False)
    )
    issue_ids: list[str] = Field(
        default_factory=list, sa_column=Column("issue_ids", JSONB, nullable=False)
    )
    created_by_user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    created_via: str | None = Field(default=None, max_length=255)
    created_at: datetime = Field(
        default_factory=_now,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    updated_at: datetime = Field(
        default_factory=_now,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )


class Destination(SQLModel, table=True):
    """Where an alert sends: a Slack channel of a connection the workspace may use.
    Alerts share it, so two alerts on one channel are one destination."""

    __tablename__ = "destination"
    __table_args__ = (
        UniqueConstraint("company_id", "slack_connection_id", "channel_id"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    company_id: uuid.UUID = Field(foreign_key="company.id", index=True)
    kind: DestinationKind = Field(
        default=DestinationKind.slack, sa_type=enum_type(DestinationKind)
    )
    slack_connection_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("slack_connection.id", ondelete="CASCADE"), nullable=False
        )
    )
    channel_id: str = Field(max_length=32)
    channel_name: str = Field(max_length=255)
    created_at: datetime = Field(
        default_factory=_now,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )


class AlertDestination(SQLModel, table=True):
    __tablename__ = "alert_destination"

    alert_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("alert.id", ondelete="CASCADE"), primary_key=True, nullable=False
        )
    )
    destination_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("destination.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
            index=True,
        )
    )
    company_id: uuid.UUID = Field(foreign_key="company.id", index=True)


class AlertSpikeState(SQLModel, table=True):
    """Whether an issue is above one alert's Spiking line, so it fires on crossing
    and stays quiet until the issue drops below."""

    __tablename__ = "alert_spike_state"

    alert_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("alert.id", ondelete="CASCADE"), primary_key=True, nullable=False
        )
    )
    issue_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("issue.id", ondelete="CASCADE"), primary_key=True, nullable=False
        )
    )
    company_id: uuid.UUID = Field(foreign_key="company.id", index=True)
    above: bool = Field(
        default=False, sa_column_kwargs={"server_default": text("false")}
    )
    # The last Spiking event: How often counts from it.
    fired_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )


class NotificationKind(str, enum.Enum):
    # One event about one issue.
    event = "event"
    # Many events of one alert in 10 minutes, as one message.
    burst = "burst"


class NotificationState(str, enum.Enum):
    waiting = "waiting"
    # Part of a burst: becomes one message when the burst's 10 minutes end.
    held = "held"
    sent = "sent"
    failed = "failed"
    # Not sent, on purpose: the reason says why (muted, archived, in a burst message).
    dropped = "dropped"


class Notification(SQLModel, table=True):
    """One message an alert sends to one channel (plans/2026-12-02-alert-sending.md)."""

    __tablename__ = "notification"
    __table_args__ = (
        Index("ix_notification_state_next", "state", "next_try_at"),
        Index("ix_notification_destination_issue", "destination_id", "issue_id"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    company_id: uuid.UUID = Field(foreign_key="company.id", index=True)
    destination_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("destination.id", ondelete="CASCADE"), nullable=False
        )
    )
    # Empty for a burst.
    issue_id: uuid.UUID | None = Field(
        default=None,
        sa_column=Column(ForeignKey("issue.id", ondelete="CASCADE"), nullable=True),
    )
    kind: NotificationKind = Field(sa_type=enum_type(NotificationKind))
    # The event's kind for a single event: new, reopened, spiking or fixed.
    event_kind: str | None = Field(default=None, max_length=32)
    event_ids: list[str] = Field(
        default_factory=list, sa_column=Column("event_ids", JSONB, nullable=False)
    )
    # The alerts that took it; empty for Fixed, which follows the issue's threads.
    alert_ids: list[str] = Field(
        default_factory=list, sa_column=Column("alert_ids", JSONB, nullable=False)
    )
    state: NotificationState = Field(
        default=NotificationState.waiting, sa_type=enum_type(NotificationState)
    )
    reason: str | None = Field(default=None, sa_column=Column("reason", Text))
    tries: int = Field(default=0)
    next_try_at: datetime = Field(
        default_factory=_now,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    # A held one becomes part of its burst's message at this time.
    held_until: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    slack_ts: str | None = Field(default=None, max_length=32)
    sent_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    created_at: datetime = Field(
        default_factory=_now,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )


class IssueThread(SQLModel, table=True):
    """The first message about an issue in a channel: later events reply to it, and it
    is edited to the issue's state now."""

    __tablename__ = "issue_thread"

    destination_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("destination.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        )
    )
    issue_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("issue.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
            index=True,
        )
    )
    company_id: uuid.UUID = Field(foreign_key="company.id", index=True)
    root_ts: str = Field(max_length=32)
    created_at: datetime = Field(
        default_factory=_now,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
