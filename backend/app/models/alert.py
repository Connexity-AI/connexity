"""Issue events and alerts (plans/2026-12-02-alerts.md).

findings → issue events → alert → destination. An issue event is recorded whether or
not any alert exists. An alert is what a person defines, in four parts: When (events),
Which (issues), Where (destinations) and How often. Sending is the second pull request.
"""

import enum
import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, StringConstraints
from pydantic import Field as PydanticField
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


# --- Writing an alert: one input for the web and the assistant -----------------


class AlertWhereIn(BaseModel):
    connection_id: uuid.UUID = PydanticField(
        description="A Slack connection the workspace may use"
    )
    channel_id: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)
    ] = PydanticField(description="A channel of that connection")
    channel_name: str | None = PydanticField(
        default=None,
        max_length=255,
        description="The channel's name, trusted for a preview only; a saved alert "
        "names its channels from Slack",
    )


class AlertWrite(BaseModel):
    """An alert's parts. Left out (None) keeps the alert's value; an empty list clears
    a filter."""

    alert_id: uuid.UUID | None = None
    when: list[Literal["new", "reopened", "spiking"]] | None = None
    spike_calls: int | None = PydanticField(default=None, ge=1, le=10000)
    spike_share: int | None = PydanticField(default=None, ge=1, le=100)
    no_spike_share: bool = False
    spike_hours: int | None = PydanticField(default=None, ge=1, le=168)
    how_often: Literal["hour", "day", "week"] | None = None
    severities: list[Literal["critical", "warning"]] | None = None
    agent_ids: list[uuid.UUID] | None = None
    kinds: list[str] | None = None
    issue_ids: list[uuid.UUID] | None = None
    where: list[AlertWhereIn] | None = None
    enabled: bool | None = None
    delete: bool = False
    save: bool = True
    approved: bool = False
    reason: str | None = PydanticField(default=None, max_length=2000)


# --- The web app's view (plans/2026-12-02-alerts-screens.md) ----------------------


class AlertSlackPublic(BaseModel):
    set_up: bool = PydanticField(description="Slack is set up on this Connexity")
    connected: bool = PydanticField(
        description="This workspace may use at least one connected Slack"
    )
    is_admin: bool = PydanticField(description="The person is an Admin of the agency")


class AlertRowPublic(BaseModel):
    id: uuid.UUID
    sentence: str
    enabled: bool
    state: Literal["on", "off", "silent"]
    last_sent_at: datetime | None
    sent_30d: int = PydanticField(description="Messages sent in the last 30 days")
    cannot_deliver: str | None


class AlertsPagePublic(BaseModel):
    alerts: list[AlertRowPublic]
    slack: AlertSlackPublic
    workspace_name: str


class AlertWherePublic(BaseModel):
    connection_id: uuid.UUID
    connection_name: str
    channel_id: str
    channel_name: str


class AlertSentPublic(BaseModel):
    event: str = PydanticField(description="new, reopened, spiking, fixed or burst")
    label: str | None = PydanticField(
        default=None,
        description="A burst, in words: '3 new issues on Car service booking'",
    )
    issue_id: uuid.UUID | None
    issue: str | None
    events: int = PydanticField(
        description="How many events it carried (a burst: many)"
    )
    channel: str
    state: str
    reason: str | None
    at: datetime


class AlertDetailPublic(AlertRowPublic):
    when: list[str]
    spike_calls: int
    spike_share: int | None
    spike_hours: int
    how_often: str
    severities: list[str]
    agent_ids: list[uuid.UUID]
    kinds: list[str]
    issue_ids: list[uuid.UUID]
    where: list[AlertWherePublic]
    sent: list[AlertSentPublic]


class PreviewDayPublic(BaseModel):
    day: date
    messages: int


class PreviewIssuePublic(BaseModel):
    issue_id: uuid.UUID
    title: str
    messages: int


class AlertPreviewPublic(BaseModel):
    sentence: str = PydanticField(description="The alert as one sentence")
    summary: str = PydanticField(
        description="'In the last 30 days ... 14 messages ...'"
    )
    messages: int
    issues: int
    by_day: list[PreviewDayPublic]
    by_issue: list[PreviewIssuePublic]
    critical_only: int | None


class ChoicePublic(BaseModel):
    id: str
    name: str


class AlertChoicesPublic(BaseModel):
    agents: list[ChoicePublic]
    kinds: list[ChoicePublic] = PydanticField(
        description="Categories and checks; `id` is the key to send"
    )
    issues: list[ChoicePublic]


class ChannelPublic(BaseModel):
    id: str
    name: str
    private: bool


class ChannelGroupPublic(BaseModel):
    connection_id: uuid.UUID
    name: str
    channels: list[ChannelPublic]
    error: str | None = PydanticField(
        default=None, description="Why the channels could not be read"
    )


class AlertTestPublic(BaseModel):
    channels: list[str]


class MuteRequest(BaseModel):
    duration: Literal["day", "week", "until_unmuted", "unmute"]


class AlertCoverPublic(BaseModel):
    id: uuid.UUID
    sentence: str
    last_sent_at: datetime | None = None
