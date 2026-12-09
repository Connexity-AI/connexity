"""Open Retell playground requests are capped per connection, shared by every run,
workspace and backend instance (`plans/2026-12-09-retell-open-requests-cap.md`)."""

import asyncio
import hashlib
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlmodel import Session, col, delete, func, select

from app.core.config import settings
from app.models.retell_slot import RetellRequestSlot
from app.models.test_case_result import TestCaseResult
from app.services import retell
from app.services import test_run as runner
from app.services.retell import (
    PLAYGROUND_CAP,
    PLAYGROUND_STOP,
    PLAYGROUND_THROTTLED,
    OpenRequestCap,
    RetellAgentPlaygroundCompletionResult,
)
from app.tests.api.routes.test_mcp_issues import (  # noqa: F401
    _settings,  # the autouse fixture that sets an encryption key
)
from app.tests.api.routes.test_scenarios import (
    PRICE,
    _price,
    _ready,
    _scenarios,
)
from app.tests.api.routes.test_test_runs import (  # noqa: F401
    PLAYGROUND,
    _start,
    _tested_version,
    _verdict,
    caller,  # the simulated caller's fixture
)

KEY = "invented-retell-key"
OTHER_KEY = "another-invented-retell-key"
OPEN = 2


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


@pytest.fixture
def cap(db: Session) -> Iterator[None]:
    """The cap on, at 2 per connection, looking for a free slot often; retries do not
    back off."""
    PLAYGROUND_CAP._seeded.clear()
    with (
        patch.object(PLAYGROUND_CAP, "enabled", True),
        patch.object(OpenRequestCap, "POLL_SECONDS", (0.005, 0.01)),
        patch.object(settings, "RETELL_PLAYGROUND_OPEN", OPEN),
        patch.object(retell, "_RETELL_PLAYGROUND_BACKOFF_SECONDS", (0.0, 0.0, 0.0)),
    ):
        yield
    db.execute(delete(RetellRequestSlot))
    db.commit()
    PLAYGROUND_CAP._seeded.clear()


def _ask(key: str = KEY) -> "asyncio.Future[RetellAgentPlaygroundCompletionResult]":
    return asyncio.ensure_future(
        retell.create_retell_agent_playground_completion(
            api_key=key, retell_agent_id="agent_x", messages=[]
        )
    )


def _hi() -> httpx.Response:
    return httpx.Response(200, json={"messages": [{"role": "agent", "content": "Hi."}]})


class _Open:
    """Retell, answering after ``delay`` seconds and counting requests open at once."""

    def __init__(self, delay: float) -> None:
        self.delay = delay
        self.now = 0
        self.most = 0

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.now += 1
        self.most = max(self.most, self.now)
        try:
            await asyncio.sleep(self.delay)
        finally:
            self.now -= 1
        return _hi()


def _hold(db: Session, key: str, until: datetime) -> None:
    """Every slot of ``key`` taken by another server, until ``until``."""
    for n in range(OPEN):
        db.merge(
            RetellRequestSlot(
                key_hash=_hash(key), slot=n, held_until=until, holder="other-server"
            )
        )
    db.commit()


def _held(db: Session, key: str) -> list[int]:
    db.expire_all()
    return list(
        db.exec(
            select(col(RetellRequestSlot.slot)).where(
                col(RetellRequestSlot.key_hash) == _hash(key),
                col(RetellRequestSlot.held_until) > func.now(),
            )
        ).all()
    )


@pytest.mark.usefixtures("cap")
def test_no_more_than_the_cap_are_open_at_once_and_the_rest_wait_their_turn() -> None:
    retell_ = _Open(delay=0.05)

    async def run() -> list[RetellAgentPlaygroundCompletionResult]:
        with respx.mock() as mock:
            mock.post(url__startswith=PLAYGROUND).mock(side_effect=retell_)
            return list(await asyncio.gather(*(_ask() for _ in range(8))))

    results = asyncio.run(run())

    assert all(r.success for r in results)
    assert retell_.most == OPEN
    # Some waited for a slot; the wait is reported apart from Retell's own time.
    assert max(r.queued_ms for r in results) >= 50
    assert all(r.latency_ms is not None and r.latency_ms < 1000 for r in results)


@pytest.mark.usefixtures("cap")
def test_another_servers_slots_count_and_another_key_has_its_own(
    db: Session,
) -> None:
    _hold(db, KEY, datetime.now(UTC) + timedelta(seconds=60))

    async def run() -> None:
        with respx.mock() as mock:
            mock.post(url__startswith=PLAYGROUND).mock(side_effect=lambda _: _hi())
            # Another connection goes straight through.
            assert (await _ask(OTHER_KEY)).success
            waiting = _ask(KEY)
            await asyncio.sleep(0.2)
            assert not waiting.done() and mock.calls.call_count == 1
            # The other server answers: its slot is free again, and the request goes.
            _release(db, KEY, slot=0)
            result = await asyncio.wait_for(waiting, timeout=5)
            assert result.success and result.queued_ms >= 200

    asyncio.run(run())
    assert _held(db, KEY) == [1]


def _release(db: Session, key: str, slot: int) -> None:
    row = db.get(RetellRequestSlot, (_hash(key), slot))
    assert row is not None
    row.held_until = None
    row.holder = None
    db.add(row)
    db.commit()


@pytest.mark.usefixtures("cap")
def test_a_slot_held_by_a_server_that_died_frees_itself(db: Session) -> None:
    _hold(db, KEY, datetime.now(UTC) - timedelta(seconds=1))

    async def run() -> RetellAgentPlaygroundCompletionResult:
        with respx.mock() as mock:
            mock.post(url__startswith=PLAYGROUND).mock(side_effect=lambda _: _hi())
            return await asyncio.wait_for(_ask(), timeout=5)

    assert asyncio.run(run()).success
    assert _held(db, KEY) == []


@pytest.mark.usefixtures("cap")
@pytest.mark.parametrize(
    "answers",
    [
        pytest.param([_hi()], id="answered"),
        pytest.param([httpx.Response(429), _hi()], id="refused-then-answered"),
        pytest.param([httpx.Response(500)] * 4, id="server-error"),
        pytest.param([httpx.ConnectError("down")] * 4, id="network-error"),
        pytest.param([httpx.Response(400, json={"error": "bad"})], id="rejected"),
    ],
)
def test_a_slot_is_always_given_back(
    db: Session, answers: list[httpx.Response | Exception]
) -> None:
    throttled = [0]

    async def run() -> None:
        PLAYGROUND_THROTTLED.set(throttled)
        with respx.mock() as mock:
            mock.post(url__startswith=PLAYGROUND).mock(side_effect=answers)
            await _ask()

    asyncio.run(run())

    assert _held(db, KEY) == []
    # A refusal that still comes is retried and counted.
    assert throttled[0] == sum(
        1 for a in answers if isinstance(a, httpx.Response) and a.status_code == 429
    )


@pytest.mark.provider_versions
@pytest.mark.usefixtures("cap", "caller")
def test_two_runs_of_25_calls_share_the_cap_and_lose_no_call_to_waiting(
    client: TestClient, db: Session
) -> None:
    user, agent, keys = _ready(db, client)
    _scenarios(
        client,
        user,
        agent,
        *(_price(keys, name=f"Price pushback {n}") for n in range(5)),
    )
    # Every call waits far longer for its slots than this limit, set as the runs
    # start; only its own conversation counts toward it.
    with patch.object(runner, "CONVERSATION_CAP_MS", 2000):
        runs = [
            _start(client, user, agent, repeats=5, all=True).json()["data"]["run_id"]
            for _ in range(2)
        ]
    retell_ = _Open(delay=0.05)

    async def agent_turn(request: httpx.Request) -> httpx.Response:
        await retell_(request)
        said = json.loads(request.content)["messages"]
        if not said:
            return httpx.Response(
                200, json={"messages": [{"role": "agent", "content": "Hello."}]}
            )
        replies = sum(1 for m in said if m["role"] == "user")
        return httpx.Response(
            200,
            json={
                "messages": [
                    {"role": "agent", "content": "A cleaning costs 80 dollars."}
                ],
                "call_ended": replies >= 3,
            },
        )

    async def both() -> None:
        await asyncio.gather(*(runner.execute_run(uuid.UUID(r)) for r in runs))

    judge = AsyncMock(return_value=_verdict(keys[PRICE], "passed"))
    with (
        respx.mock() as mock,
        patch("app.services.rule_judge.call_llm", new=judge),
    ):
        mock.post(url__startswith=PLAYGROUND).mock(side_effect=agent_turn)
        _tested_version(mock, 15)
        asyncio.run(both())

    assert retell_.most == OPEN
    db.expire_all()
    calls = db.exec(
        select(TestCaseResult).where(
            col(TestCaseResult.run_id).in_([uuid.UUID(r) for r in runs])
        )
    ).all()
    assert len(calls) == 50
    assert [c.error_message for c in calls if c.error_message] == []
    timings = [t for t in (runner.call_timing(c) for c in calls) if t is not None]
    assert len(timings) == 50
    # The wait shows as Connexity's own time, never as the agent's: 4 answers of 50 ms
    # a call, against seconds of waiting for 2 slots shared by 50 conversations.
    assert sum(t.agent_s for t in timings) * 5 < sum(t.server_s for t in timings)
    held = db.exec(
        select(RetellRequestSlot).where(col(RetellRequestSlot.held_until).is_not(None))
    ).all()
    assert held == []


@pytest.mark.usefixtures("cap")
def test_a_request_waiting_when_its_run_is_stopped_gives_up_and_sends_nothing(
    db: Session,
) -> None:
    _hold(db, KEY, datetime.now(UTC) + timedelta(seconds=60))
    stop = asyncio.Event()

    async def run() -> RetellAgentPlaygroundCompletionResult:
        PLAYGROUND_STOP.set(stop)
        with respx.mock(assert_all_called=False) as mock:
            route = mock.post(url__startswith=PLAYGROUND).mock(
                side_effect=lambda _: _hi()
            )
            waiting = _ask()
            await asyncio.sleep(0.1)
            stop.set()
            result = await asyncio.wait_for(waiting, timeout=5)
            assert route.call_count == 0
            return result

    result = asyncio.run(run())
    assert result.stopped and not result.success
    assert _held(db, KEY) == [0, 1]  # the other server's, untouched


@pytest.mark.usefixtures("cap")
def test_slots_removed_while_running_are_made_again(db: Session) -> None:
    async def run() -> None:
        with respx.mock() as mock:
            mock.post(url__startswith=PLAYGROUND).mock(side_effect=lambda _: _hi())
            assert (await _ask()).success
            db.execute(delete(RetellRequestSlot))
            db.commit()
            assert (await asyncio.wait_for(_ask(), timeout=5)).success

    asyncio.run(run())


@pytest.mark.usefixtures("cap")
def test_a_request_that_takes_too_long_is_cut_and_its_slot_given_back(
    db: Session,
) -> None:
    slow = _Open(delay=1.0)

    async def run() -> RetellAgentPlaygroundCompletionResult:
        # Respx does not record a request cut while it waits for the answer.
        with (
            respx.mock(assert_all_called=False) as mock,
            patch.object(retell, "_RETELL_PLAYGROUND_REQUEST_SECONDS", 0.05),
        ):
            mock.post(url__startswith=PLAYGROUND).mock(side_effect=slow)
            return await asyncio.wait_for(_ask(), timeout=5)

    result = asyncio.run(run())
    # Sent, cut and retried, one at a time.
    assert slow.most == 1 and slow.now == 0
    assert not result.success
    assert result.error_message is not None and "no answer within" in (
        result.error_message
    )
    assert _held(db, KEY) == []
