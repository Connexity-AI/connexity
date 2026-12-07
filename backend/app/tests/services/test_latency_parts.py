"""Where the wait before each agent answer went: the call standard's latency parts and
turn-taking settings, Retell's log, and the pull's pass that reads it once per call
(plan `plans/2026-11-27-latency-breakdown.md`). Calls and logs are invented."""

from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.models import Agent, Call
from app.models.enums import LatencyPartKind
from app.models.trace import Trace, UtteranceEvent
from app.services import call_latency
from app.services.call_latency import fetch_log as real_fetch_log
from app.services.call_latency import read_latency
from app.services.checks.base import CheckInput
from app.services.checks.code.slow_response import SLOW_RESPONSE_CHECK
from app.services.mappings.retell import retell_call_to_trace, with_latency
from app.services.mappings.retell_latency import LogRead, parse_log
from app.tests.api.routes.test_ingest import (
    INGEST,
    _bearer,
    _create_agent,
    _create_token,
)
from app.tests.api.routes.test_mcp_issues import (  # noqa: F401
    _agent,
    _headers,
    _person,
    _settings,
)
from app.tests.traces.examples import load_example_json
from app.tests.utils.retell_payloads import (
    START_MS,
    invocation,
    result,
    retell_call,
    speech,
)

K = LatencyPartKind


def _said(
    role: str, text: str, start: float, response_id: int | None = None
) -> dict[str, Any]:
    item = speech(role, text, start)
    if response_id is not None:
        item["metadata"] = {"response_id": response_id}
    return item


# The caller stops at 4.5 s; the agent says "Let me check" (5.0 to 6.1 s) while a tool
# runs (6.3 to 8.8 s), then answers at 9.2 s. The caller thanks it (stops at 11.3 s)
# and the agent answers at 12.0 s, a turn the log timed.
TIMELINE = [
    _said("agent", "Hello this is the invented agent", 0.5, 1),
    _said("user", "I want to book", 3.0),
    _said("agent", "Let me check", 5.0, 2),
    invocation("t1", "schedule_appointment", '{"slot": "Thursday"}', time_sec=6.3),
    result("t1", '{"status": "booked"}', successful=True, time_sec=8.8),
    _said("agent", "You are booked", 9.2, 3),
    _said("user", "Thanks", 11.0),
    _said("agent", "Bye now", 12.0, 4),
]
LOG = "\n".join(
    [
        "2026-11-27 10:00:01.000 call_invented info: Call started",
        "2026-11-27 10:00:09.000 call_invented info: Latency for response_id: 2 - "
        "e2e: 480 asr: 150 llm: 250 tts: 80",
        "2026-11-27 10:00:12.000 call_invented info: Latency for response_id: 4 - "
        "e2e: 690 asr: 200 llm: 500 tts: 150",
        "2026-11-27 10:00:13.000 call_invented info: Tool result returned",
    ]
)


def _parts(trace: Trace, text: str) -> list[tuple[K, int, str | None]]:
    event = next(
        e for e in trace.events if isinstance(e, UtteranceEvent) and e.text == text
    )
    return [(p.kind, p.duration_ms, p.tool_call) for p in event.latency or []]


# ── The standard ──────────────────────────────────────────────────


def test_parts_are_validated_and_name_the_event_and_part() -> None:
    trace = load_example_json("hosted-platform-full")
    Trace.model_validate(trace)  # the sample has parts and settings

    def refused(change: Any) -> str:
        broken = load_example_json("hosted-platform-full")
        change(broken)
        with pytest.raises(ValidationError) as error:
            Trace.model_validate(broken)
        return str(error.value)

    def tool_elsewhere(t: Any) -> None:
        t["events"][3]["latency"][2]["tool_call"] = "e99"

    def no_tool(t: Any) -> None:
        del t["events"][3]["latency"][2]["tool_call"]

    def negative(t: Any) -> None:
        t["events"][3]["latency"][0]["duration_ms"] = -5

    def on_the_caller(t: Any) -> None:
        t["events"][1]["latency"] = [{"kind": "model", "duration_ms": 100}]

    def settings_on_a_flow(t: Any) -> None:
        t["components"][1]["turn_taking"] = {"responsiveness": 0.5}

    assert "event 'e4' latency part 2" in refused(tool_elsewhere)
    assert "a tool part needs tool_call" in refused(no_tool)
    assert "duration_ms" in refused(negative)
    assert "only an agent answer has parts" in refused(on_the_caller)
    assert "only an agent does" in refused(settings_on_a_flow)


def test_ingest_stores_parts_and_settings_and_refuses_a_bad_part(
    client: TestClient, auth_cookies: dict[str, str], db: Session
) -> None:
    token = _create_token(client, auth_cookies)["token"]
    agent_id = _create_agent(client, auth_cookies)
    trace = load_example_json("hosted-platform-full")

    stored = client.post(
        INGEST, json={"agent_id": agent_id, "trace": trace}, headers=_bearer(token)
    )
    assert stored.status_code == 200, stored.text
    assert "latency_parts" in stored.json()["capabilities"]
    call = db.get(Call, stored.json()["call_id"])
    assert call is not None
    back = crud.get_trace(session=db, call=call)
    assert back is not None
    assert (
        back.model_dump(mode="json", exclude_none=True)["events"][3]["latency"]
        == (
            trace["events"][3]["latency"]  # type: ignore[index]
        )
    )
    assert back.components is not None and back.components[0].turn_taking is not None
    assert back.components[0].turn_taking.responsiveness == 0.75

    trace["events"][3]["latency"][2]["tool_call"] = "e99"  # type: ignore[index]
    refused = client.post(
        INGEST, json={"agent_id": agent_id, "trace": trace}, headers=_bearer(token)
    )
    assert refused.status_code == 422
    assert "'e99' is not a tool_call event" in refused.text


# ── Retell's log ──────────────────────────────────────────────────


def test_the_log_is_read_for_its_latency_lines_only() -> None:
    lines, read = parse_log(LOG)
    assert read is LogRead.READ and set(lines) == {2, 4}
    assert (lines[4].speech_to_text_ms, lines[4].model_ms, lines[4].voice_ms) == (
        200,
        500,
        150,
    )
    assert parse_log("info: Call started\ninfo: Call ended")[1] is LogRead.EMPTY
    assert parse_log("Latency for response_id: x e2e=1")[1] is LogRead.UNPARSED
    assert parse_log("")[1] is LogRead.EMPTY


def test_each_answer_gets_its_parts_in_time_order() -> None:
    payload = retell_call(timeline=TIMELINE)
    trace, read = with_latency(retell_call_to_trace(payload), payload, LOG)
    assert read is LogRead.READ

    # The greeting answers no caller.
    assert _parts(trace, "Hello this is the invented agent") == []
    # "Let me check" is speech inside the wait: a tool follows it.
    assert _parts(trace, "Let me check") == []
    # The answer after the tool: the log does not time it, so tools, agent speech and
    # unexplained only (caller stopped at 4.5 s, agent spoke 5.0 to 6.1 s, the tool ran
    # 6.3 to 8.8 s, the answer at 9.2 s).
    assert _parts(trace, "You are booked") == [
        (K.UNEXPLAINED, 500, None),
        (K.AGENT_SPEECH, 1100, None),
        (K.UNEXPLAINED, 200, None),
        (K.TOOL, 2500, "t1"),
        (K.UNEXPLAINED, 400, None),
    ]
    # The last answer is timed: 700 ms from the caller stopping (11.3 s) to its first
    # word (12.0 s), as speech to text, the model and the voice.
    assert _parts(trace, "Bye now") == [
        (K.SPEECH_TO_TEXT, 200, None),
        (K.MODEL, 350, None),
        (K.VOICE, 150, None),
    ]
    starts = [
        p.start_ms
        for e in trace.events
        if isinstance(e, UtteranceEvent)
        for p in e.latency or []
    ]
    assert starts == sorted(starts)


def test_a_log_with_no_latency_lines_gives_no_timed_parts() -> None:
    payload = retell_call(timeline=TIMELINE)
    trace, read = with_latency(retell_call_to_trace(payload), payload, "nothing here")
    assert read is LogRead.EMPTY
    # Tools and agent speech still come from their own timings.
    assert (K.TOOL, 2500, "t1") in _parts(trace, "You are booked")
    assert _parts(trace, "Bye now") == [(K.UNEXPLAINED, 700, None)]


# ── The pull's pass ───────────────────────────────────────────────


def _stored(
    db: Session, agent: Agent, call_id: str = "call_invented_1", later_ms: int = 0
) -> Call:
    payload = retell_call(
        call_id,
        agent_id=agent.platform_agent_id or "",
        timeline=TIMELINE,
        start_ms=START_MS + later_ms,
    )
    stored = crud.store_trace(
        session=db,
        trace=retell_call_to_trace(payload),
        agent_id=agent.id,
        company_id=agent.company_id,
        integration_id=agent.integration_id,
        raw=payload,
    )
    return stored.call


async def test_the_pass_reads_each_call_once_and_keeps_only_numbers(
    db: Session,
) -> None:
    agent = _agent(db, _person(db), "Front desk")
    first = _stored(db, agent, "call_a")
    second = _stored(db, agent, "call_b", later_ms=60_000)
    logs = AsyncMock(side_effect=[LOG, None])  # newest first: call_b, then call_a
    with patch.object(call_latency, "fetch_log", logs):
        run = await read_latency(session=db, agent_ids=[agent.id])
        again = await read_latency(session=db, agent_ids=[agent.id])

    assert run.read == 2 and run.calls == {"read": 1, "unfetched": 1}
    assert again.read == 0 and logs.await_count == 2  # each call is tried once
    db.expire_all()
    read_call = next(c for c in (first, second) if c.external_id == "call_b")
    trace = crud.get_trace(session=db, call=db.get(Call, read_call.id) or read_call)
    assert trace is not None
    assert _parts(trace, "Bye now")[0] == (K.SPEECH_TO_TEXT, 200, None)
    for call in (first, second):
        row = db.get(Call, call.id)
        assert row is not None and row.latency_read_at is not None
        assert "Latency for" not in str(row.raw)  # the log is never stored

    # Storing the call again replaces its events, so its log is read again.
    stored = _stored(db, agent, "call_b", later_ms=60_000)
    assert stored.latency_read_at is None


@respx.mock
async def test_fetching_a_log_survives_timeouts_errors_and_huge_bodies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ALLOW_PRIVATE_INTEGRATION_URLS", True)
    url = "https://logs.example.com/call.log"
    async with httpx.AsyncClient() as client:
        respx.get(url).mock(return_value=httpx.Response(200, text=LOG))
        assert await real_fetch_log(url, client) == LOG
        respx.get(url).mock(side_effect=httpx.ReadTimeout("slow"))
        assert await real_fetch_log(url, client) is None
        respx.get(url).mock(return_value=httpx.Response(404))
        assert await real_fetch_log(url, client) is None
        respx.get(url).mock(return_value=httpx.Response(200, text=""))
        assert await real_fetch_log(url, client) == ""
        respx.get(url).mock(return_value=httpx.Response(200, content=b"x" * 1_000_001))
        assert await real_fetch_log(url, client) is None
    monkeypatch.setattr(settings, "ALLOW_PRIVATE_INTEGRATION_URLS", False)
    async with httpx.AsyncClient() as client:
        assert await real_fetch_log("http://logs.example.com/call.log", client) is None


async def test_get_call_gives_each_answer_its_parts_and_the_agent_settings(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    call = _stored(db, agent)
    crud.record_component_version(
        session=db,
        agent_id=agent.id,
        company_id=agent.company_id,
        kind="agent",
        name="Invented Agent",
        ref=agent.platform_agent_id or "",
        version="7",
        fingerprint="f",
        content={"responsiveness": 0.9, "denoising_mode": "noise-cancellation"},
    )
    with patch.object(call_latency, "fetch_log", AsyncMock(return_value=LOG)):
        await read_latency(session=db, agent_ids=[agent.id])

    body = client.get(
        f"{settings.API_V1_STR}/mcp/workspaces/{user.company_id}/calls/{call.id}",
        headers=_headers(user),
    ).json()
    entries = body["data"]["entries"]
    answer = next(e for e in entries if e.get("text") == "You are booked")
    assert [p["kind"] for p in answer["latency"]] == [
        "unexplained",
        "agent_speech",
        "unexplained",
        "tool",
        "unexplained",
    ]
    tool = answer["latency"][3]
    assert (tool["tool"], tool["tool_status"], tool["duration_ms"]) == (
        "schedule_appointment",
        "ok",
        2500,
    )
    assert any("`latency`" in r for r in body["rules"])
    given = {k: v for k, v in body["data"]["turn_taking"].items() if v is not None}
    assert given == {"responsiveness": 0.9, "noise_cancellation": "noise-cancellation"}


def test_overlapping_tools_never_add_up_to_more_than_the_wait() -> None:
    timeline = [
        _said("user", "Find me a slot", 1.0),
        invocation("t1", "check_availability", "{}", time_sec=3.0),
        invocation("t2", "check_calendar", "{}", time_sec=3.5),
        result("t1", "{}", successful=True, time_sec=5.0),
        result("t2", "{}", successful=True, time_sec=5.5),
        _said("agent", "Thursday works", 6.0, 2),
    ]
    payload = retell_call(timeline=timeline)
    trace, _ = with_latency(retell_call_to_trace(payload), payload, "")
    parts = _parts(trace, "Thursday works")
    # The caller stops at 2.5 s (four words from 1.0 s); the answer comes at 6.0 s.
    assert sum(duration for _, duration, _ in parts) == 3500
    assert [kind for kind, _, _ in parts] == [
        K.UNEXPLAINED,
        K.TOOL,
        K.TOOL,
        K.UNEXPLAINED,
    ]


# ── Speech-to-speech (realtime) agents, roadmap 105.6 ─────────────

# The shape Retell logs for an agent on a speech-to-speech model: no model and voice
# of their own, one ``s2s`` time from asking the model to its first sound. The caller
# stops at 4.5 s and 8.3 s; the agent answers at 5.2 s and 12.0 s.
REALTIME_TIMELINE = [
    _said("agent", "Hello", 0.5, 0),
    _said("user", "I want to book", 3.0),
    _said("agent", "Sure Thursday works", 5.2, 1),
    _said("user", "Thanks", 8.0),
    _said("agent", "Bye now", 12.0, 3),
]
REALTIME_LOG = "\n".join(
    [
        "2026-12-07 10:00:05.000 call_invented info: Latency for response_id: 1 - "
        "e2e: 700 asr: 150 s2s: 520",
        "2026-12-07 10:00:12.000 call_invented info: Latency for response_id: 3 - "
        "e2e: 3700 asr: 300 s2s: 3350",
    ]
)


def test_a_realtime_answer_is_speech_to_text_then_the_model_with_no_voice() -> None:
    lines, read = parse_log(REALTIME_LOG)
    assert read is LogRead.READ and set(lines) == {1, 3}
    assert (lines[3].speech_to_text_ms, lines[3].model_ms, lines[3].voice_ms) == (
        300,
        3350,
        0,
    )

    payload = retell_call(
        timeline=REALTIME_TIMELINE,
        latency={"e2e": {"p50": 2200}, "asr": {"p50": 225}, "s2s": {"p50": 1935}},
    )
    trace, read = with_latency(retell_call_to_trace(payload), payload, REALTIME_LOG)
    assert read is LogRead.READ
    assert _parts(trace, "Sure Thursday works") == [
        (K.SPEECH_TO_TEXT, 150, None),
        (K.MODEL, 520, None),
        (K.UNEXPLAINED, 30, None),
    ]
    assert _parts(trace, "Bye now") == [
        (K.SPEECH_TO_TEXT, 300, None),
        (K.MODEL, 3350, None),
        (K.UNEXPLAINED, 50, None),
    ]
    # Realtime calls carry no token usage; the call's own latency is kept as sent.
    assert trace.extensions is not None
    assert "llm_token_usage" not in trace.extensions
    assert trace.extensions["latency"] == payload["latency"]

    # A slow realtime answer names the model as its cause.
    (raised,) = SLOW_RESPONSE_CHECK.run(CheckInput(trace=trace, executions=[]))
    assert (raised.key, raised.subject) == ("model", "Slow response: model")
    assert raised.detail is not None and raised.detail["parts_from"] == "platform"


def test_realtime_times_that_overlap_are_capped_at_the_wait() -> None:
    # Speech to text may run alongside the model: 340 + 590 is more than the 700 ms
    # wait, so the model gets what is left and nothing adds up past the wait.
    log = "Latency for response_id: 1 - e2e: 700 asr: 340 s2s: 590"
    payload = retell_call(timeline=REALTIME_TIMELINE[:3])
    trace, _ = with_latency(retell_call_to_trace(payload), payload, log)
    assert _parts(trace, "Sure Thursday works") == [
        (K.SPEECH_TO_TEXT, 340, None),
        (K.MODEL, 360, None),
    ]
