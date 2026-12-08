"""Stopping a test run through MCP (`plans/2026-12-08-stop-test-run.md`)."""

import asyncio
import json
import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
import respx
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models import Agent, User
from app.models.enums import RunStatus
from app.models.run import Run
from app.models.test_case_result import TestCaseResult
from app.models.test_run import RuleVerdict
from app.services import test_run as runner
from app.services.llm import LLMResponse
from app.services.usage import messages_price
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
from app.tests.api.routes.test_test_runs import (
    PLAYGROUND,
    _age,
    _agent_turn,
    _execute,
    _llm,
    _runs,
    _start,
    _verdict,
)


def _stop(
    client: TestClient, user: User, agent: Agent, run_id: str, **extra: Any
) -> Any:
    with patch("app.api.routes.mcp.launch") as launch:
        r = client.post(
            f"{_base(user, agent)}/test-runs",
            headers=_headers(user),
            json={"stop": run_id, **extra},
        )
    launch.assert_not_called()
    return r


def _calls(db: Session, run_id: str) -> list[TestCaseResult]:
    db.expire_all()
    return list(
        db.exec(
            select(TestCaseResult).where(TestCaseResult.run_id == uuid.UUID(run_id))
        ).all()
    )


def _one_at_a_time(db: Session, run_id: str) -> None:
    run = db.get(Run, uuid.UUID(run_id))
    assert run is not None and run.config is not None
    run.config = {**run.config, "concurrency": 1}
    db.add(run)
    db.commit()


def test_a_stopped_run_starts_no_call_ends_the_one_in_progress_and_keeps_the_rest(
    client: TestClient, db: Session
) -> None:
    user, agent, keys = _ready(db, client)
    _scenarios(client, user, agent, _price(keys))
    run_id = _start(client, user, agent, all=True, repeats=3).json()["data"]["run_id"]
    _one_at_a_time(db, run_id)
    stopped: list[Any] = []
    conversations = [0]

    def playground(request: httpx.Request) -> httpx.Response:
        first = not json.loads(request.content)["messages"]
        conversations[0] += first
        if conversations[0] == 1:
            return _agent_turn(request)
        # The second conversation: stopped as it starts, it goes on until the run
        # notices.
        if first and not stopped:
            stopped.append(_stop(client, user, agent, run_id))
        return httpx.Response(
            200, json={"messages": [{"role": "agent", "content": "Anything else?"}]}
        )

    async def slow_caller(*_: Any, **__: Any) -> LLMResponse:
        await asyncio.sleep(0.02)
        return _llm("How much is a cleaning?")

    judge = AsyncMock(return_value=_verdict(keys[PRICE], "passed"))
    with (
        respx.mock() as retell,
        patch.object(runner, "STOP_CHECK_SECONDS", 0.01),
        patch("app.services.user_simulator.call_llm", new=slow_caller),
        patch("app.services.rule_judge.call_llm", new=judge),
    ):
        retell.post(url__startswith=PLAYGROUND).mock(side_effect=playground)
        _execute(run_id)

    # The answer: where the run stood at the stop, and what it cost so far.
    [r] = stopped
    assert r.status_code == 200, r.text
    answer = r.json()
    data = answer["data"]
    assert data["run_id"] == run_id and data["calls"] == 3
    where = data["stopped"]
    assert (where["finished"], where["errors"]) == (1, 0)
    assert (where["ending"], where["dropped"]) == (1, 1)
    assert where["caller_messages"] >= 1
    assert where["cost_usd"] == messages_price(where["caller_messages"])
    assert any("1 call is in progress" in step for step in answer["next_steps"])
    assert any("`status_only`" in step for step in answer["next_steps"])

    # The run stays stopped after its last call ends.
    db.expire_all()
    run = db.get(Run, uuid.UUID(run_id))
    assert run is not None
    assert run.status == RunStatus.CANCELLED
    assert run.status_detail is not None and run.status_detail.startswith("Stopped by")
    assert run.completed_at is not None

    calls = _calls(db, run_id)
    finished = [c for c in calls if c.completed_at and not c.error_message]
    ended = [c for c in calls if c.error_message]
    never = [c for c in calls if c.started_at is None]
    assert (len(finished), len(ended), len(never)) == (1, 1, 1)
    # No call started after the stop; the one in progress ended at a turn, unjudged.
    assert never[0].completed_at is None
    assert ended[0].error_message == "The conversation stopped: the run was stopped"
    assert ended[0].turn_count and ended[0].turn_count > 0
    judge.assert_awaited_once()
    verdicts = db.exec(
        select(RuleVerdict).where(RuleVerdict.run_id == uuid.UUID(run_id))
    ).all()
    assert verdicts and {v.test_case_result_id for v in verdicts} == {finished[0].id}

    # Finished results stay readable.
    body = _runs(client, user, agent, run_id=run_id).json()
    detail = body["data"]["run"]
    assert detail["status"] == "cancelled"
    assert any(c["verdicts"] for c in detail["calls"])
    assert any(step.startswith("Stopped by") for step in body["next_steps"])
    status = _runs(client, user, agent, run_id=run_id, status_only="true").json()
    assert status["data"]["status"]["progress"]["running"] == 0
    assert status["next_steps"][0].startswith("Stopped by")
    assert "1 of 3 calls had finished with verdicts" in status["next_steps"][0]
    assert "1 ended without verdicts" in status["next_steps"][0]


def test_a_stop_reaches_the_process_running_the_run_through_its_row(
    client: TestClient, db: Session
) -> None:
    user, agent, keys = _ready(db, client)
    _scenarios(client, user, agent, _price(keys))
    run_id = _start(client, user, agent, all=True, repeats=3).json()["data"]["run_id"]
    _age(db, run_id, 0, RunStatus.RUNNING)
    # One call in progress in the process running it.
    first = _calls(db, run_id)[0]
    first.started_at = datetime.now(UTC)
    db.add(first)
    db.commit()

    r = _stop(client, user, agent, run_id)

    assert r.status_code == 200, r.text
    where = r.json()["data"]["stopped"]
    assert (where["finished"], where["errors"]) == (0, 0)
    assert (where["ending"], where["dropped"]) == (1, 2)
    assert where["caller_messages"] == 0 and where["cost_usd"] == 0

    # The process running it reads the row and sets the run's cancel event.
    async def check() -> bool:
        done, stopped = asyncio.Event(), asyncio.Event()
        with patch.object(runner, "STOP_CHECK_SECONDS", 0.01):
            beating = asyncio.create_task(
                runner._heartbeat(uuid.UUID(run_id), done, stopped)
            )
            await asyncio.wait_for(stopped.wait(), timeout=2)
            done.set()
            await beating
        return stopped.is_set()

    assert asyncio.run(check())

    # Its call in progress counts as running while it ends.
    status = _runs(client, user, agent, run_id=run_id, status_only="true").json()
    progress = status["data"]["status"]["progress"]
    assert (progress["running"], progress["queued"]) == (1, 0)
    assert "1 still ending" in status["next_steps"][0]

    # The run's end does not overwrite the stop.
    runner._finish(uuid.UUID(run_id), RunStatus.COMPLETED, None)
    db.expire_all()
    assert db.get(Run, uuid.UUID(run_id)).status == RunStatus.CANCELLED  # type: ignore[union-attr]


def test_a_run_stopped_before_it_started_never_starts(
    client: TestClient, db: Session
) -> None:
    user, agent, keys = _ready(db, client)
    _scenarios(client, user, agent, _price(keys))
    run_id = _start(client, user, agent, all=True, repeats=2).json()["data"]["run_id"]

    r = _stop(client, user, agent, run_id)

    assert r.status_code == 200, r.text
    assert r.json()["data"]["stopped"]["dropped"] == 2
    with respx.mock(assert_all_mocked=True):  # no request reaches Retell
        _execute(run_id)
    db.expire_all()
    assert db.get(Run, uuid.UUID(run_id)).status == RunStatus.CANCELLED  # type: ignore[union-attr]
    assert all(c.started_at is None for c in _calls(db, run_id))


def test_a_stop_is_refused_for_an_ended_run_an_unknown_one_or_with_other_inputs(
    client: TestClient, db: Session
) -> None:
    user, agent, keys = _ready(db, client)
    _scenarios(client, user, agent, _price(keys))
    run_id = _start(client, user, agent, all=True, repeats=1).json()["data"]["run_id"]

    mixed = _stop(client, user, agent, run_id, set="smoke", repeats=2)
    assert mixed.status_code == 422, mixed.text
    assert "`set`, `repeats`" in mixed.json()["detail"]["error"]

    unknown = _stop(client, user, agent, str(uuid.uuid4()))
    assert unknown.status_code == 404, unknown.text

    for status in (RunStatus.COMPLETED, RunStatus.FAILED):
        _age(db, run_id, 0, status)
        ended = _stop(client, user, agent, run_id)
        assert ended.status_code == 409, ended.text
        assert ended.json()["detail"]["error"] == (
            f"The run has already ended: it is {status.value}"
        )
    db.expire_all()
    assert db.get(Run, uuid.UUID(run_id)).status == RunStatus.FAILED  # type: ignore[union-attr]

    # Stopped twice: the second is refused.
    _age(db, run_id, 0, RunStatus.RUNNING)
    assert _stop(client, user, agent, run_id).status_code == 200
    again = _stop(client, user, agent, run_id)
    assert again.status_code == 409
    assert "cancelled" in again.json()["detail"]["error"]


def test_another_agents_run_is_not_found(client: TestClient, db: Session) -> None:
    user, agent, keys = _ready(db, client)
    _scenarios(client, user, agent, _price(keys))
    run_id = _start(client, user, agent, all=True, repeats=1).json()["data"]["run_id"]
    other, other_agent, other_keys = _ready(db, client)
    _scenarios(client, other, other_agent, _price(other_keys))

    r = _stop(client, other, other_agent, run_id)

    assert r.status_code == 404, r.text
    db.expire_all()
    run = db.get(Run, uuid.UUID(run_id))
    assert run is not None and run.status == RunStatus.PENDING
