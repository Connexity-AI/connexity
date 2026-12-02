"""An agency's Slack, for the web app: connect, choose workspaces, channels, a test.

Only the agency's Admins. Without the Slack settings every route answers 404, so Slack
is shown nowhere. Plan: `plans/2026-12-02-slack-connection.md`.
"""

import logging
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import RedirectResponse
from sqlmodel import Session

from app import crud
from app.api.deps import CurrentUser, SessionDep
from app.core.config import settings
from app.crud import slack as crud_slack
from app.models.agency import Agency, AgencyRole
from app.models.slack import (
    SlackChannel,
    SlackChannels,
    SlackConnection,
    SlackConnectionPublic,
    SlackConnectRequest,
    SlackConnectStart,
    SlackSection,
    SlackTestRequest,
    SlackTestSent,
    SlackWorkspaceAllow,
    SlackWorkspaceUse,
)
from app.models.user import User
from app.services import slack
from app.services.assistant_connection import site_url

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agencies/{agency_id}/slack", tags=["slack"])
callback_router = APIRouter(prefix="/slack", tags=["slack"])

NOT_SET_UP = "Slack is not set up on this Connexity"


def _admin_agency(session: Session, user: User, agency_id: uuid.UUID) -> Agency:
    if not settings.slack_enabled:
        raise HTTPException(status_code=404, detail=NOT_SET_UP)
    agency = session.get(Agency, agency_id)
    membership = crud.get_membership(
        session=session, user_id=user.id, agency_id=agency_id
    )
    if agency is None or membership is None:
        raise HTTPException(status_code=404, detail="Agency not found")
    if membership.role != AgencyRole.admin:
        raise HTTPException(status_code=403, detail="Only Admins can manage Slack.")
    return agency


def _connection(
    session: Session, agency: Agency, connection_id: uuid.UUID
) -> SlackConnection:
    connection = crud_slack.get_connection(
        session=session, agency_id=agency.id, connection_id=connection_id
    )
    if connection is None:
        raise HTTPException(status_code=404, detail="Slack connection not found")
    return connection


def connection_token(session: Session, connection: SlackConnection) -> str:
    """The connection's token, or the refusal a connection without one gets."""
    token = crud_slack.token_of(connection)
    if token is None:
        crud_slack.mark_needs_reconnecting(
            session=session, connection=connection, reason=slack.ACCESS_REMOVED
        )
        raise HTTPException(status_code=409, detail=slack.ACCESS_REMOVED)
    return token


def note_failure(
    session: Session, connection: SlackConnection, error: slack.SlackError
) -> None:
    """A removed access or a missing permission marks the connection as needing
    reconnecting; other errors leave it as it is."""
    if error.needs_reconnecting:
        crud_slack.mark_needs_reconnecting(
            session=session, connection=connection, reason=error.message
        )


def slack_failure(
    session: Session, connection: SlackConnection, error: slack.SlackError
) -> HTTPException:
    """What a Slack error answers; a removed access or a missing permission also marks
    the connection as needing reconnecting."""
    note_failure(session, connection, error)
    if error.problem == slack.SlackProblem.rate_limited:
        return HTTPException(
            status_code=429,
            detail=error.message,
            headers={"Retry-After": str(error.retry_after or 60)},
        )
    if error.problem in (slack.SlackProblem.unreachable, slack.SlackProblem.refused):
        return HTTPException(status_code=502, detail=error.message)
    return HTTPException(status_code=409, detail=error.message)


def _public(
    session: Session,
    connection: SlackConnection,
    allowed: set[uuid.UUID],
    workspaces: list[SlackWorkspaceUse],
) -> SlackConnectionPublic:
    by = (
        session.get(User, connection.connected_by_user_id)
        if connection.connected_by_user_id
        else None
    )
    return SlackConnectionPublic(
        id=connection.id,
        name=connection.team_name,
        state=connection.state,
        state_reason=connection.state_reason,
        connected_by=(by.full_name or by.email) if by else None,
        connected_at=connection.connected_at,
        workspaces=[
            SlackWorkspaceUse(id=w.id, name=w.name, allowed=w.id in allowed)
            for w in workspaces
        ],
    )


def _section(session: Session, agency: Agency) -> SlackSection:
    connections = crud_slack.list_connections(session=session, agency_id=agency.id)
    allowed = crud_slack.allowed_workspaces(
        session=session, connection_ids=[c.id for c in connections]
    )
    workspaces = [
        SlackWorkspaceUse(id=w.id, name=w.name, allowed=False)
        for w in crud.agency_workspaces(session=session, agency_id=agency.id)
    ]
    return SlackSection(
        connections=[
            _public(session, c, allowed[c.id], workspaces) for c in connections
        ]
    )


@router.get("", response_model=SlackSection)
def read_slack(
    session: SessionDep, current_user: CurrentUser, agency_id: uuid.UUID
) -> SlackSection:
    """The agency's Slack connections and which workspaces may use each."""
    return _section(session, _admin_agency(session, current_user, agency_id))


@router.post("/connect", response_model=SlackConnectStart)
def start_connect(
    session: SessionDep,
    current_user: CurrentUser,
    agency_id: uuid.UUID,
    body: SlackConnectRequest,
) -> SlackConnectStart:
    """Slack's page where the Admin allows Connexity, with a one-time state."""
    agency = _admin_agency(session, current_user, agency_id)
    team_id = (
        _connection(session, agency, body.connection_id).team_id
        if body.connection_id
        else None
    )
    state = crud_slack.start_connect(
        session=session, user_id=current_user.id, agency_id=agency.id
    )
    return SlackConnectStart(url=slack.authorize_url(state=state, team_id=team_id))


@router.put(
    "/{connection_id}/workspaces/{workspace_id}", response_model=SlackConnectionPublic
)
def allow_workspace(
    session: SessionDep,
    current_user: CurrentUser,
    agency_id: uuid.UUID,
    connection_id: uuid.UUID,
    workspace_id: uuid.UUID,
    body: SlackWorkspaceAllow,
) -> SlackConnectionPublic:
    """Let a workspace of the agency use this Slack, or stop it."""
    agency = _admin_agency(session, current_user, agency_id)
    connection = _connection(session, agency, connection_id)
    try:
        crud_slack.set_workspace_allowed(
            session=session,
            connection=connection,
            workspace_id=workspace_id,
            allowed=body.allowed,
            user_id=current_user.id,
        )
    except crud_slack.NotTheAgencysWorkspaceError as exc:
        raise HTTPException(status_code=404, detail="Workspace not found") from exc
    section = _section(session, agency)
    return next(c for c in section.connections if c.id == connection.id)


@router.get("/{connection_id}/channels", response_model=SlackChannels)
async def read_channels(
    session: SessionDep,
    current_user: CurrentUser,
    agency_id: uuid.UUID,
    connection_id: uuid.UUID,
) -> SlackChannels:
    """The channels Connexity may post to, for the test's picker."""
    agency = _admin_agency(session, current_user, agency_id)
    connection = _connection(session, agency, connection_id)
    token = connection_token(session, connection)
    try:
        channels, rest = await slack.list_channels(token)
    except slack.SlackError as error:
        raise slack_failure(session, connection, error) from error
    return SlackChannels(
        channels=[
            SlackChannel(id=c.id, name=c.name, private=c.private) for c in channels
        ],
        more=rest is not None,
        note=slack.PRIVATE_NOTE,
    )


@router.post("/{connection_id}/test", response_model=SlackTestSent)
async def send_test(
    session: SessionDep,
    current_user: CurrentUser,
    agency_id: uuid.UUID,
    connection_id: uuid.UUID,
    body: SlackTestRequest,
) -> SlackTestSent:
    """Post a message marked as a test to one channel."""
    agency = _admin_agency(session, current_user, agency_id)
    connection = _connection(session, agency, connection_id)
    return await post_test(session, connection, body.channel_id, current_user)


async def post_test(
    session: Session, connection: SlackConnection, channel_id: str, sender: User
) -> SlackTestSent:
    token = connection_token(session, connection)
    try:
        await slack.post_test(
            token,
            channel_id=channel_id,
            sent_by=sender.full_name or sender.email,
        )
    except slack.SlackError as error:
        raise slack_failure(session, connection, error) from error
    return SlackTestSent(channel_id=channel_id, sent_at=datetime.now(UTC))


@router.delete("/{connection_id}", status_code=204)
async def disconnect(
    session: SessionDep,
    current_user: CurrentUser,
    agency_id: uuid.UUID,
    connection_id: uuid.UUID,
) -> Response:
    """Revoke the token at Slack and disconnect. Disconnecting succeeds even when
    Slack does not answer; the token is erased either way."""
    agency = _admin_agency(session, current_user, agency_id)
    connection = _connection(session, agency, connection_id)
    gone = crud_slack.disconnect(session=session, connection=connection)
    if gone.token:
        try:
            await slack.revoke(gone.token)
        except slack.SlackError as error:
            logger.warning(
                "Slack revoke failed for connection %s: %s",
                connection.id,
                error.problem.value,
            )
    return Response(status_code=204)


def _back(result: str, connection_id: uuid.UUID | None = None) -> RedirectResponse:
    url = f"{site_url()}/agency/?section=slack&slack={result}"
    if connection_id:
        url += f"&connection={connection_id}"
    return RedirectResponse(url, status_code=302)


@callback_router.get("/callback", response_class=RedirectResponse, status_code=302)
async def callback(
    session: SessionDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Where Slack sends the Admin back. The state, not a session, says who and which
    agency: it was given to that Admin only and works once."""
    if not settings.slack_enabled:
        raise HTTPException(status_code=404, detail=NOT_SET_UP)
    attempt = crud_slack.claim_connect(session=session, state=state) if state else None
    if error == "access_denied":
        return _back("cancelled")
    if attempt is None or error or not code:
        logger.info(
            "Slack connect stopped: error=%s state_ok=%s", error, attempt is not None
        )
        return _back("failed")
    membership = crud.get_membership(
        session=session, user_id=attempt.user_id, agency_id=attempt.agency_id
    )
    if membership is None or membership.role != AgencyRole.admin:
        return _back("failed")
    try:
        install = await slack.exchange_code(code)
    except slack.SlackError as exc:
        logger.warning("Slack connect failed at oauth.v2.access: %s", exc.problem.value)
        return _back("failed")
    connection = crud_slack.save_install(
        session=session,
        agency_id=attempt.agency_id,
        user_id=attempt.user_id,
        install=install,
    )
    return _back("connected", connection.id)
