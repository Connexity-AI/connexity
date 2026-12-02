"""An agency's Slack: where alerts will be sent.

An agency Admin connects one or more Slack workspaces through Connexity's Slack app and
chooses which of the agency's workspaces may use each one. A workspace sees only the
connections it was given. Plan: `plans/2026-12-02-slack-connection.md`.
"""

import enum
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import Column, DateTime, ForeignKey, Text, UniqueConstraint, text
from sqlmodel import Field, SQLModel

from app.models.columns import enum_type

# A connect attempt must come back from Slack within this long.
CONNECT_STATE_LIFETIME = timedelta(minutes=10)


class SlackConnectionState(str, enum.Enum):
    connected = "connected"
    # Slack refused the token (access removed, the app uninstalled) or it lacks a
    # permission; `state_reason` says which. Connecting again fixes it.
    needs_reconnecting = "needs_reconnecting"
    # An Admin disconnected it. The row stays so what points at it stays too.
    disconnected = "disconnected"


class SlackConnection(SQLModel, table=True):
    """One Slack workspace connected to an agency."""

    __tablename__ = "slack_connection"
    __table_args__ = (UniqueConstraint("agency_id", "team_id"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    agency_id: uuid.UUID = Field(
        foreign_key="agency.id", index=True, ondelete="CASCADE"
    )
    # The Slack workspace ("team" in Slack's API).
    team_id: str = Field(max_length=32)
    team_name: str = Field(max_length=255)
    bot_user_id: str | None = Field(default=None, max_length=32)
    # The bot token, encrypted like provider keys; empty once disconnected.
    encrypted_token: str | None = Field(default=None, sa_column=Column(Text))
    scopes: str = Field(default="", max_length=1024)
    connected_by_user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    connected_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    state: SlackConnectionState = Field(
        default=SlackConnectionState.connected,
        sa_type=enum_type(SlackConnectionState),
    )
    state_reason: str | None = Field(default=None, max_length=255)
    state_changed_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )


class SlackConnectionWorkspace(SQLModel, table=True):
    """A workspace of the agency that may use a Slack connection."""

    __tablename__ = "slack_connection_workspace"

    connection_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("slack_connection.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        )
    )
    company_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("company.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
            index=True,
        )
    )
    added_by_user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    added_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
        sa_column_kwargs={"server_default": text("now()")},
    )


class SlackConnectState(SQLModel, table=True):
    """One attempt to connect Slack: used once, for its Admin and agency only.

    Only a hash of the state sent to Slack is stored.
    """

    __tablename__ = "slack_connect_state"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    state_hash: str = Field(max_length=64, unique=True)
    user_id: uuid.UUID = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    agency_id: uuid.UUID = Field(
        foreign_key="agency.id", ondelete="CASCADE", index=True
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    used_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )


# --- The web app's view ---------------------------------------------------------


class SlackWorkspaceUse(SQLModel):
    id: uuid.UUID
    name: str
    allowed: bool = Field(description="Whether this workspace may use the connection")


class SlackConnectionPublic(SQLModel):
    id: uuid.UUID
    name: str = Field(description="The Slack workspace's name")
    state: SlackConnectionState
    state_reason: str | None = Field(
        description="Why it needs reconnecting, as a sentence for the person"
    )
    connected_by: str | None = Field(description="The name of who connected it")
    connected_at: datetime
    workspaces: list[SlackWorkspaceUse] = Field(
        description="Every workspace of the agency, with whether it may use this Slack"
    )


class SlackSection(SQLModel):
    connections: list[SlackConnectionPublic]


class SlackConnectStart(SQLModel):
    url: str = Field(description="Slack's page where the Admin allows Connexity")


class SlackConnectRequest(SQLModel):
    connection_id: uuid.UUID | None = Field(
        default=None,
        description="When reconnecting: the connection, so Slack offers its workspace",
    )


class SlackWorkspaceAllow(SQLModel):
    allowed: bool


class SlackChannel(SQLModel):
    id: str
    name: str = Field(description="The channel's name, without #")
    private: bool


class SlackChannels(SQLModel):
    channels: list[SlackChannel] = Field(description="Sorted by name")
    more: bool = Field(
        description="True when the Slack workspace has more channels than were read"
    )
    note: str = Field(description="What a person needs to know about the list")


class SlackTestRequest(SQLModel):
    channel_id: str = Field(min_length=1, max_length=32)


class SlackTestSent(SQLModel):
    channel_id: str
    sent_at: datetime
