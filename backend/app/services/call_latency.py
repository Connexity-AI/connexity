"""Reading each Retell call's latency parts from its log, once (roadmap 105.07, plan
`plans/2026-11-27-latency-breakdown.md`).

It runs in the scheduled pull, a bounded number of calls each time, newest first. New
calls and calls stored before this was built are read the same way (Decided, Dmytro
2026-11-27: "Backfill once"). A call whose log cannot be fetched or read is marked as
tried and keeps no parts; nothing fails. Only the log's numbers are kept, never its
text (Decided, Dmytro 2026-11-27: "ok lets fetch the log").
"""

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx
from sqlmodel import Session

from app import crud
from app.crud.trace import calls_needing_latency, set_latency
from app.models.call import Call
from app.models.trace import LatencyPart, Trace, TurnTaking, UtteranceEvent
from app.services.component_versions import turn_taking_of
from app.services.mappings.retell import PROVIDER, with_latency
from app.services.outbound_url import OutboundUrlError, resolve_outbound_target

logger = logging.getLogger(__name__)

# Calls read in one pass; each is one small request (logs are about 2 to 7 KB).
MAX_CALLS_PER_PASS = 50
FETCHES_AT_ONCE = 8
FETCH_SECONDS = 10.0
# A log is plain text of a few kilobytes; anything far larger is not one.
MAX_LOG_BYTES = 1_000_000


@dataclass
class LatencyPass:
    read: int = 0
    calls: dict[str, int] = field(default_factory=dict)

    def count(self, outcome: str) -> None:
        self.calls[outcome] = self.calls.get(outcome, 0) + 1


async def fetch_log(
    url: str, client: httpx.AsyncClient, timeout: float = FETCH_SECONDS
) -> str | None:
    """The log's text, or None when it cannot be fetched: a refused address, a
    timeout, an error status or a body too large."""
    try:
        target = await resolve_outbound_target(url)
    except OutboundUrlError:
        return None
    query = urlsplit(url).query
    address = f"{target.connect_url}?{query}" if query else target.connect_url
    try:
        response = await client.get(
            address,
            headers=target.headers,
            extensions=target.extensions,
            timeout=timeout,
        )
    except httpx.HTTPError:
        return None
    if response.status_code != 200 or len(response.content) > MAX_LOG_BYTES:
        return None
    return response.text


def _log_url(call: Call) -> str | None:
    value = (call.extensions or {}).get("public_log_url")
    return value if isinstance(value, str) and value.startswith("https://") else None


def _turn_taking(
    session: Session, call: Call, trace: Trace | None
) -> TurnTaking | None:
    """The settings of the agent version that served the call, from the catalogue."""
    agent = next(
        (
            c
            for c in (trace.components or [] if trace else [])
            if c.kind == "agent" and c.ref and c.version
        ),
        None,
    )
    if agent is None or agent.ref is None or agent.version is None:
        return None
    row = crud.get_component_version(
        session=session,
        agent_id=call.agent_id,
        kind="agent",
        ref=agent.ref,
        version=agent.version,
    )
    return turn_taking_of(row.content) if row is not None else None


async def read_latency(
    *,
    session: Session,
    agent_ids: list[uuid.UUID],
    limit: int = MAX_CALLS_PER_PASS,
    deadline: float | None = None,
    client: httpx.AsyncClient | None = None,
) -> LatencyPass:
    """Read the latency parts of these agents' Retell calls that were never read.
    Never raises for one call's log."""
    result = LatencyPass()
    calls = calls_needing_latency(
        session=session, agent_ids=agent_ids, provider=PROVIDER, limit=limit
    )
    if not calls:
        return result
    limiter = asyncio.Semaphore(FETCHES_AT_ONCE)
    owned = client is None
    http = client or httpx.AsyncClient(follow_redirects=False)

    async def fetch(call: Call) -> str | None:
        url = _log_url(call)
        if url is None:
            return None
        async with limiter:
            # Never past the pull's deadline: it answers inside its request.
            left = FETCH_SECONDS
            if deadline is not None:
                left = min(left, deadline - time.monotonic())
            if left <= 0:
                return None
            return await fetch_log(url, http, left)

    try:
        logs = await asyncio.gather(*(fetch(call) for call in calls))
    finally:
        if owned:
            await http.aclose()

    for call, log in zip(calls, logs, strict=True):
        if deadline is not None and time.monotonic() >= deadline and log is None:
            # Out of time before its log was asked for: the next pass reads it.
            continue
        parts: dict[str, list[LatencyPart]] = {}
        trace = crud.get_trace(session=session, call=call)
        if call.raw is None or _log_url(call) is None:
            result.count("no_log")
        elif log is None:
            result.count("unfetched")
        elif trace is None:
            result.count("no_trace")
        else:
            read, outcome = with_latency(trace, call.raw, log)
            result.count(outcome.value)
            parts = {
                e.id: e.latency
                for e in read.events
                if isinstance(e, UtteranceEvent) and e.latency
            }
        try:
            set_latency(
                session=session,
                call=call,
                parts=parts,
                turn_taking=_turn_taking(session, call, trace),
            )
            result.read += 1
        except Exception:  # noqa: BLE001 - one call must not stop the pass
            session.rollback()
            logger.exception("Latency parts of call %s could not be stored", call.id)
    if result.calls:
        logger.warning(json.dumps({"event": "call_latency", **result.calls}))
    return result
