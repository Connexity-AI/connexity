"""Findings, the decisions that govern checks, and when each check first existed.

The model is the vision's section 7. A check itself is code (``app.services.checks``),
not a row.
"""

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import AwareDatetime, JsonValue
from sqlalchemy import Column, DateTime, ForeignKey, Index, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.models.category import CategoryPublic
from app.models.columns import enum_type
from app.models.enums import (
    CheckKind,
    CheckMode,
    CheckOutcome,
    DecisionKind,
    FindingEffect,
    IssueState,
)

CHECK_TYPE_MAX_LENGTH = 64


def _now() -> datetime:
    return datetime.now(UTC)


class Finding(SQLModel, table=True):
    """One thing wrong at one moment in one call, raised by one version of one check."""

    __tablename__ = "finding"
    __table_args__ = (
        # An agent's findings of one type and key: what an issue is made of.
        Index("ix_finding_agent_type_key", "agent_id", "check_type", "key"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    company_id: uuid.UUID = Field(foreign_key="company.id", index=True)
    agent_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("agent.id", ondelete="CASCADE"), nullable=False, index=True
        )
    )
    call_id: uuid.UUID = Field(foreign_key="call.id", index=True, ondelete="CASCADE")
    issue_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("issue.id", ondelete="CASCADE"), nullable=False, index=True
        )
    )
    check_type: str = Field(max_length=CHECK_TYPE_MAX_LENGTH)
    check_version: int
    kind: CheckKind = Field(sa_type=enum_type(CheckKind))
    # The one thing that says what broke, as the check's type defines it (a tool's
    # name). Null for a type with no key.
    key: str | None = Field(default=None, max_length=255)
    # The events' ids in the trace, not their rows: replacing a trace rewrites the rows.
    event_keys: list[str] = Field(sa_column=Column("event_keys", JSONB, nullable=False))
    detail: dict[str, Any] | None = Field(
        default=None, sa_column=Column("detail", JSONB(none_as_null=True))
    )
    # The check's setting when the call started. Never changed afterwards.
    effect: FindingEffect = Field(sa_type=enum_type(FindingEffect))
    # The call started before this check existed: shown, counted for nothing.
    retroactive: bool = Field(default=False)
    created_at: datetime = Field(
        default_factory=_now,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
        sa_column_kwargs={"server_default": text("now()")},
    )
    # Marked as a false positive (105.17): shown on no call and counted nowhere, still
    # stored. Checking the call again keeps the row, so the mark stays while the check
    # raises the same finding. Undo clears every field.
    false_positive_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    false_positive_by: uuid.UUID | None = Field(
        default=None,
        sa_column=Column(ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
    )
    # Kept beside the id so the mark still says who after the user is removed.
    false_positive_by_email: str | None = Field(default=None, max_length=255)
    # The assistant that marked it for that person ("Claude Code").
    false_positive_assistant: str | None = Field(default=None, max_length=255)
    false_positive_reason: str | None = Field(
        default=None, sa_column=Column("false_positive_reason", Text)
    )
    # The answered clarification on the issue's rule that the marking rests on.
    false_positive_clarification_id: uuid.UUID | None = Field(
        default=None,
        sa_column=Column(
            ForeignKey("clarification.id", ondelete="SET NULL"), nullable=True
        ),
    )
    # Who approved it, as the assistant was told in the conversation, when the
    # marking needed the person.
    false_positive_approved_by: str | None = Field(default=None, max_length=255)


class Issue(SQLModel, table=True):
    """All findings with the same symptom on one agent. It lives forever.

    Its identity is the agent, the check's type and the key that type defines. When it
    was first and last seen, and how much it holds, are read from its findings.
    """

    __tablename__ = "issue"
    __table_args__ = (
        UniqueConstraint("agent_id", "check_type", "key", name="uq_issue_identity"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    company_id: uuid.UUID = Field(foreign_key="company.id", index=True)
    agent_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("agent.id", ondelete="CASCADE"), nullable=False, index=True
        )
    )
    check_type: str = Field(max_length=CHECK_TYPE_MAX_LENGTH)
    # Its check's category (`app/models/category.py`). A category in use cannot be
    # deleted.
    category_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("category.id", ondelete="RESTRICT"), nullable=False, index=True
        )
    )
    # Empty for a type with no key, so that the identity is still unique.
    key: str = Field(default="", max_length=255)
    # What it is named after when its check's title does not say it: a broken spec
    # rule's text, as its newest finding judged it. None for every other type.
    subject: str | None = Field(default=None, sa_column=Column("subject", Text))
    state: IssueState = Field(
        default=IssueState.OPEN, sa_type=enum_type(IssueState), index=True
    )
    # The last time it was marked fixed. Kept when it reopens.
    resolved_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    # The version said to carry the fix (`plans/2026-11-17-mark-fixed.md`).
    resolved_version: str | None = Field(default=None, max_length=255)
    # When that version went live: the start of the first real call on it, or on a
    # higher number. Until then nothing reopens the issue. Kept when it reopens.
    fix_live_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    # The last archive (plans/2026-11-13-issue-page.md). While archived, the issue's
    # findings are left out of every call's result and findings. Kept when it comes back.
    archived_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    # True: "until it spikes"; False: "forever".
    archive_until_spike: bool | None = Field(default=None)
    # Its share of the agent's calls in the 30 days before the archive, fixed then: the
    # spike rule's baseline.
    archive_baseline_share: float | None = Field(default=None)
    # Muted (plans/2026-12-02-alerts.md): no alert sends about it. It still counts in
    # the score. `muted_until` empty with `muted_at` set means until unmuted.
    muted_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    muted_until: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    created_at: datetime = Field(
        default_factory=_now,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
        sa_column_kwargs={"server_default": text("now()")},
    )


class CallCheck(SQLModel, table=True):
    """What one check did on one call, the last time the call was checked."""

    __tablename__ = "call_check"

    call_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("call.id", ondelete="CASCADE"), primary_key=True, nullable=False
        )
    )
    check_type: str = Field(max_length=CHECK_TYPE_MAX_LENGTH, primary_key=True)
    company_id: uuid.UUID = Field(foreign_key="company.id", index=True)
    check_version: int
    outcome: CheckOutcome = Field(sa_type=enum_type(CheckOutcome))
    # For a skipped check: what the call's trace lacks.
    missing: str | None = Field(default=None, max_length=255)
    ran_at: datetime = Field(
        default_factory=_now,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
        sa_column_kwargs={"server_default": text("now()")},
    )


class DecisionRecord(SQLModel, table=True):
    """Who decided what, when and why. Append only."""

    __tablename__ = "decision_record"
    __table_args__ = (
        Index("ix_decision_record_agent_kind_subject", "agent_id", "kind", "subject"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    company_id: uuid.UUID = Field(foreign_key="company.id", index=True)
    # Empty for a decision about the workspace rather than one agent (an alert).
    agent_id: uuid.UUID | None = Field(
        default=None,
        sa_column=Column(
            ForeignKey("agent.id", ondelete="CASCADE"), nullable=True, index=True
        ),
    )
    kind: DecisionKind = Field(sa_type=enum_type(DecisionKind))
    # What the decision applied to. For a check setting, the check's type.
    subject: str = Field(max_length=255)
    old_value: str | None = Field(default=None, max_length=255)
    new_value: str | None = Field(default=None, max_length=255)
    reason: str | None = Field(default=None, sa_column=Column("reason", Text))
    decided_by: uuid.UUID | None = Field(
        default=None,
        sa_column=Column(
            ForeignKey("user.id", ondelete="SET NULL"), nullable=True, index=True
        ),
    )
    # Kept beside the id so the record still says who after the user is removed.
    # "Connexity" for a decision Connexity made on its own (an issue that spiked).
    decided_by_email: str = Field(max_length=255)
    # The assistant that acted, approved by the person in ``decided_by`` ("Claude Code").
    assistant_name: str | None = Field(default=None, max_length=255)
    # What the decision carried beyond old and new value: an archive's duration and
    # baseline, a spike's numbers.
    detail: dict[str, Any] | None = Field(
        default=None, sa_column=Column("detail", JSONB(none_as_null=True))
    )
    created_at: datetime = Field(
        default_factory=_now,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
        sa_column_kwargs={"server_default": text("now()")},
        index=True,
    )


class CheckRelease(SQLModel, table=True):
    """When a version of a built-in check was first present in this installation.

    Not owned by a company: the library of checks is the same for everyone.
    """

    __tablename__ = "check_release"

    check_type: str = Field(max_length=CHECK_TYPE_MAX_LENGTH, primary_key=True)
    version: int = Field(primary_key=True)
    first_seen_at: datetime = Field(
        default_factory=_now,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
        sa_column_kwargs={"server_default": text("now()")},
    )


class FindingPublic(SQLModel):
    id: uuid.UUID
    issue_id: uuid.UUID
    check_type: str
    check_version: int
    kind: CheckKind
    title: str = Field(description="The check's name; empty for a check since removed")
    key: str | None = None
    event_ids: list[str] = Field(description="Ids of the trace events it points at")
    detail: dict[str, JsonValue] | None = None
    effect: FindingEffect
    retroactive: bool = Field(
        description="True when the call started before this check existed"
    )
    created_at: AwareDatetime


class AgentCheckPublic(SQLModel):
    type: str
    title: str
    description: str
    kind: CheckKind
    version: int
    default_mode: CheckMode
    mode: CheckMode = Field(description="What the check does for this agent now")


class CheckModeUpdate(SQLModel):
    mode: CheckMode
    reason: str | None = Field(
        default=None,
        max_length=2000,
        description="Required when the change loosens the check",
    )


class DecisionRecordPublic(SQLModel):
    id: uuid.UUID
    kind: DecisionKind
    subject: str
    old_value: str | None = None
    new_value: str | None = None
    reason: str | None = None
    decided_by: uuid.UUID | None = None
    decided_by_email: str
    created_at: AwareDatetime


class CallCheckPublic(SQLModel):
    check_type: str
    title: str = Field(description="The check's name; empty for a check since removed")
    check_version: int
    outcome: CheckOutcome
    missing: str | None = Field(
        default=None, description="For a skipped check: what the call's trace lacks"
    )
    ran_at: AwareDatetime


class ChecksRunResult(SQLModel):
    checked: int = Field(description="Stored calls checked by this request")
    remaining: int = Field(description="Stored calls a check has still never run on")


class IssuePublic(SQLModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    check_type: str
    title: str = Field(description="The check's name; empty for a check since removed")
    category: CategoryPublic
    key: str | None = None
    state: IssueState
    resolved_at: AwareDatetime | None = None
    resolved_version: str | None = None
    finding_count: int
    call_count: int
    first_seen_at: AwareDatetime | None = Field(
        default=None, description="When the earliest call it was found on started"
    )
    last_seen_at: AwareDatetime | None = Field(
        default=None, description="When the latest call it was found on started"
    )
    created_at: AwareDatetime


class IssueStateUpdate(SQLModel):
    state: IssueState = Field(description="open, resolved or archived")
    reason: str | None = Field(
        default=None, max_length=2000, description="Required to archive an issue"
    )
    version: str | None = Field(
        default=None,
        max_length=255,
        description="When resolving: the version that carried the fix",
    )
    duration: Literal["until_spike", "forever"] = Field(
        default="until_spike",
        description="When archiving: until it spikes, or forever",
    )
