"""An agency's Slack connections and the workspaces that may use each.

Plan: `plans/2026-12-02-slack-connection.md`.
"""

import hashlib
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from cryptography.fernet import InvalidToken
from sqlalchemy import delete, or_
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.core.encryption import decrypt, encrypt
from app.crud.agency import agency_workspaces
from app.models.company import Company
from app.models.slack import (
    CONNECT_STATE_LIFETIME,
    SlackConnection,
    SlackConnectionState,
    SlackConnectionWorkspace,
    SlackConnectState,
)
from app.services.slack import SlackInstall

logger = logging.getLogger(__name__)


def _hash(state: str) -> str:
    return hashlib.sha256(state.encode()).hexdigest()


def start_connect(*, session: Session, user_id: uuid.UUID, agency_id: uuid.UUID) -> str:
    """A new one-time state for this Admin and agency; only its hash is stored. The
    Admin's attempts that were used or expired are removed."""
    state = secrets.token_urlsafe(32)
    session.execute(
        delete(SlackConnectState).where(
            col(SlackConnectState.user_id) == user_id,
            or_(
                col(SlackConnectState.used_at).is_not(None),
                col(SlackConnectState.created_at)
                < datetime.now(UTC) - CONNECT_STATE_LIFETIME,
            ),
        )
    )
    session.add(
        SlackConnectState(state_hash=_hash(state), user_id=user_id, agency_id=agency_id)
    )
    session.commit()
    return state


def claim_connect(*, session: Session, state: str) -> SlackConnectState | None:
    """The attempt this state belongs to, used up now; None when the state is unknown,
    used already or older than its lifetime."""
    attempt = session.exec(
        select(SlackConnectState)
        .where(SlackConnectState.state_hash == _hash(state))
        .with_for_update()
    ).first()
    now = datetime.now(UTC)
    if attempt is None or attempt.used_at is not None:
        return None
    attempt.used_at = now
    session.add(attempt)
    session.commit()
    if attempt.created_at < now - CONNECT_STATE_LIFETIME:
        return None
    return attempt


def save_install(
    *,
    session: Session,
    agency_id: uuid.UUID,
    user_id: uuid.UUID,
    install: SlackInstall,
) -> SlackConnection:
    """Store what Slack answered. The same Slack workspace connected again updates its
    connection and keeps the workspaces that use it."""
    try:
        return _save_install(
            session=session, agency_id=agency_id, user_id=user_id, install=install
        )
    except IntegrityError:
        # The same Slack workspace was stored by another callback a moment ago.
        session.rollback()
        return _save_install(
            session=session, agency_id=agency_id, user_id=user_id, install=install
        )


def _save_install(
    *,
    session: Session,
    agency_id: uuid.UUID,
    user_id: uuid.UUID,
    install: SlackInstall,
) -> SlackConnection:
    connection = session.exec(
        select(SlackConnection).where(
            SlackConnection.agency_id == agency_id,
            SlackConnection.team_id == install.team_id,
        )
    ).first()
    now = datetime.now(UTC)
    if connection is None:
        connection = SlackConnection(
            agency_id=agency_id, team_id=install.team_id, team_name=install.team_name
        )
    connection.team_name = install.team_name
    connection.bot_user_id = install.bot_user_id
    connection.encrypted_token = encrypt(install.token)
    connection.scopes = install.scopes
    connection.connected_by_user_id = user_id
    connection.connected_at = now
    connection.state = SlackConnectionState.connected
    connection.state_reason = None
    connection.state_changed_at = now
    session.add(connection)
    session.commit()
    session.refresh(connection)
    return connection


def list_connections(
    *, session: Session, agency_id: uuid.UUID
) -> list[SlackConnection]:
    """The agency's connections that are not disconnected, oldest first."""
    return list(
        session.exec(
            select(SlackConnection)
            .where(
                SlackConnection.agency_id == agency_id,
                SlackConnection.state != SlackConnectionState.disconnected,
            )
            .order_by(col(SlackConnection.connected_at), col(SlackConnection.id))
        ).all()
    )


def get_connection(
    *, session: Session, agency_id: uuid.UUID, connection_id: uuid.UUID
) -> SlackConnection | None:
    """One of the agency's connections, unless it was disconnected."""
    connection = session.get(SlackConnection, connection_id)
    if (
        connection is None
        or connection.agency_id != agency_id
        or connection.state == SlackConnectionState.disconnected
    ):
        return None
    return connection


def allowed_workspaces(
    *, session: Session, connection_ids: list[uuid.UUID]
) -> dict[uuid.UUID, set[uuid.UUID]]:
    """For each connection, the workspaces that may use it."""
    allowed: dict[uuid.UUID, set[uuid.UUID]] = {cid: set() for cid in connection_ids}
    if not connection_ids:
        return allowed
    rows = session.exec(
        select(SlackConnectionWorkspace).where(
            col(SlackConnectionWorkspace.connection_id).in_(connection_ids)
        )
    ).all()
    for row in rows:
        allowed[row.connection_id].add(row.company_id)
    return allowed


class NotTheAgencysWorkspaceError(Exception):
    """The workspace is not one of the connection's agency's workspaces."""


def set_workspace_allowed(
    *,
    session: Session,
    connection: SlackConnection,
    workspace_id: uuid.UUID,
    allowed: bool,
    user_id: uuid.UUID,
) -> None:
    ours = {
        w.id for w in agency_workspaces(session=session, agency_id=connection.agency_id)
    }
    if workspace_id not in ours:
        raise NotTheAgencysWorkspaceError
    row = session.get(SlackConnectionWorkspace, (connection.id, workspace_id))
    if allowed and row is None:
        session.add(
            SlackConnectionWorkspace(
                connection_id=connection.id,
                company_id=workspace_id,
                added_by_user_id=user_id,
            )
        )
    elif not allowed and row is not None:
        session.delete(row)
    session.commit()


def connections_for_workspace(
    *, session: Session, workspace: Company
) -> list[SlackConnection]:
    """The connections this workspace may use, of its own agency, not disconnected."""
    return list(
        session.exec(
            select(SlackConnection)
            .join(
                SlackConnectionWorkspace,
                col(SlackConnectionWorkspace.connection_id) == SlackConnection.id,
            )
            .where(
                SlackConnectionWorkspace.company_id == workspace.id,
                SlackConnection.agency_id == workspace.agency_id,
                SlackConnection.state != SlackConnectionState.disconnected,
            )
            .order_by(col(SlackConnection.connected_at), col(SlackConnection.id))
        ).all()
    )


def token_of(connection: SlackConnection) -> str | None:
    """The bot token, or None when there is none or it cannot be read (the encryption
    key changed): either way Connexity has no access, and one unreadable token must
    not stop the others."""
    if connection.encrypted_token is None:
        return None
    try:
        return decrypt(connection.encrypted_token)
    except InvalidToken:
        logger.warning("The Slack token of connection %s cannot be read", connection.id)
        return None


def mark_needs_reconnecting(
    *, session: Session, connection: SlackConnection, reason: str
) -> None:
    if (
        connection.state == SlackConnectionState.needs_reconnecting
        and connection.state_reason == reason
    ):
        return
    connection.state = SlackConnectionState.needs_reconnecting
    connection.state_reason = reason
    connection.state_changed_at = datetime.now(UTC)
    session.add(connection)
    session.commit()


@dataclass(frozen=True)
class Disconnected:
    token: str | None


def disconnect(*, session: Session, connection: SlackConnection) -> Disconnected:
    """Erase the token, clear the workspaces and mark it disconnected. The row stays,
    so what points at it stays too. Answers the token, for revoking at Slack."""
    token = token_of(connection)
    session.execute(
        delete(SlackConnectionWorkspace).where(
            col(SlackConnectionWorkspace.connection_id) == connection.id
        )
    )
    connection.encrypted_token = None
    connection.state = SlackConnectionState.disconnected
    connection.state_reason = None
    connection.state_changed_at = datetime.now(UTC)
    session.add(connection)
    session.commit()
    return Disconnected(token=token)
