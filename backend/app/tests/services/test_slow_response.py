"""The slow response check on invented calls: when an answer is slow, when it is
excused, what its cause is, and how the screens and MCP show it (plan
`plans/2026-11-28-slow-response.md`)."""

import time
from datetime import UTC, datetime
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import crud
from app.core.config import settings
from app.models import Agent
from app.models.check import Issue
from app.models.enums import LatencyPartKind, Speaker, ToolCallStatus
from app.models.trace import LatencyPart, ToolCallEvent, Trace, UtteranceEvent
from app.services.call_screen import call_screen
from app.services.checks.base import CheckInput
from app.services.checks.code.slow_response import SLOW_RESPONSE, SLOW_RESPONSE_CHECK
from app.services.checks.engine import check_call_safely
from app.services.issue_page import issue_page
from app.services.mappings.retell import retell_call_to_trace
from app.tests.api.routes.test_mcp_issues import (  # noqa: F401
    _agent,
    _headers,
    _person,
    _settings,
)
from app.tests.utils.retell_payloads import invocation, result, retell_call, speech

K = LatencyPartKind


def _say(
    id: str,
    speaker: Speaker,
    start: int,
    end: int,
    text: str = "Words",
    parts: Any = None,
) -> UtteranceEvent:
    return UtteranceEvent(
        id=id,
        speaker=speaker,
        text=text,
        start_ms=start,
        end_ms=end,
        latency=[LatencyPart(**p) for p in parts] if parts else None,
    )


def _tool(
    id: str, start: int, end: int, name: str = "schedule_appointment"
) -> ToolCallEvent:
    return ToolCallEvent(
        id=id, name=name, start_ms=start, end_ms=end, status=ToolCallStatus.OK
    )


def _run(*events: Any) -> list[Any]:
    trace = Trace(
        provider="invented",
        external_id="c",
        started_at=datetime.now(UTC),
        events=list(events),
    )
    return SLOW_RESPONSE_CHECK.run(CheckInput(trace=trace, executions=[]))


def _p(kind: K, ms: int, tool: str | None = None) -> dict[str, Any]:
    return {"kind": kind, "duration_ms": ms, "tool_call": tool}


def test_the_longest_part_names_the_cause() -> None:
    (raised,) = _run(
        _say("c1", Speaker.CALLER, 0, 1000),
        _tool("t1", 2900, 6800),
        _say(
            "a1",
            Speaker.AGENT,
            8400,
            9000,
            parts=[
                _p(K.SPEECH_TO_TEXT, 700),
                _p(K.MODEL, 1200),
                _p(K.TOOL, 3900, "t1"),
                _p(K.MODEL, 1400),
                _p(K.VOICE, 200),
            ],
        ),
    )
    assert (raised.key, raised.subject, raised.event_ids) == (
        "tool:schedule_appointment",
        "Slow response: schedule_appointment",
        ("c1", "a1"),
    )
    assert raised.detail["silence_ms"] == 7400
    assert raised.detail["parts_from"] == "platform"
    assert [p["kind"] for p in raised.detail["parts"]] == [
        "speech_to_text",
        "model",
        "tool",
        "model",
        "voice",
    ]
    assert raised.detail["parts"][2]["tool"] == "schedule_appointment"
    assert raised.detail["parts"][2]["status"] == "ok"


def test_the_model_summed_over_the_wait_can_be_the_cause() -> None:
    # Speech inside the wait ends the silence at 3.5 s; the bar runs to the answer.
    (raised,) = _run(
        _say("c1", Speaker.CALLER, 0, 1000),
        _say("a0", Speaker.AGENT, 4500, 6100, "Let me check that for you"),
        _tool("t1", 6100, 8800, "get_availability"),
        _say(
            "a1",
            Speaker.AGENT,
            10900,
            12000,
            parts=[
                _p(K.SPEECH_TO_TEXT, 700),
                _p(K.MODEL, 2800),
                _p(K.AGENT_SPEECH, 1600),
                _p(K.TOOL, 2700, "t1"),
                _p(K.MODEL, 900),
                _p(K.VOICE, 200),
            ],
        ),
    )
    assert (raised.key, raised.subject) == ("model", "Slow response: model")
    assert (raised.detail["silence_ms"], raised.detail["wait_ms"]) == (3500, 9900)
    assert raised.detail["tools"] == ["get_availability"]


def test_unexplained_time_longer_than_any_part_is_cause_unknown() -> None:
    (raised,) = _run(
        _say("c1", Speaker.CALLER, 0, 1000),
        _tool("t1", 1000, 1800, "technician_notification"),
        _say(
            "a1",
            Speaker.AGENT,
            12000,
            13000,
            parts=[
                _p(K.TOOL, 800, "t1"),
                _p(K.UNEXPLAINED, 10200),
            ],
        ),
    )
    assert (raised.key, raised.subject) == ("unknown", "Slow response: cause unknown")
    assert raised.detail["tools"] == ["technician_notification"]


def test_with_no_parts_the_tools_are_drawn_from_their_timestamps() -> None:
    (raised,) = _run(
        _say("c1", Speaker.CALLER, 0, 1000),
        _tool("t1", 2000, 4500),
        _say("a1", Speaker.AGENT, 6000, 7000),
    )
    assert raised.key == "unknown"
    assert raised.detail["parts_from"] == "timings"
    assert [(p["kind"], p["ms"]) for p in raised.detail["parts"]] == [
        ("unexplained", 1000),
        ("tool", 2500),
        ("unexplained", 1500),
    ]


def test_quick_answers_waits_announced_and_silence_after_the_agent_are_not_slow() -> (
    None
):
    # 2.9 s is not slow.
    assert (
        _run(_say("c1", Speaker.CALLER, 0, 1000), _say("a1", Speaker.AGENT, 3900, 4500))
        == []
    )
    # The agent asked the caller to wait.
    assert (
        _run(
            _say("a0", Speaker.AGENT, 0, 900, "One moment while I look that up"),
            _say("c1", Speaker.CALLER, 1000, 1500, "Sure"),
            _say("a1", Speaker.AGENT, 9000, 9500),
        )
        == []
    )
    # Silence after the agent's own words is the caller's.
    assert (
        _run(
            _say("a0", Speaker.AGENT, 0, 900, "Anything else?"),
            _say("a1", Speaker.AGENT, 9000, 9500, "Are you still there?"),
        )
        == []
    )


def test_a_word_said_while_the_agent_talks_opens_no_wait() -> None:
    assert (
        _run(
            _say("a0", Speaker.AGENT, 0, 10000, "A long explanation"),
            _say("c1", Speaker.CALLER, 4000, 4500, "yeah"),
            _say("a1", Speaker.AGENT, 11000, 12000),
        )
        == []
    )


def test_each_slow_answer_is_its_own_finding() -> None:
    raised = _run(
        _say("c1", Speaker.CALLER, 0, 1000),
        _say("a1", Speaker.AGENT, 5000, 6000),
        _say("c2", Speaker.CALLER, 7000, 8000),
        _say("a2", Speaker.AGENT, 13000, 14000),
    )
    assert [r.event_ids for r in raised] == [("c1", "a1"), ("c2", "a2")]


# ── Through the engine, the screens and MCP ───────────────────────


def _stored_call(db: Session, agent: Agent) -> Any:
    payload = retell_call(
        agent_id=agent.platform_agent_id or "",
        # Within the issue page's last 30 days.
        start_ms=int(time.time() * 1000) - 600_000,
        timeline=[
            speech("agent", "Hello how can I help", 0.5),
            speech("user", "I want to book", 3.0),
            invocation("t1", "schedule_appointment", "{}", time_sec=5.0),
            result("t1", '{"status": "booked"}', successful=True, time_sec=7.0),
            speech("agent", "You are booked", 9.5),
        ],
    )
    stored = crud.store_trace(
        session=db,
        trace=retell_call_to_trace(payload),
        agent_id=agent.id,
        company_id=agent.company_id,
        integration_id=agent.integration_id,
        raw=payload,
    )
    check_call_safely(session=db, call=stored.call)
    return stored.call


def test_the_screens_and_mcp_show_the_wait(client: TestClient, db: Session) -> None:
    user = _person(db)
    agent = _agent(db, user, "Front desk")
    call = _stored_call(db, agent)

    screen = call_screen(session=db, call=call)
    assert screen is not None
    (slow,) = (f for f in screen.findings if f.slow is not None)
    assert slow.severity == "critical"
    assert slow.text == "Slow response: cause unknown"
    assert slow.slow is not None and slow.slow.silence_ms == 5000
    assert [p.kind.value for p in slow.slow.parts] == [
        "unexplained",
        "tool",
        "unexplained",
    ]
    assert len(slow.entry_indexes) == 2

    issue = db.exec(
        select(Issue).where(
            Issue.agent_id == agent.id, Issue.check_type == SLOW_RESPONSE
        )
    ).one()
    page = issue_page(
        session=db, issue=issue, summary=crud.summarise_issue(session=db, issue=issue)
    )
    (affected,) = page.affected_calls
    assert affected.slow is not None and affected.slow.silence_ms == 5000

    body = client.get(
        f"{settings.API_V1_STR}/mcp/workspaces/{user.company_id}/issues/{issue.id}",
        headers=_headers(user),
    ).json()
    assert any("turn-taking settings" in s for s in body["next_steps"])
    assert any("found by a rule in code" in r for r in body["rules"])
    detail = client.get(
        f"{settings.API_V1_STR}/mcp/workspaces/{user.company_id}/calls/{call.id}",
        headers=_headers(user),
    ).json()["data"]
    (found,) = (f for f in detail["findings"] if f["slow"])
    assert found["slow"]["tools"] == ["schedule_appointment"]
