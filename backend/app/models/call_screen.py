"""What the single call screen and `get_call` answer (`app/services/call_screen.py`).

Shaped for the screen, not the raw trace: the caller's full number and the platform's
payload are never sent, and secret-looking values in tool calls are masked.
"""

import uuid
from collections.abc import Mapping
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import (
    CallCheckStatus,
    CheckKind,
    LatencyPartKind,
    RuleOutcome,
    VerdictMark,
)
from app.models.trace import TurnTaking
from app.services.grading import GRADING_MIN_AGENT_WORDS


class KeyValue(BaseModel):
    key: str
    value: str


class LatencyPartPublic(BaseModel):
    """One part of the wait before an agent answer, in the order it happened."""

    kind: LatencyPartKind = Field(
        description="speech_to_text, model, tool, agent_speech, voice or unexplained "
        "(time no part accounts for)"
    )
    duration_ms: int
    at_seconds: float | None = Field(
        default=None, description="When it started, from the start of the call"
    )
    tool: str | None = Field(default=None, description="For a tool part: its name")
    tool_status: Literal["ok", "failed", "timed out", "no result"] | None = None


class SlowResponsePublic(BaseModel):
    """A slow response finding's wait, drawn as the latency bar (105.06)."""

    silence_ms: int = Field(
        description="From the caller's last word to the agent's first sound"
    )
    wait_ms: int = Field(
        description="From the caller's last word to the agent's real answer"
    )
    cause: str = Field(
        description="tool:<name>, model, speech_to_text, voice or unknown"
    )
    parts: list[LatencyPartPublic] = Field(
        default_factory=list, description="The wait's parts in order"
    )
    from_platform: bool = Field(
        description="The parts are the platform's own numbers; false: drawn from tool "
        "timestamps, the rest unexplained"
    )
    tools: list[str] = Field(default_factory=list, description="Tools in the wait")


class CallScreenEntry(BaseModel):
    kind: Literal["turn", "tool"]
    at_seconds: float
    end_seconds: float | None = None
    # A turn.
    speaker: Literal["agent", "caller", "other"] | None = None
    text: str | None = None
    # A tool call.
    tool: str | None = None
    status: Literal["ok", "failed", "timed out", "no result"] | None = None
    duration_ms: int | None = None
    arguments: list[KeyValue] = Field(default_factory=list)
    result: list[KeyValue] = Field(default_factory=list)
    workflow: str | None = Field(
        default=None, description="The n8n workflow it ran: 'quote-lookup v7 · 9 steps'"
    )
    # What the checks found on this entry.
    finding_ids: list[uuid.UUID] = Field(default_factory=list)
    latency: list[LatencyPartPublic] = Field(
        default_factory=list,
        description="An agent answer: where the wait before it went, in order, as the "
        "platform reported it; empty when it gave no parts",
    )


class CallScreenFinding(BaseModel):
    id: uuid.UUID
    at_seconds: float
    text: str = Field(description="The check's title and what broke")
    category: str
    severity: Literal["critical", "warning"]
    found_by: CheckKind
    entry_index: int | None = Field(
        default=None, description="The timeline entry it sits on"
    )
    issue_id: uuid.UUID | None = Field(default=None, description="The issue it joins")
    probability: float | None = Field(
        default=None,
        description="For a broken spec rule the classifier found: its probability",
    )
    whole_call: bool = Field(
        default=False,
        description="A broken spec rule with no moment in the call: the classifier "
        "found it alone, or the LLM named no line",
    )
    reason: str | None = Field(
        default=None,
        description="For a broken spec rule an LLM confirmed or found: why, in its "
        "words",
    )
    model: str | None = Field(
        default=None,
        description="For a broken spec rule: the model that found it",
    )
    confirmed_by: str | None = Field(
        default=None,
        description="For a broken spec rule: the LLM that confirmed the classifier's "
        "flag",
    )
    entry_indexes: list[int] = Field(
        default_factory=list,
        description="Every timeline entry it rests on; its moment is the last",
    )
    slow: SlowResponsePublic | None = Field(
        default=None, description="For a slow response: its wait, part by part"
    )


class SimulatedVerdictPublic(BaseModel):
    key: str
    text: str | None = Field(
        default=None, description="The rule in the spec version the run judged"
    )
    critical: bool = False
    outcome: RuleOutcome
    reason: str | None = None
    mark: VerdictMark | None = Field(
        default=None,
        description="Set when the verdict is not evidence: default_fake, it rests on "
        "a tool the scenario did not fake",
    )
    entry_indexes: list[int] = Field(
        default_factory=list, description="The timeline entries the verdict rests on"
    )


class SimulatedLinePublic(BaseModel):
    """What makes a simulated call one: its scenario and the rules it was judged on."""

    run_id: uuid.UUID
    scenario_name: str
    edited: bool = Field(
        default=False,
        description="The tested draft was edited under the same version number",
    )
    verdicts: list[SimulatedVerdictPublic] = Field(
        default_factory=list, description="Failed first"
    )
    stopped: str | None = Field(
        default=None,
        description="Why the conversation stopped before it could be judged",
    )


class CallScreenPublic(BaseModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    agent_name: str
    started_at: datetime
    duration_seconds: int | None = None
    caller_last_four: str | None = Field(
        default=None, description="The caller's last four digits; never the number"
    )
    result: CallCheckStatus
    graded: bool = Field(
        default=True,
        description=f"False when the agent spoke fewer than {GRADING_MIN_AGENT_WORDS} words: "
        "the call is never "
        "judged against the spec, and with nothing found it does not count in the score",
    )
    not_graded_reason: str | None = Field(
        default=None, description="Why the call is not graded; none when it is"
    )
    agent_words: int | None = Field(
        default=None,
        description="How many words the agent spoke; none on a simulated call",
    )
    version: str | None = None
    has_recording: bool
    turn_taking: TurnTaking | None = Field(
        default=None,
        description="The agent version's turn-taking settings, when the platform gave "
        "them",
    )
    entries: list[CallScreenEntry]
    findings: list[CallScreenFinding] = Field(
        description="Worst first: critical, then by time"
    )
    simulated: SimulatedLinePublic | None = Field(
        default=None,
        description="Set on a simulated call: no recording, no timing, no caller",
    )


def slow_response_public(
    detail: Mapping[str, object] | None,
) -> SlowResponsePublic | None:
    """A slow response finding's detail as the screens read it; None when it is not
    one."""
    detail = detail or {}
    silence, wait = detail.get("silence_ms"), detail.get("wait_ms")
    if not isinstance(silence, int) or not isinstance(wait, int):
        return None
    parts = []
    for part in detail.get("parts") or []:  # type: ignore[union-attr]
        if not isinstance(part, dict):
            continue
        try:
            kind = LatencyPartKind(part.get("kind"))
        except ValueError:
            continue
        ms = part.get("ms")
        parts.append(
            LatencyPartPublic(
                kind=kind,
                duration_ms=ms if isinstance(ms, int) else 0,
                tool=part.get("tool") if isinstance(part.get("tool"), str) else None,
                tool_status=part.get("status")  # type: ignore[arg-type]
                if part.get("status") in ("ok", "failed", "timed out", "no result")
                else None,
            )
        )
    tools = detail.get("tools")
    return SlowResponsePublic(
        silence_ms=silence,
        wait_ms=wait,
        cause=str(detail.get("cause") or "unknown"),
        parts=parts,
        from_platform=detail.get("parts_from") == "platform",
        tools=[t for t in tools if isinstance(t, str)]
        if isinstance(tools, list)
        else [],
    )
