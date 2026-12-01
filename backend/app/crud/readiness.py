"""What is set up in a workspace, step by step.

- Assistant connected: a member of the workspace holds a usable assistant connection,
  OAuth or a personal access token (see `connected_assistants`).
- Voice platform connected: the workspace has a voice platform integration.
- Agents added: done once agents linked to a voice platform are added.
- First scan done: done once every added Retell agent's scan has finished. It is open
  again while an agent added later is scanned; what the first scan unlocked
  (`Company.first_scan_done_at`) stays unlocked.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from sqlmodel import Session, col, func, select

from app.core.assistant_names import product_name
from app.core.config import settings
from app.models.agent import Agent
from app.models.call import Call
from app.models.company import Company
from app.models.enums import IntegrationProvider, Platform
from app.models.integration import Integration
from app.models.oauth import OAuthAuthorizationCode, OAuthClient, OAuthRefreshToken
from app.models.readiness import (
    ReadinessPublic,
    ReadinessStep,
    ReadinessStepKey,
    ReadinessStepState,
)
from app.models.workspace_member import WorkspaceMember
from app.services.connections import VOICE_PLATFORMS
from app.services.onboarding import READINESS_STEPS


def connected_assistants(
    *, session: Session, company_id: uuid.UUID, access_token_minutes: int
) -> list[str]:
    """Names of the assistants the workspace's members have connected, oldest first."""
    names: list[str] = []
    for _, name, _ in _connections(
        session=session,
        company_id=company_id,
        access_token_minutes=access_token_minutes,
    ):
        if name not in names:
            names.append(name)
    return names


def first_connection(
    *, session: Session, company_id: uuid.UUID, access_token_minutes: int
) -> tuple[datetime, str, uuid.UUID | None] | None:
    """When the oldest assistant still connected was connected, its name and person."""
    found = _connections(
        session=session,
        company_id=company_id,
        access_token_minutes=access_token_minutes,
    )
    return found[0] if found else None


def _connections(
    *, session: Session, company_id: uuid.UUID, access_token_minutes: int
) -> list[tuple[datetime, str, uuid.UUID | None]]:
    """The workspace's assistant connections, oldest first: (when, name, person).

    An assistant is connected while it holds a refresh token that is neither revoked
    nor expired, or an access token that has not expired yet (its authorization code
    was exchanged within the access token's lifetime). Clients that never ask for a
    refresh token count only for that hour. A personal access token counts from its
    first use until it is revoked.
    """
    from app.crud.personal_access_token import assistants_by_token

    now = datetime.now(UTC)
    members = select(WorkspaceMember.user_id).where(
        WorkspaceMember.company_id == company_id
    )
    found: list[tuple[datetime, str, uuid.UUID | None]] = []

    refresh = session.exec(
        select(OAuthRefreshToken, OAuthClient)
        .join(OAuthClient, col(OAuthClient.client_id) == OAuthRefreshToken.client_id)
        .where(
            col(OAuthRefreshToken.user_id).in_(members),
            col(OAuthRefreshToken.revoked_at).is_(None),
            col(OAuthRefreshToken.expires_at) > now,
        )
    ).all()
    for token, client in refresh:
        if _aware(token.expires_at) > now:
            found.append(
                (_aware(token.created_at), _client_name(client), token.user_id)
            )

    recent = now - timedelta(minutes=access_token_minutes)
    exchanged = session.exec(
        select(OAuthAuthorizationCode, OAuthClient)
        .join(
            OAuthClient, col(OAuthClient.client_id) == OAuthAuthorizationCode.client_id
        )
        .where(
            col(OAuthAuthorizationCode.user_id).in_(members),
            col(OAuthAuthorizationCode.consumed_at) > recent,
        )
    ).all()
    for code, client in exchanged:
        if code.consumed_at is not None and _aware(code.consumed_at) > recent:
            found.append((_aware(code.consumed_at), _client_name(client), code.user_id))

    found.extend(assistants_by_token(session=session, company_id=company_id))
    return sorted(found, key=lambda f: f[0])


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def _client_name(client: OAuthClient) -> str:
    if not (client.client_name or "").strip():
        return "An assistant"
    return product_name(client.client_name)


def connected_voice_platforms(*, session: Session, company_id: uuid.UUID) -> list[str]:
    providers = session.exec(
        select(Integration.provider)
        .where(
            Integration.company_id == company_id,
            col(Integration.provider).in_(list(VOICE_PLATFORMS)),
        )
        .distinct()
    ).all()
    return sorted(VOICE_PLATFORMS[IntegrationProvider(p)] for p in providers)


def linked_agents(*, session: Session, company_id: uuid.UUID) -> list[Agent]:
    """The workspace's agents linked to a voice platform agent (added to sync)."""
    return list(
        session.exec(
            select(Agent)
            .where(
                Agent.company_id == company_id,
                col(Agent.integration_id).is_not(None),
                col(Agent.platform_agent_id).is_not(None),
            )
            .order_by(col(Agent.created_at))
        ).all()
    )


def synced_call_count(*, session: Session, company_id: uuid.UUID) -> int:
    """Calls stored for the workspace's added agents."""
    linked = select(Agent.id).where(
        Agent.company_id == company_id,
        col(Agent.integration_id).is_not(None),
        col(Agent.platform_agent_id).is_not(None),
    )
    return session.exec(
        select(func.count())
        .select_from(Call)
        .where(
            Call.company_id == company_id,
            col(Call.agent_id).in_(linked),
            col(Call.deleted_at).is_(None),
        )
    ).one()


def _plural(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


class ScanProgress(NamedTuple):
    """How far the scan is: over every added agent in the first scan, and after it over
    the agents added since."""

    agents: list[Agent]
    agents_done: int
    stored: int
    # None: no agent's calls have been counted yet.
    total: int | None


def scan_progress(*, session: Session, company_id: uuid.UUID) -> ScanProgress:
    company = session.get(Company, company_id)
    done_once = company is not None and company.first_scan_done_at is not None
    scope = [
        agent
        for agent in linked_agents(session=session, company_id=company_id)
        if agent.platform == Platform.RETELL
        and not (done_once and agent.scan_done_at is not None)
    ]
    started = [a for a in scope if a.scan_total is not None]
    total = sum(a.scan_total or 0 for a in started)
    stored = sum(stored_in_window(session=session, agent=a) for a in started)
    return ScanProgress(
        agents=scope,
        agents_done=sum(1 for a in scope if a.scan_done_at is not None),
        stored=min(stored, total),
        total=total if started else None,
    )


def _scan_step(
    *, session: Session, company_id: uuid.UUID, agents: list[Agent], done_once: bool
) -> tuple[ReadinessStepState, str | None]:
    """The scan's state, and how far it is. ``done_once``: the workspace's first scan
    was finished, so only agents added since are left to scan."""
    scan = scan_progress(session=session, company_id=company_id)
    if done_once and not scan.agents:
        calls = synced_call_count(session=session, company_id=company_id)
        detail = f"{_plural(calls, 'call')} across {_plural(len(agents), 'agent')}"
        missing = calls_without_versions(session=session, company_id=company_id)
        if missing:
            detail += f" · {_plural(missing, 'call')} without versions"
        return ReadinessStepState.DONE, detail
    if scan.total is None:
        return ReadinessStepState.NOT_STARTED, None
    return (
        ReadinessStepState.IN_PROGRESS,
        f"{scan.stored:,} of {_plural(scan.total, 'call')} · "
        f"{scan.agents_done} of {_plural(len(scan.agents), 'agent')} done",
    )


def stored_in_window(*, session: Session, agent: Agent) -> int:
    """Stored calls of the agent inside its first scan's window."""
    if agent.scan_from is None or agent.scan_until is None:
        return 0
    return session.exec(
        select(func.count())
        .select_from(Call)
        .where(
            Call.agent_id == agent.id,
            col(Call.deleted_at).is_(None),
            col(Call.started_at) > _naive(agent.scan_from),
            col(Call.started_at) <= _naive(agent.scan_until),
        )
    ).one()


def _naive(moment: datetime) -> datetime:
    # Call times are stored naive, in UTC.
    return _aware(moment).astimezone(UTC).replace(tzinfo=None)


def calls_without_versions(*, session: Session, company_id: uuid.UUID) -> int:
    """Stored calls of the workspace's added agents whose versions are not resolved."""
    linked = select(Agent.id).where(
        Agent.company_id == company_id,
        col(Agent.integration_id).is_not(None),
        col(Agent.platform_agent_id).is_not(None),
    )
    return session.exec(
        select(func.count())
        .select_from(Call)
        .where(
            Call.company_id == company_id,
            col(Call.agent_id).in_(linked),
            col(Call.deleted_at).is_(None),
            col(Call.state_fingerprint).is_(None),
        )
    ).one()


def get_readiness(
    *, session: Session, company_id: uuid.UUID, mcp_url: str | None
) -> ReadinessPublic:
    assistants = connected_assistants(
        session=session,
        company_id=company_id,
        access_token_minutes=settings.OAUTH_ACCESS_TOKEN_EXPIRE_MINUTES,
    )
    platforms = connected_voice_platforms(session=session, company_id=company_id)
    agents = linked_agents(session=session, company_id=company_id)
    company = session.get(Company, company_id)
    # Set by the scan step that finished every agent (`app/services/first_scan.py`).
    first_scan_done = company is not None and company.first_scan_done_at is not None

    def state(done: bool) -> ReadinessStepState:
        return ReadinessStepState.DONE if done else ReadinessStepState.NOT_STARTED

    # Each step's state and detail, by key; their order and names come from
    # `ONBOARDING_STEPS`.
    found: dict[ReadinessStepKey, tuple[ReadinessStepState, str | None]] = {
        ReadinessStepKey.ASSISTANT: (
            state(bool(assistants)),
            ", ".join(assistants) if assistants else "Not connected yet",
        ),
        ReadinessStepKey.VOICE_PLATFORM: (
            state(bool(platforms)),
            ", ".join(platforms) or None,
        ),
        ReadinessStepKey.SYNC: (
            state(bool(agents)),
            _plural(len(agents), "agent") if agents else None,
        ),
        ReadinessStepKey.FIRST_SCAN: _scan_step(
            session=session,
            company_id=company_id,
            agents=agents,
            done_once=first_scan_done,
        ),
    }
    steps = [
        ReadinessStep(
            key=ReadinessStepKey(step.key),
            name=step.readiness_name or step.title,
            state=found[ReadinessStepKey(step.key)][0],
            detail=found[ReadinessStepKey(step.key)][1],
        )
        for step in READINESS_STEPS
    ]
    done = sum(step.state == ReadinessStepState.DONE for step in steps)
    return ReadinessPublic(
        steps=steps,
        done=done,
        total=len(steps),
        percent=round(done / len(steps) * 100),
        first_scan_done=first_scan_done,
        mcp_url=mcp_url,
    )
