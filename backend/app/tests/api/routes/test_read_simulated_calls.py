"""The assistant reads a simulated call's transcript
(`plans/2026-12-08-read-simulated-calls.md`)."""

import uuid
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
import respx
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models import Agent, User
from app.models.enums import RuleOutcome, VerdictMark
from app.models.test_case_result import TestCaseResult
from app.models.test_run import RuleVerdict
from app.tests.api.routes.test_mcp_issues import (  # noqa: F401
    _headers,
    _settings,  # the autouse fixture that sets an encryption key
)
from app.tests.api.routes.test_scenarios import (
    PRICE,
    _base,
    _price,
    _ready,
    _scenarios,
)
from app.tests.api.routes.test_test_runs import (  # noqa: F401
    PLAYGROUND,
    _agent_turn,
    _execute,
    _runs,
    _start,
    _verdict,
    caller,  # the simulated caller's fixture
)

# The simulated caller is stood in for every test here.
pytestmark = pytest.mark.usefixtures("caller")


def _calls_url(user: User, agent: Agent) -> str:
    return _base(user, agent).split("/agents/")[0] + "/calls"


def _read(client: TestClient, user: User, agent: Agent, **params: Any) -> Any:
    return client.get(
        f"{_calls_url(user, agent)}/read", headers=_headers(user), params=params
    )


def _run(client: TestClient, db: Session) -> tuple[User, Agent, str, dict[str, str]]:
    """A finished run of three calls: one fails the price rule, one passes, and one
    fails it on a turn after a default fake, which is not evidence."""
    user, agent, keys = _ready(db, client)
    _scenarios(client, user, agent, _price(keys))
    run_id = _start(client, user, agent, all=True, repeats=3).json()["data"]["run_id"]
    judge = AsyncMock(
        side_effect=[
            _verdict(keys[PRICE], "failed"),
            _verdict(keys[PRICE], "passed"),
            _verdict(keys[PRICE], "failed", turns=[5]),
        ]
    )
    with (
        respx.mock() as retell,
        patch("app.services.rule_judge.call_llm", new=judge),
        patch("app.services.test_run.check_simulated", return_value=[]),
    ):
        retell.post(url__startswith=PLAYGROUND).mock(side_effect=_agent_turn)
        _execute(run_id)
    return user, agent, run_id, keys


def test_a_runs_calls_are_read_in_full_page_by_page(
    client: TestClient, db: Session
) -> None:
    user, agent, run_id, keys = _run(client, db)

    r = _read(client, user, agent, test_run_id=run_id)

    assert r.status_code == 200, r.text
    body = r.json()
    calls = body["data"]["calls"]
    assert body["data"]["matching"] == 3 and len(calls) == 3
    assert body["next_cursor"] is None
    # In the order they were made: the scenario's repeats in turn.
    assert [c["simulated"]["repeat"] for c in calls] == [1, 2, 3]
    for call in calls:
        assert call["simulated"]["run_id"] == run_id
        assert call["simulated"]["scenario_name"] == "Price pushback"
        assert call["conversation"] and "caller_last_four" in call
        assert call["caller_last_four"] is None
        [verdict] = call["simulated"]["verdicts"]
        assert verdict["key"] == keys[PRICE] and verdict["text"]
        # A verdict's turns are positions in its call's conversation.
        for at in verdict["turns"]:
            assert 0 <= at < len(call["conversation"])
    outcomes = sorted(
        (
            c["simulated"]["verdicts"][0]["outcome"],
            c["simulated"]["verdicts"][0]["mark"] or "",
        )
        for c in calls
    )
    assert outcomes == [
        ("failed", ""),
        ("failed", VerdictMark.DEFAULT_FAKE.value),
        ("passed", ""),
    ]
    assert any("`get_call`" in step for step in body["next_steps"])

    # One call a page: the cursor walks the run in the same order.
    seen: list[str] = []
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {"test_run_id": run_id, "limit": 1}
        if cursor:
            params["cursor"] = cursor
        page = _read(client, user, agent, **params).json()
        seen += [c["id"] for c in page["data"]["calls"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == [c["id"] for c in calls]


def test_failed_only_reads_the_calls_where_a_rule_failed(
    client: TestClient, db: Session
) -> None:
    user, agent, run_id, _keys = _run(client, db)

    body = _read(client, user, agent, test_run_id=run_id, failed_only="true").json()

    [call] = body["data"]["calls"]
    assert body["data"]["matching"] == 1
    [verdict] = call["simulated"]["verdicts"]
    assert (verdict["outcome"], verdict["mark"]) == ("failed", None)
    verdict_row = db.exec(
        select(RuleVerdict).where(
            RuleVerdict.test_case_result_id == uuid.UUID(call["id"])
        )
    ).one()
    assert verdict_row.outcome is RuleOutcome.FAILED

    # A code check's finding also counts as a failure.
    passed = next(
        c
        for c in _read(client, user, agent, test_run_id=run_id).json()["data"]["calls"]
        if c["simulated"]["verdicts"][0]["outcome"] == "passed"
    )
    stored = db.get(TestCaseResult, uuid.UUID(passed["id"]))
    assert stored is not None
    stored.check_findings = [
        {
            "check_type": "tool_call_failed",
            "check_version": 1,
            "key": "book_slot",
            "kind": "code_based",
            "mode": "fails",
            "event_ids": [],
        }
    ]
    db.add(stored)
    db.commit()
    again = _read(client, user, agent, test_run_id=run_id, failed_only="true").json()
    assert again["data"]["matching"] == 2


def test_get_call_reads_one_simulated_call(client: TestClient, db: Session) -> None:
    user, agent, run_id, _keys = _run(client, db)
    detail = _runs(client, user, agent, run_id=run_id).json()["data"]["run"]
    failed = next(
        c
        for c in detail["calls"]
        if any(v["outcome"] == "failed" for v in c["verdicts"])
    )

    r = client.get(f"{_calls_url(user, agent)}/{failed['id']}", headers=_headers(user))

    assert r.status_code == 200, r.text
    body = r.json()
    simulated = body["data"]["simulated"]
    assert simulated["run_id"] == run_id
    assert simulated["scenario_name"] == "Price pushback"
    assert body["data"]["entries"]
    for verdict in simulated["verdicts"]:
        for at in verdict["entry_indexes"]:
            assert 0 <= at < len(body["data"]["entries"])
    assert body["guide"].endswith("scenarios")
    assert any("A simulated call" in rule for rule in body["rules"])
    assert any(f"test_run_id {run_id}" in step for step in body["next_steps"])


def test_get_test_runs_points_at_the_failing_transcripts(
    client: TestClient, db: Session
) -> None:
    user, agent, run_id, _keys = _run(client, db)

    steps = _runs(client, user, agent, run_id=run_id).json()["next_steps"]

    assert any(
        f"`read_calls` with test_run_id {run_id} and `failed_only`" in step
        for step in steps
    )


def test_a_run_or_call_of_another_workspace_is_not_found(
    client: TestClient, db: Session
) -> None:
    user, agent, run_id, _keys = _run(client, db)
    call_id = _read(client, user, agent, test_run_id=run_id).json()["data"]["calls"][0][
        "id"
    ]
    other, other_agent, _ = _ready(db, client)
    assert other.company_id != user.company_id

    run = _read(client, other, other_agent, test_run_id=run_id)
    assert run.status_code == 404, run.text
    assert run.json()["detail"]["error"] == "Run not found in this workspace"
    call = client.get(
        f"{_calls_url(other, other_agent)}/{call_id}", headers=_headers(other)
    )
    assert call.status_code == 404, call.text


def test_real_call_filters_and_failed_only_alone_are_refused(
    client: TestClient, db: Session
) -> None:
    user, agent, run_id, _keys = _run(client, db)

    mixed = _read(client, user, agent, test_run_id=run_id, period="7d", result="failed")
    assert mixed.status_code == 422, mixed.text
    assert mixed.json()["detail"]["error"].startswith("`result`, `period`")

    alone = _read(client, user, agent, failed_only="true")
    assert alone.status_code == 422, alone.text
    assert "`test_run_id`" in alone.json()["detail"]["error"]

    elsewhere = _read(
        client, user, agent, test_run_id=run_id, agent_id=str(uuid.uuid4())
    )
    assert elsewhere.status_code == 422, elsewhere.text

    # With its own agent, the run is read.
    own = _read(client, user, agent, test_run_id=run_id, agent_id=str(agent.id))
    assert own.status_code == 200, own.text


def test_real_calls_never_include_simulated_ones(
    client: TestClient, db: Session
) -> None:
    user, agent, run_id, _keys = _run(client, db)
    simulated = {
        c["id"]
        for c in _read(client, user, agent, test_run_id=run_id).json()["data"]["calls"]
    }

    body = _read(client, user, agent, agent_id=str(agent.id)).json()

    real = body["data"]["calls"]
    assert len(simulated) == 3
    assert not simulated & {c["id"] for c in real}
    assert all(c["simulated"] is None for c in real)
    assert body["data"]["matching"] == len(real)
