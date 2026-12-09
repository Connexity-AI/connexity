import asyncio
import hashlib
import logging
import random
import time
import uuid
import weakref
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta
from typing import Any, Literal

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, col, select

from app.core.config import settings
from app.core.db import engine
from app.models.retell_slot import RetellRequestSlot

logger = logging.getLogger(__name__)

_RETELL_PLAYGROUND_MAX_ATTEMPTS = 4

# A caller that wants to know how often Retell throttled it sets a one-item list here;
# each "too many requests" answer from the playground adds one. Per task, so calls
# running side by side count their own.
PLAYGROUND_THROTTLED: ContextVar[list[int] | None] = ContextVar(
    "retell_playground_throttled", default=None
)
_RETELL_PLAYGROUND_BACKOFF_SECONDS = (1.0, 2.0, 4.0)
# The most one playground request may take, well inside a slot's lease.
_RETELL_PLAYGROUND_REQUEST_SECONDS = 30.0

# A run sets its stop here; a request still waiting for a slot gives up when it is set.
PLAYGROUND_STOP: ContextVar[asyncio.Event | None] = ContextVar(
    "retell_playground_stop", default=None
)


class PlaygroundStopped(Exception):
    """The run was stopped while its request waited for a slot."""


class OpenRequestCap:
    """At most ``RETELL_PLAYGROUND_OPEN`` playground requests per Retell connection
    are waiting for an answer at any moment; the next waits here until one is answered
    (Dmytro, 2026-12-09, replacing a start rate of 8 per 2 seconds: Retell refused in
    step with how many requests were open, not with how fast they started).

    The count is held in the database, one row per slot, so every run, every workspace
    on the same key and every backend instance share it. A connection is its API key;
    only the key's hash is stored. A slot is leased: one held by a process that died
    frees itself after ``LEASE_SECONDS``. Within a process requests queue on a
    semaphore first, so only as many as the cap ever look in the database, and they
    look from a worker thread, never blocking the event loop.
    """

    LEASE_SECONDS = 60.0
    # How long a waiting request sleeps before it looks again, jittered so waiters
    # do not all look at once.
    POLL_SECONDS = (0.2, 0.6)

    def __init__(self) -> None:
        self.enabled = True
        self._seeded: set[tuple[str, int]] = set()
        self._local: weakref.WeakKeyDictionary[
            asyncio.AbstractEventLoop, dict[tuple[str, int], asyncio.Semaphore]
        ] = weakref.WeakKeyDictionary()

    @asynccontextmanager
    async def slot(self, api_key: str) -> AsyncIterator[float]:
        """Hold one slot of ``api_key``'s connection; yields the seconds spent waiting.

        Raises ``PlaygroundStopped`` when the run (``PLAYGROUND_STOP``) is stopped
        before a slot is free."""
        if not self.enabled:
            yield 0.0
            return
        key_hash = hashlib.sha256(api_key.encode()).hexdigest()
        holder = uuid.uuid4().hex
        limit = settings.RETELL_PLAYGROUND_OPEN
        stop = PLAYGROUND_STOP.get()
        began = time.perf_counter()
        local = self._semaphore(key_hash, limit)
        async with local:
            while True:
                if stop is not None and stop.is_set():
                    raise PlaygroundStopped
                taken = await asyncio.to_thread(self._take, key_hash, holder, limit)
                if taken is not None:
                    break
                await asyncio.sleep(random.uniform(*self.POLL_SECONDS))
            try:
                yield time.perf_counter() - began
            finally:
                await asyncio.to_thread(self._give_back, key_hash, taken, holder)

    def _semaphore(self, key_hash: str, limit: int) -> asyncio.Semaphore:
        per_loop = self._local.setdefault(asyncio.get_running_loop(), {})
        return per_loop.setdefault((key_hash, limit), asyncio.Semaphore(limit))

    def _take(self, key_hash: str, holder: str, limit: int) -> int | None:
        try:
            with Session(engine) as session:
                if (key_hash, limit) not in self._seeded:
                    session.execute(
                        pg_insert(RetellRequestSlot)
                        .values(
                            [{"key_hash": key_hash, "slot": n} for n in range(limit)]
                        )
                        .on_conflict_do_nothing()
                    )
                    session.commit()
                    self._seeded.add((key_hash, limit))
                # Slots above the setting are left alone, so lowering it takes effect.
                free = (
                    select(col(RetellRequestSlot.slot))
                    .where(
                        col(RetellRequestSlot.key_hash) == key_hash,
                        col(RetellRequestSlot.slot) < limit,
                        or_(
                            col(RetellRequestSlot.held_until).is_(None),
                            col(RetellRequestSlot.held_until) < func.now(),
                        ),
                    )
                    .order_by(col(RetellRequestSlot.slot))
                    .limit(1)
                    .with_for_update(skip_locked=True)
                    .scalar_subquery()
                )
                taken = session.execute(
                    update(RetellRequestSlot)
                    .where(
                        col(RetellRequestSlot.key_hash) == key_hash,
                        col(RetellRequestSlot.slot) == free,
                    )
                    .values(
                        held_until=func.now() + timedelta(seconds=self.LEASE_SECONDS),
                        holder=holder,
                    )
                    .returning(col(RetellRequestSlot.slot))
                ).scalar_one_or_none()
                session.commit()
        except SQLAlchemyError:
            logger.warning("Could not take a Retell request slot", exc_info=True)
            taken = None
        if taken is None:
            # Seed again on the next look, in case the rows were removed.
            self._seeded.discard((key_hash, limit))
        return taken

    def _give_back(self, key_hash: str, slot: int, holder: str) -> None:
        try:
            with Session(engine) as session:
                session.execute(
                    update(RetellRequestSlot)
                    .where(
                        col(RetellRequestSlot.key_hash) == key_hash,
                        col(RetellRequestSlot.slot) == slot,
                        col(RetellRequestSlot.holder) == holder,
                    )
                    .values(held_until=None, holder=None)
                )
                session.commit()
        except SQLAlchemyError:
            # Its lease frees it.
            logger.warning("Could not give back a Retell request slot", exc_info=True)


PLAYGROUND_CAP = OpenRequestCap()


class RetellAgentSummary(BaseModel):
    agent_id: str
    agent_name: str | None = None
    is_published: bool = False
    version: int | None = None


class RetellChatMessage(BaseModel):
    role: str
    content: str | None = None
    message_id: str | None = None
    created_timestamp: int | None = None
    tool_call_id: str | None = None
    name: str | None = None
    arguments: str | None = None
    raw: dict[str, Any] | None = None


class RetellAgentPlaygroundCompletionResult(BaseModel):
    success: bool
    messages: list[RetellChatMessage] = Field(default_factory=list)
    # From when the request left Connexity: time waiting for a slot is in
    # ``queued_ms``, not here.
    latency_ms: int | None = None
    queued_ms: int = 0
    # The run was stopped while the request waited for a slot; nothing was sent.
    stopped: bool = False
    error_message: str | None = None
    current_state: str | None = None
    current_node_id: str | None = None
    dynamic_variables: dict[str, Any] = Field(default_factory=dict)
    call_ended: bool = False


class RetellCall(BaseModel):
    call_id: str
    agent_id: str | None = None
    start_timestamp: int | None = None
    end_timestamp: int | None = None
    call_status: str | None = None
    transcript_object: list[dict[str, Any]] | None = None
    raw: dict[str, Any] | None = None


def _retell_response_detail(response: httpx.Response) -> str:
    try:
        detail = response.json()
    except ValueError:
        detail = response.text
    return str(detail)


def _parse_retry_after_seconds(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        parsed = float(value.strip())
    except (TypeError, ValueError):
        return None
    if parsed <= 0:
        return None
    return parsed


def _retell_duration_seconds(
    *, start_timestamp: int | None, end_timestamp: int | None
) -> int | None:
    if start_timestamp is None or end_timestamp is None:
        return None
    return (end_timestamp - start_timestamp) // 1000


def _is_finished_retell_call(
    *,
    status: str | None,
    start_timestamp: int | None,
    end_timestamp: int | None,
) -> bool:
    duration_seconds = _retell_duration_seconds(
        start_timestamp=start_timestamp,
        end_timestamp=end_timestamp,
    )
    if duration_seconds is None or duration_seconds <= 0:
        return False
    normalized_status = (status or "").lower()
    return normalized_status in {"ended", "completed", "finished"}


_LIST_AGENTS_URL = "https://api.retellai.com/v2/list-agents"
_LIST_AGENTS_MAX_PAGES = 50


async def retell_key_status(api_key: str) -> Literal["ok", "refused", "unreachable"]:
    """Whether Retell accepts the key, refuses it, or could not be asked."""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                _LIST_AGENTS_URL,
                headers={"Authorization": f"Bearer {api_key}"},
                params={"limit": 1},
                json={},
                timeout=10.0,
            )
    except httpx.HTTPError:
        return "unreachable"
    if response.status_code == 200:
        return "ok"
    if response.status_code in (401, 403):
        return "refused"
    return "unreachable"


async def test_retell_connection(api_key: str) -> bool:
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                _LIST_AGENTS_URL,
                headers={"Authorization": f"Bearer {api_key}"},
                params={"limit": 1},
                json={},
                timeout=10.0,
            )
        return response.status_code == 200
    except httpx.HTTPError:
        return False


def dedupe_retell_agents(agents: list[RetellAgentSummary]) -> list[RetellAgentSummary]:
    """One row per agent: Retell lists an agent once per version. The published, then
    the newest, version wins."""

    def priority(agent: RetellAgentSummary) -> tuple[int, int]:
        return (
            1 if agent.is_published else 0,
            agent.version if agent.version is not None else -1,
        )

    by_id: dict[str, RetellAgentSummary] = {}
    for agent in agents:
        existing = by_id.get(agent.agent_id)
        if existing is None or priority(agent) > priority(existing):
            by_id[agent.agent_id] = agent
    return list(by_id.values())


async def list_retell_agents(api_key: str) -> list[RetellAgentSummary]:
    """Every agent in the account, read page by page from Retell's agent list.

    The list carries no version or "published" flag per agent; an agent counts as
    published when it has a latest published version, and that is the version shown.
    """
    agents: list[RetellAgentSummary] = []
    pagination_key: str | None = None
    async with httpx.AsyncClient() as client:
        for _ in range(_LIST_AGENTS_MAX_PAGES):
            params: dict[str, Any] = {"limit": 1000}
            if pagination_key:
                params["pagination_key"] = pagination_key
            try:
                response = await client.post(
                    _LIST_AGENTS_URL,
                    headers={"Authorization": f"Bearer {api_key}"},
                    params=params,
                    json={},
                    timeout=10.0,
                )
            except httpx.HTTPError as exc:
                raise HTTPException(
                    status_code=502, detail="Failed to reach Retell API"
                ) from exc
            if response.status_code != 200:
                raise HTTPException(
                    status_code=502, detail="Retell API returned an error"
                )
            body = _json_or_none(response)
            items = body.get("items") if isinstance(body, dict) else None
            if not isinstance(items, list):
                raise HTTPException(
                    status_code=502, detail="Retell API returned an unexpected answer"
                )
            for item in items:
                if not isinstance(item, dict) or not item.get("agent_id"):
                    continue
                published = item.get("latest_published_version")
                agents.append(
                    RetellAgentSummary(
                        agent_id=str(item["agent_id"]),
                        agent_name=item.get("agent_name"),
                        is_published=published is not None,
                        version=published if isinstance(published, int) else None,
                    )
                )
            next_key = body.get("pagination_key")
            if (
                not body.get("has_more")
                or not isinstance(next_key, str)
                or not next_key
            ):
                break
            pagination_key = next_key
    return agents


def _json_or_none(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return None


_LIST_CALLS_URL = "https://api.retellai.com/v3/list-calls"
# Full call records read at the same time during a pull.
_CALL_READ_CONCURRENCY = 5
# Calls Retell has not finished yet. A pull stops at the first one it lists.
_RETELL_IN_PROGRESS = {"registered", "ongoing"}


async def list_retell_calls(
    api_key: str,
    *,
    agent_id: str,
    start_after: datetime | None = None,
    limit: int = 100,
) -> list[RetellCall]:
    """Finished calls of one Retell agent, oldest first, each with its full record.

    Retell's call list no longer carries transcripts or recordings, so every finished
    call it lists is read once in full. If reading one fails, the result stops just
    before it, so the next pull, which starts after the newest call returned, asks for
    it again. A call Retell no longer has is skipped.

    If ``start_after`` is given, only calls that started strictly after it are listed.
    """
    filter_criteria: dict[str, Any] = {"agent": [{"agent_id": agent_id}]}
    if start_after is not None:
        # Retell timestamps are epoch milliseconds.
        filter_criteria["start_timestamp"] = {
            "type": "number",
            "op": "gt",
            "value": int(start_after.timestamp() * 1000),
        }
    body = {
        "filter_criteria": filter_criteria,
        "limit": limit,
        "sort_order": "ascending",
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                _LIST_CALLS_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=body,
                timeout=15.0,
            )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502, detail="Failed to reach Retell API"
        ) from exc

    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="Retell API returned an error")

    payload = _json_or_none(response)
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise HTTPException(
            status_code=502, detail="Retell API returned an unexpected answer"
        )

    finished: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict) or not item.get("call_id"):
            continue
        if str(item.get("call_status") or "").lower() in _RETELL_IN_PROGRESS:
            # Stop here: returning later calls would move the next pull past this one
            # before it ends.
            break
        if _is_finished_retell_call(
            status=item.get("call_status"),
            start_timestamp=item.get("start_timestamp"),
            end_timestamp=item.get("end_timestamp"),
        ):
            finished.append(item)

    calls = await read_retell_calls(
        api_key, [str(item["call_id"]) for item in finished]
    )
    return [call for call in calls if call is not None]


async def read_retell_calls(
    api_key: str, call_ids: list[str]
) -> list[RetellCall | None]:
    """Read calls in full, a few at a time, in the order given.

    ``None`` stands for a call Retell no longer has. If reading one fails, the result
    stops just before it, so the caller asks for it again.

    Raises:
        HTTPException: 502 when the first call could not be read.
    """
    semaphore = asyncio.Semaphore(_CALL_READ_CONCURRENCY)

    async def read(call_id: str) -> RetellCall | None:
        async with semaphore:
            return await get_retell_call(api_key, call_id)

    results = await asyncio.gather(
        *(read(call_id) for call_id in call_ids), return_exceptions=True
    )
    calls: list[RetellCall | None] = []
    for result in results:
        if isinstance(result, BaseException):
            # Stop before the call that could not be read, so it is asked for again.
            logger.warning("Reading a Retell call in full failed: %s", result)
            if not calls:
                # Nothing could be read: say so, rather than look like "no new calls".
                raise HTTPException(
                    status_code=502,
                    detail="Retell API returned an error reading a call",
                ) from result
            break
        calls.append(result)
    return calls


class RetellRateLimited(HTTPException):
    """Retell answered 429. ``retry_after`` is how long it asked to wait, if it said."""

    def __init__(self, retry_after: float | None) -> None:
        super().__init__(status_code=502, detail="Retell rate limited the request")
        self.retry_after = retry_after


def _retry_after(response: httpx.Response) -> float | None:
    for header in ("retry-after", "ratelimit-reset", "x-ratelimit-reset"):
        seconds = _parse_retry_after_seconds(response.headers.get(header))
        if seconds is not None:
            # A reset given as a Unix time, not a number of seconds.
            return seconds - time.time() if seconds > 10**9 else seconds
    return None


class RetellCallSummary(BaseModel):
    """One call as Retell's call list shows it: no transcript."""

    call_id: str
    agent_id: str
    start_timestamp: int
    # Epoch milliseconds; a finished call has one.
    end_timestamp: int | None = None
    finished: bool
    # Registered or ongoing: it may still end and be worth storing.
    in_progress: bool


async def list_retell_call_summaries(
    api_key: str,
    *,
    agent_ids: list[str],
    after: datetime,
    until: datetime,
    limit: int,
) -> list[RetellCallSummary]:
    """Calls of these Retell agents that started after ``after`` and by ``until``.

    Oldest first, at most ``limit``. Listing carries no transcripts, so it is cheap.

    Raises:
        HTTPException: 502 when Retell cannot be reached or answers unexpectedly.
    """
    body = {
        "filter_criteria": {
            "agent": [{"agent_id": agent_id} for agent_id in agent_ids],
            # Retell timestamps are epoch milliseconds.
            "start_timestamp": {
                "type": "number",
                "op": "gt",
                "value": int(after.timestamp() * 1000),
            },
        },
        "limit": limit,
        "sort_order": "ascending",
    }
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                _LIST_CALLS_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=body,
                timeout=15.0,
            )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502, detail="Failed to reach Retell API"
        ) from exc
    if response.status_code == 429:
        raise RetellRateLimited(_retry_after(response))
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="Retell API returned an error")
    payload = _json_or_none(response)
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise HTTPException(
            status_code=502, detail="Retell API returned an unexpected answer"
        )

    last = int(until.timestamp() * 1000)
    summaries: list[RetellCallSummary] = []
    for item in items:
        if not isinstance(item, dict) or not item.get("call_id"):
            continue
        started = item.get("start_timestamp")
        if not isinstance(started, int):
            continue
        if started > last:
            break
        summaries.append(
            RetellCallSummary(
                call_id=str(item["call_id"]),
                agent_id=str(item.get("agent_id") or ""),
                start_timestamp=started,
                end_timestamp=item.get("end_timestamp")
                if isinstance(item.get("end_timestamp"), int)
                else None,
                in_progress=str(item.get("call_status") or "").lower()
                in _RETELL_IN_PROGRESS,
                finished=_is_finished_retell_call(
                    status=item.get("call_status"),
                    start_timestamp=started,
                    end_timestamp=item.get("end_timestamp"),
                ),
            )
        )
    return summaries


_RETELL_ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


# ── Web call initiation (eval engine) ─────────────────────────────


def _parse_retell_chat_messages(raw_messages: Any) -> list[RetellChatMessage]:
    if not isinstance(raw_messages, list):
        return []

    out: list[RetellChatMessage] = []
    for item in raw_messages:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip()
        if not role:
            continue
        out.append(
            RetellChatMessage(
                role=role,
                content=(
                    str(item["content"]) if item.get("content") is not None else None
                ),
                message_id=(
                    str(item["message_id"])
                    if item.get("message_id") is not None
                    else None
                ),
                created_timestamp=(
                    int(item["created_timestamp"])
                    if item.get("created_timestamp") is not None
                    else None
                ),
                tool_call_id=(
                    str(item["tool_call_id"])
                    if item.get("tool_call_id") is not None
                    else None
                ),
                name=str(item["name"]) if item.get("name") is not None else None,
                arguments=(
                    str(item["arguments"])
                    if item.get("arguments") is not None
                    else None
                ),
                raw=item,
            )
        )
    return out


def _network_detail(exc: httpx.HTTPError | TimeoutError) -> str:
    if isinstance(exc, httpx.HTTPError):
        return str(exc)
    return f"no answer within {_RETELL_PLAYGROUND_REQUEST_SECONDS:.0f} seconds"


def _latency_ms(started: float, queued: float) -> int:
    return int(max(time.perf_counter() - started - queued, 0.0) * 1000)


async def create_retell_agent_playground_completion(
    *,
    api_key: str,
    retell_agent_id: str,
    messages: list[dict[str, Any]],
    dynamic_variables: dict[str, Any] | None = None,
    current_state: str | None = None,
    current_node_id: str | None = None,
    component_id: str | None = None,
    tool_mocks: list[dict[str, Any]] | None = None,
    version: int | None = None,
) -> RetellAgentPlaygroundCompletionResult:
    """One turn of Retell's agent playground.

    ``tool_mocks`` answer tool calls in place of the real tools; a call no mock matches
    reaches the real tool. ``version`` picks the agent version; none is the latest.
    """
    body: dict[str, Any] = {"messages": messages}
    if dynamic_variables is not None:
        body["dynamic_variables"] = dynamic_variables
    if tool_mocks is not None:
        body["tool_mocks"] = tool_mocks
    if current_state is not None:
        body["current_state"] = current_state
    if current_node_id is not None:
        body["current_node_id"] = current_node_id
    if component_id is not None:
        body["component_id"] = component_id

    started = time.perf_counter()
    queued = 0.0
    response: httpx.Response | None = None
    network_error: httpx.HTTPError | TimeoutError | None = None
    for attempt in range(1, _RETELL_PLAYGROUND_MAX_ATTEMPTS + 1):
        # One connection per key: every request, a retry included, holds a slot until
        # Retell answers; a retry's wait comes after the slot is given back.
        try:
            async with PLAYGROUND_CAP.slot(api_key) as waited:
                queued += waited
                async with (
                    asyncio.timeout(_RETELL_PLAYGROUND_REQUEST_SECONDS),
                    httpx.AsyncClient() as client,
                ):
                    response = await client.post(
                        f"https://api.retellai.com/agent-playground-completion/{retell_agent_id}",
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json",
                        },
                        params={"version": version} if version is not None else None,
                        json=body,
                        timeout=15.0,
                    )
            network_error = None
        except PlaygroundStopped:
            return RetellAgentPlaygroundCompletionResult(
                success=False,
                stopped=True,
                latency_ms=0,
                queued_ms=int((time.perf_counter() - started) * 1000),
                error_message="the run was stopped",
            )
        except (httpx.HTTPError, TimeoutError) as exc:
            network_error = exc
            response = None
            if attempt >= _RETELL_PLAYGROUND_MAX_ATTEMPTS:
                return RetellAgentPlaygroundCompletionResult(
                    success=False,
                    latency_ms=_latency_ms(started, queued),
                    queued_ms=int(queued * 1000),
                    error_message=f"Network error: {_network_detail(exc)}",
                )
            wait_seconds = _RETELL_PLAYGROUND_BACKOFF_SECONDS[
                min(attempt - 1, len(_RETELL_PLAYGROUND_BACKOFF_SECONDS) - 1)
            ]
            logger.warning(
                "Retell playground request failed (attempt %d/%d), retrying in %.1fs: %s",
                attempt,
                _RETELL_PLAYGROUND_MAX_ATTEMPTS,
                wait_seconds,
                exc,
            )
            await asyncio.sleep(wait_seconds)
            continue

        if response.status_code == 429:
            counter = PLAYGROUND_THROTTLED.get()
            if counter is not None:
                counter[0] += 1
        if response.status_code == 429 and attempt < _RETELL_PLAYGROUND_MAX_ATTEMPTS:
            wait_seconds = (
                _parse_retry_after_seconds(response.headers.get("Retry-After"))
                or _RETELL_PLAYGROUND_BACKOFF_SECONDS[
                    min(attempt - 1, len(_RETELL_PLAYGROUND_BACKOFF_SECONDS) - 1)
                ]
            )
            logger.warning(
                "Retell playground throttled (attempt %d/%d), retrying in %.1fs: %s",
                attempt,
                _RETELL_PLAYGROUND_MAX_ATTEMPTS,
                wait_seconds,
                _retell_response_detail(response),
            )
            await asyncio.sleep(wait_seconds)
            continue

        if response.status_code >= 500 and attempt < _RETELL_PLAYGROUND_MAX_ATTEMPTS:
            wait_seconds = _RETELL_PLAYGROUND_BACKOFF_SECONDS[
                min(attempt - 1, len(_RETELL_PLAYGROUND_BACKOFF_SECONDS) - 1)
            ]
            logger.warning(
                "Retell playground returned %d (attempt %d/%d), retrying in %.1fs: %s",
                response.status_code,
                attempt,
                _RETELL_PLAYGROUND_MAX_ATTEMPTS,
                wait_seconds,
                _retell_response_detail(response),
            )
            await asyncio.sleep(wait_seconds)
            continue

        break

    latency_ms = _latency_ms(started, queued)
    queued_ms = int(queued * 1000)

    if network_error is not None:
        return RetellAgentPlaygroundCompletionResult(
            success=False,
            latency_ms=latency_ms,
            queued_ms=queued_ms,
            error_message=f"Network error: {_network_detail(network_error)}",
        )

    if response is None:
        return RetellAgentPlaygroundCompletionResult(
            success=False,
            latency_ms=latency_ms,
            queued_ms=queued_ms,
            error_message="Retell playground request did not return a response",
        )

    if response.status_code >= 400:
        return RetellAgentPlaygroundCompletionResult(
            success=False,
            latency_ms=latency_ms,
            queued_ms=queued_ms,
            error_message=(
                "Retell agent-playground-completion returned "
                f"{response.status_code}: {_retell_response_detail(response)}"
            ),
        )

    try:
        payload = response.json()
    except ValueError as exc:
        return RetellAgentPlaygroundCompletionResult(
            success=False,
            latency_ms=latency_ms,
            queued_ms=queued_ms,
            error_message=f"Malformed Retell response: {exc}",
        )

    if not isinstance(payload, dict):
        return RetellAgentPlaygroundCompletionResult(
            success=False,
            latency_ms=latency_ms,
            queued_ms=queued_ms,
            error_message="Retell agent-playground-completion returned invalid JSON",
        )

    dynamic_variable_values = payload.get("dynamic_variables")
    dynamic_variables_payload = (
        dict(dynamic_variable_values)
        if isinstance(dynamic_variable_values, dict)
        else {}
    )

    return RetellAgentPlaygroundCompletionResult(
        success=True,
        messages=_parse_retell_chat_messages(payload.get("messages")),
        latency_ms=latency_ms,
        queued_ms=queued_ms,
        current_state=(
            str(payload["current_state"])
            if payload.get("current_state") is not None
            else None
        ),
        current_node_id=(
            str(payload["current_node_id"])
            if payload.get("current_node_id") is not None
            else None
        ),
        dynamic_variables=dynamic_variables_payload,
        call_ended=bool(payload.get("call_ended", False)),
    )


async def get_retell_call(api_key: str, call_id: str) -> RetellCall | None:
    """Fetch a single Retell call by id. Returns ``None`` for a call Retell will never
    return (404, or the id refused with 400 or 422)."""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"https://api.retellai.com/v2/get-call/{call_id}",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=10.0,
            )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502, detail=f"Failed to reach Retell API: {exc}"
        ) from exc

    if response.status_code == 429:
        raise RetellRateLimited(_retry_after(response))
    # Retell will never return this call: it no longer has it, or refuses the id.
    if response.status_code in (400, 404, 422):
        return None
    if response.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail=f"Retell get-call returned {response.status_code}",
        )

    item = response.json()
    if not isinstance(item, dict):
        return None
    return RetellCall(
        call_id=item.get("call_id", call_id),
        agent_id=item.get("agent_id"),
        start_timestamp=item.get("start_timestamp"),
        end_timestamp=item.get("end_timestamp"),
        call_status=item.get("call_status"),
        transcript_object=item.get("transcript_object"),
        raw=item,
    )
