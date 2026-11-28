"""A slow response: the caller stops, and the agent's first sound comes more than 3
seconds later (roadmap 105.06, plan `plans/2026-11-28-slow-response.md`).

Decided by Dmytro (2026-11-26 and 2026-11-27):

- Over 3 seconds is slow, unless the agent's previous turn asked the caller to wait
  (a fixed list of phrases, "lets start with list"). Critical: one slow answer fails
  the call.
- One issue per cause, the part of the wait that took longest: a tool by name, the
  model, speech to text or the voice. When the time no part accounts for is longer
  than that part, or the answer has no parts, the cause is unknown ("Keep the row's
  rule", 2026-11-28).
- Silence after the agent's own words is never measured: that is the caller.

The gap is measured from word timings, which agree with the platform's own end-to-end
number; the parts are 105.07's. A rule in code: no model, no spec.
"""

import re
from collections.abc import Sequence

from pydantic import JsonValue

from app.models.enums import (
    CheckMode,
    LatencyPartKind,
    Speaker,
    ToolCallStatus,
    TraceCapability,
)
from app.models.trace import ToolCallEvent, Trace, TraceEvent, UtteranceEvent
from app.services.checks.base import Check, CheckInput, Raised

SLOW_RESPONSE = "slow_response"
# Silence before the agent's first sound, in milliseconds, above which it is slow.
SLOW_MS = 3000
# The agent asked the caller to wait (English only for now).
WAIT_PHRASES = (
    "one moment",
    "just a moment",
    "let me check",
    "let me look",
    "let me see",
    "hold on",
    "bear with me",
    "give me a second",
    "one second",
    "just a second",
    "please hold",
)
_WAIT = re.compile(
    r"\b(" + "|".join(re.escape(p) for p in WAIT_PHRASES) + r")\b", re.IGNORECASE
)
UNKNOWN = "unknown"
# The issue's title per cause; a tool is titled by its name.
CAUSE_TITLES = {
    "model": "model",
    "speech_to_text": "speech to text",
    "voice": "voice",
    UNKNOWN: "cause unknown",
}
_NAMED = {
    LatencyPartKind.SPEECH_TO_TEXT: "speech_to_text",
    LatencyPartKind.MODEL: "model",
    LatencyPartKind.VOICE: "voice",
}
_STATUS = {
    ToolCallStatus.OK: "ok",
    ToolCallStatus.ERROR: "failed",
    ToolCallStatus.TIMEOUT: "timed out",
    ToolCallStatus.NO_RESULT: "no result",
}


def asks_to_wait(text: str) -> bool:
    return _WAIT.search(text) is not None


def _next_is_tool(events: Sequence[TraceEvent], index: int) -> bool:
    for event in events[index + 1 :]:
        if isinstance(event, ToolCallEvent):
            return True
        if isinstance(event, UtteranceEvent):
            return False
    return False


def _parts(
    answer: UtteranceEvent, stopped: int, tools: list[ToolCallEvent]
) -> tuple[list[dict[str, JsonValue]], bool]:
    """The wait's parts in order, and whether the platform gave them. With none, the
    tools that ran in the wait are drawn from their own timestamps and the rest is
    unexplained."""
    names = {t.id: t for t in tools}
    if answer.latency:
        parts: list[dict[str, JsonValue]] = []
        for part in answer.latency:
            item: dict[str, JsonValue] = {
                "kind": part.kind.value,
                "ms": part.duration_ms,
            }
            tool = names.get(part.tool_call or "")
            if part.kind is LatencyPartKind.TOOL and tool is not None:
                item["tool"] = tool.name
                if tool.status is not None:
                    item["status"] = _STATUS[tool.status]
            parts.append(item)
        return parts, True
    parts = []
    cursor = stopped
    end = answer.start_ms or stopped
    for tool in sorted(tools, key=lambda t: t.start_ms or 0):
        start = max(tool.start_ms or cursor, cursor)
        finish = min(tool.end_ms if tool.end_ms is not None else end, end)
        if start > cursor:
            parts.append(
                {"kind": LatencyPartKind.UNEXPLAINED.value, "ms": start - cursor}
            )
        if finish > start:
            item = {
                "kind": LatencyPartKind.TOOL.value,
                "ms": finish - start,
                "tool": tool.name,
            }
            if tool.status is not None:
                item["status"] = _STATUS[tool.status]
            parts.append(item)
            cursor = finish
    if end > cursor:
        parts.append({"kind": LatencyPartKind.UNEXPLAINED.value, "ms": end - cursor})
    return parts, False


def cause_of(answer: UtteranceEvent, tools: dict[str, ToolCallEvent]) -> str:
    """The longest of speech to text, the model, each tool and the voice, each summed
    over the wait. Unknown when the unexplained time is longer, or with no parts."""
    named: dict[str, int] = {}
    unexplained = 0
    for part in answer.latency or []:
        if part.kind is LatencyPartKind.UNEXPLAINED:
            unexplained += part.duration_ms
        elif part.kind is LatencyPartKind.TOOL:
            tool = tools.get(part.tool_call or "")
            key = f"tool:{tool.name if tool else part.tool_call}"
            named[key] = named.get(key, 0) + part.duration_ms
        elif part.kind in _NAMED:
            key = _NAMED[part.kind]
            named[key] = named.get(key, 0) + part.duration_ms
    if not named:
        return UNKNOWN
    cause, longest = max(named.items(), key=lambda item: item[1])
    return UNKNOWN if unexplained > longest else cause


def subject_of(cause: str) -> str:
    if cause.startswith("tool:"):
        return f"Slow response: {cause.removeprefix('tool:')}"
    return f"Slow response: {CAUSE_TITLES.get(cause, cause)}"


def _turn_taking(trace: Trace) -> JsonValue:
    for component in trace.components or []:
        if component.kind == "agent" and component.turn_taking is not None:
            settings: JsonValue = component.turn_taking.model_dump(
                mode="json", exclude_none=True
            )
            return settings
    return None


def _run(check_input: CheckInput) -> list[Raised]:
    trace = check_input.trace
    events = trace.events
    tools_by_id = {e.id: e for e in events if isinstance(e, ToolCallEvent)}
    settings = _turn_taking(trace)
    raised: list[Raised] = []
    caller: UtteranceEvent | None = None
    stopped: int | None = None
    asked_to_wait = False
    first_sound: int | None = None
    last_agent_text = ""
    # When the agent's latest turn ends: a caller's word said while the agent is still
    # talking ("yeah") opens no wait.
    agent_until = -1
    for index, event in enumerate(events):
        if isinstance(event, UtteranceEvent) and event.speaker is Speaker.CALLER:
            end = event.end_ms if event.end_ms is not None else event.start_ms
            if end is None:
                continue
            if agent_until > end:
                caller, stopped, first_sound = None, None, None
                continue
            caller, stopped, first_sound = event, end, None
            asked_to_wait = asks_to_wait(last_agent_text)
            continue
        if not (isinstance(event, UtteranceEvent) and event.speaker is Speaker.AGENT):
            continue
        if event.start_ms is None:
            continue
        agent_until = max(agent_until, event.end_ms or event.start_ms)
        last_agent_text = event.text
        if caller is None or stopped is None:
            continue
        if first_sound is None:
            first_sound = event.start_ms
        # Speech inside the wait ("let me check" while a tool runs) ends the silence;
        # the wait runs on to the real answer.
        if not event.latency and _next_is_tool(events, index):
            continue
        silence = first_sound - stopped
        if silence > SLOW_MS and not asked_to_wait:
            in_wait = [
                t
                for t in tools_by_id.values()
                if t.start_ms is not None and stopped <= t.start_ms <= event.start_ms
            ]
            parts, from_platform = _parts(event, stopped, in_wait)
            listed: list[JsonValue] = list(parts)
            tool_names: list[JsonValue] = [t.name for t in in_wait]
            cause = cause_of(event, tools_by_id)
            detail: dict[str, JsonValue] = {
                "silence_ms": silence,
                "wait_ms": event.start_ms - stopped,
                "cause": cause,
                "parts": listed,
                "parts_from": "platform" if from_platform else "timings",
                "tools": tool_names,
            }
            if settings is not None:
                detail["turn_taking"] = settings
            raised.append(
                Raised(
                    event_ids=(caller.id, event.id),
                    key=cause,
                    detail=detail,
                    subject=subject_of(cause),
                )
            )
        caller, stopped, first_sound = None, None, None
    return raised


SLOW_RESPONSE_CHECK = Check(
    type=SLOW_RESPONSE,
    version=1,
    title="Slow response",
    description=(
        "The caller stopped and the agent's first sound came more than 3 seconds "
        "later, and the agent had not asked the caller to wait. One issue per cause: "
        "the part of the wait that took longest (a tool, the model, speech to text, "
        "the voice), or unknown when the time no part accounts for is longer."
    ),
    default_mode=CheckMode.FAILS,
    category="responsiveness",
    run=_run,
    needs=(TraceCapability.TIMING,),
    detail_fields={
        "silence_ms": "Milliseconds from the caller's last word to the agent's first "
        "sound; slow above 3000",
        "wait_ms": "Milliseconds from the caller's last word to the agent's real "
        "answer, the whole bar",
        "cause": "tool:<name>, model, speech_to_text, voice or unknown",
        "parts": "The wait's parts in order: kind, ms, and for a tool its name and "
        "status",
        "parts_from": "platform: the platform's own numbers; timings: drawn from tool "
        "timestamps, the rest unexplained",
        "tools": "Tools that ran in the wait",
        "turn_taking": "The agent version's turn-taking settings, when given",
    },
)
