"""Where the wait before each agent answer went, from Retell's call log (roadmap 105.07,
plan `plans/2026-11-27-latency-breakdown.md`).

Retell writes one line per answer it timed, for example::

    Latency for response_id: 5 - e2e: 2118 asr: 170 llm: 711 tts: 177

in milliseconds. An agent on a speech-to-speech model (Retell's realtime agents,
roadmap 105.6) has no separate model and voice; its line reads::

    Latency for response_id: 5 - e2e: 1500 asr: 200 s2s: 1250

and its ``s2s`` time, from asking the model to its first sound, is the model part,
with no voice part. Each agent item of the call's timeline carries the same response
number (``metadata.response_id``), so a line ties to its answer exactly. About half
the answers have a line; the others (the greeting, and answers right after a tool call)
get their parts from tool timestamps and word timings only, and the rest is
unexplained (Decided, Dmytro 2026-11-27: no estimating).

Only the numbers are read. The log's text, its tool arguments and results and its other
lines are never kept.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.models.enums import LatencyPartKind, Speaker
from app.models.trace import LatencyPart, ToolCallEvent, TraceEvent, UtteranceEvent

_LINE = re.compile(
    r"Latency for response_id: (\d+) - e2e: (\d+) asr: (\d+) llm: (\d+) tts: (\d+)"
)
_SPEECH_TO_SPEECH_LINE = re.compile(
    r"Latency for response_id: (\d+) - e2e: (\d+) asr: (\d+) s2s: (\d+)"
)
_MENTION = re.compile(r"Latency for response_id", re.IGNORECASE)


class LogRead(StrEnum):
    """What reading one call's log gave, for the pull's counts."""

    READ = "read"
    # Fetched, but its latency lines are not in the shape above.
    UNPARSED = "unparsed"
    # Fetched, with no latency line at all.
    EMPTY = "empty"


@dataclass(frozen=True)
class LatencyLine:
    end_to_end_ms: int
    speech_to_text_ms: int
    model_ms: int
    voice_ms: int


def parse_log(text: str) -> tuple[dict[int, LatencyLine], LogRead]:
    """The log's latency lines by response number, and how the read went."""
    lines: dict[int, LatencyLine] = {}
    mentions = 0
    for line in text.splitlines():
        if _MENTION.search(line):
            mentions += 1
        match = _LINE.search(line)
        if match is not None:
            number, e2e, asr, llm, tts = (int(g) for g in match.groups())
            lines[number] = LatencyLine(
                end_to_end_ms=e2e, speech_to_text_ms=asr, model_ms=llm, voice_ms=tts
            )
            continue
        match = _SPEECH_TO_SPEECH_LINE.search(line)
        if match is not None:
            # The speech model makes the sound itself: no voice part.
            number, e2e, asr, s2s = (int(g) for g in match.groups())
            lines[number] = LatencyLine(
                end_to_end_ms=e2e, speech_to_text_ms=asr, model_ms=s2s, voice_ms=0
            )
    if lines:
        return lines, LogRead.READ
    return lines, LogRead.UNPARSED if mentions else LogRead.EMPTY


def _part(
    kind: LatencyPartKind, start: int, duration: int, tool_call: str | None = None
) -> LatencyPart | None:
    if duration <= 0:
        return None
    return LatencyPart(
        kind=kind, duration_ms=duration, start_ms=start, tool_call=tool_call
    )


def _next_is_tool(events: Sequence[TraceEvent], index: int) -> bool:
    """Whether the next utterance or tool call after ``index`` is a tool call: then an
    agent turn is speech inside the wait ("let me check"), not the answer."""
    for event in events[index + 1 :]:
        if isinstance(event, ToolCallEvent):
            return True
        if isinstance(event, UtteranceEvent):
            return False
    return False


def _build(
    *,
    stopped: int,
    answered: int,
    inside: Sequence[ToolCallEvent | UtteranceEvent],
    line: LatencyLine | None,
) -> list[LatencyPart]:
    """The parts of one wait, from the caller stopping (``stopped``) to the agent's
    first word (``answered``)."""
    anchors = sorted(
        (
            e
            for e in inside
            if e.start_ms is not None and stopped <= e.start_ms <= answered
        ),
        key=lambda e: e.start_ms or 0,
    )
    parts: list[LatencyPart | None] = []
    cursor = stopped
    # Before the first tool or agent speech: speech to text and the model, when the
    # platform timed this answer; otherwise unexplained.
    first_end = (anchors[0].start_ms or stopped) if anchors else answered
    leg = max(0, first_end - cursor)
    if line is not None:
        stt = min(line.speech_to_text_ms, leg)
        parts.append(_part(LatencyPartKind.SPEECH_TO_TEXT, cursor, stt))
        if anchors:
            model = min(line.model_ms, leg - stt)
            parts.append(_part(LatencyPartKind.MODEL, cursor + stt, model))
            parts.append(
                _part(
                    LatencyPartKind.UNEXPLAINED, cursor + stt + model, leg - stt - model
                )
            )
        else:
            voice = min(line.voice_ms, leg - stt)
            model = min(line.model_ms, leg - stt - voice)
            rest = leg - stt - model - voice
            parts.append(_part(LatencyPartKind.MODEL, cursor + stt, model))
            parts.append(_part(LatencyPartKind.UNEXPLAINED, cursor + stt + model, rest))
            parts.append(_part(LatencyPartKind.VOICE, answered - voice, voice))
            return [p for p in parts if p is not None]
    else:
        parts.append(_part(LatencyPartKind.UNEXPLAINED, cursor, leg))
    cursor = first_end

    for n, anchor in enumerate(anchors):
        # A tool that began while another still ran starts where that one ended, so
        # parts never overlap and add up to the wait.
        start = max(anchor.start_ms or cursor, cursor)
        if start > cursor:
            parts.append(_part(LatencyPartKind.UNEXPLAINED, cursor, start - cursor))
        following = anchors[n + 1].start_ms if n + 1 < len(anchors) else None
        limit = following if following is not None else answered
        end = anchor.end_ms if anchor.end_ms is not None else limit
        end = max(start, min(end, max(limit, start)))
        if isinstance(anchor, ToolCallEvent):
            parts.append(_part(LatencyPartKind.TOOL, start, end - start, anchor.id))
        else:
            parts.append(_part(LatencyPartKind.AGENT_SPEECH, start, end - start))
        cursor = max(cursor, end)

    # After the last tool or agent speech: the model then the voice, when timed.
    leg = max(0, answered - cursor)
    if line is not None and leg:
        voice = min(line.voice_ms, leg)
        parts.append(_part(LatencyPartKind.MODEL, cursor, leg - voice))
        parts.append(_part(LatencyPartKind.VOICE, answered - voice, voice))
    else:
        parts.append(_part(LatencyPartKind.UNEXPLAINED, cursor, leg))
    return [p for p in parts if p is not None]


def latency_parts(
    events: Sequence[TraceEvent],
    response_ids: Mapping[str, int],
    lines: Mapping[int, LatencyLine],
) -> dict[str, list[LatencyPart]]:
    """Each agent answer's parts, by event id.

    An answer is the first agent turn after the caller stops that no tool call follows.
    Agent turns before it that a tool call follows are speech inside the wait. A turn
    that answers no caller (the greeting, or one after the agent's own words) gets no
    parts: silence after the agent spoke is the caller, not the agent.
    """
    found: dict[str, list[LatencyPart]] = {}
    stopped: int | None = None
    inside: list[ToolCallEvent | UtteranceEvent] = []
    for index, event in enumerate(events):
        if isinstance(event, UtteranceEvent) and event.speaker is Speaker.CALLER:
            end = event.end_ms if event.end_ms is not None else event.start_ms
            stopped, inside = end, []
            continue
        if stopped is None:
            continue
        if isinstance(event, ToolCallEvent):
            inside.append(event)
        elif isinstance(event, UtteranceEvent) and event.speaker is Speaker.AGENT:
            if event.start_ms is None:
                continue
            if _next_is_tool(events, index):
                inside.append(event)
                continue
            number = response_ids.get(event.id)
            parts = _build(
                stopped=stopped,
                answered=event.start_ms,
                inside=inside,
                line=lines.get(number) if number is not None else None,
            )
            if parts:
                found[event.id] = parts
            stopped, inside = None, []
    return found
