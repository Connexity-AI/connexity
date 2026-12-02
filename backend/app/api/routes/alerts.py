"""Settings › Alerts for the web app (plans/2026-12-02-alerts-screens.md).

Anyone in the workspace may do all of it (Decided by Dmytro, 2026-12-02). The rules are
the assistant's own (`app/services/alert_writing.py`), so the two cannot drift.
"""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session

from app import crud
from app.api.deps import CurrentCompany, CurrentUser, SessionDep, get_current_user
from app.core.config import settings
from app.crud import alert as crud_alert
from app.crud import slack as crud_slack
from app.models.agency import AgencyRole
from app.models.alert import (
    Alert,
    AlertChoicesPublic,
    AlertDetailPublic,
    AlertPreviewPublic,
    AlertRowPublic,
    AlertSentPublic,
    AlertSlackPublic,
    AlertsPagePublic,
    AlertTestPublic,
    AlertWherePublic,
    AlertWrite,
    ChannelGroupPublic,
    ChannelPublic,
    ChoicePublic,
    Destination,
    PreviewDayPublic,
    PreviewIssuePublic,
)
from app.models.company import Company
from app.models.enums import IssueState
from app.services import alert_writing, slack
from app.services.alert_sending import burst_label, cannot_deliver
from app.services.alerts import Preview, silent
from app.services.checks.registry import CHECKS
from app.services.issue_list import issue_title

router = APIRouter(
    prefix="/alerts", tags=["alerts"], dependencies=[Depends(get_current_user)]
)


def _workspace(session: Session, company_id: uuid.UUID) -> Company:
    workspace = crud.get_company(session=session, company_id=company_id)
    if workspace is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return workspace


def _alert(session: Session, workspace: Company, alert_id: uuid.UUID) -> Alert:
    alert = crud_alert.get_alert(
        session=session, company_id=workspace.id, alert_id=alert_id
    )
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


def _refused(refused: alert_writing.AlertRefused) -> HTTPException:
    return HTTPException(status_code=refused.status, detail=refused.error)


def _row(
    session: Session,
    workspace: Company,
    alert: Alert,
    where: list[Destination],
    counts: tuple[int, datetime | None],
) -> AlertRowPublic:
    return AlertRowPublic(
        id=alert.id,
        sentence=alert_writing.describe(session, workspace.id, alert, where),
        enabled=alert.enabled,
        state="off"
        if not alert.enabled
        else ("silent" if silent(session, alert) else "on"),
        last_sent_at=counts[1],
        sent_30d=counts[0],
        cannot_deliver=cannot_deliver(session, alert) if alert.enabled else None,
    )


def _detail(session: Session, workspace: Company, alert: Alert) -> AlertDetailPublic:
    where = crud_alert.destinations_of(session=session, alert_ids=[alert.id])[alert.id]
    counts = crud_alert.sent_counts(
        session=session,
        alert_ids=[alert.id],
        since=datetime.now(UTC) - timedelta(days=30),
    )[alert.id]
    connections = crud_alert.connections_by_id(
        session=session, connection_ids={d.slack_connection_id for d in where}
    )
    sent = crud_alert.notifications_for_alert(session=session, alert_id=alert.id)
    titles = {
        i.id: issue_title(i.check_type, i.key, i.subject)
        for i in crud_alert.issues_by_id(
            session=session,
            company_id=workspace.id,
            issue_ids=[n.issue_id for n, _ in sent if n.issue_id],
        ).values()
    }
    return AlertDetailPublic(
        **_row(session, workspace, alert, where, counts).model_dump(),
        when=list(alert.events),
        spike_calls=alert.spike_calls,
        spike_share=alert.spike_share,
        spike_hours=alert.spike_hours,
        how_often=alert.spike_every.value,
        severities=list(alert.severities),
        agent_ids=[uuid.UUID(a) for a in alert.agent_ids],
        kinds=list(alert.kinds),
        issue_ids=[uuid.UUID(i) for i in alert.issue_ids],
        where=[
            AlertWherePublic(
                connection_id=d.slack_connection_id,
                connection_name=connections[d.slack_connection_id].team_name
                if d.slack_connection_id in connections
                else "Slack",
                channel_id=d.channel_id,
                channel_name=d.channel_name,
            )
            for d in where
        ],
        sent=[
            AlertSentPublic(
                event=n.event_kind or n.kind.value,
                label=burst_label(session, n),
                issue_id=n.issue_id,
                issue=titles.get(n.issue_id) if n.issue_id else None,
                events=len(n.event_ids),
                channel=d.channel_name,
                state=n.state.value,
                reason=n.reason,
                at=n.sent_at or n.created_at,
            )
            for n, d in sent
        ],
    )


def _preview_public(sentence: str, result: Preview) -> AlertPreviewPublic:
    return AlertPreviewPublic(
        sentence=sentence,
        summary=result.sentence,
        messages=result.messages,
        issues=result.issues,
        by_day=[PreviewDayPublic(day=d, messages=n) for d, n in result.by_day],
        by_issue=[
            PreviewIssuePublic(issue_id=i, title=t, messages=n)
            for i, t, n in result.by_issue
        ],
        critical_only=result.critical_only,
    )


@router.get("", response_model=AlertsPagePublic)
def read_alerts(
    session: SessionDep, company_id: CurrentCompany, current_user: CurrentUser
) -> AlertsPagePublic:
    """The workspace's alerts, and whether it has a Slack to send to."""
    workspace = _workspace(session, company_id)
    alerts = crud_alert.list_alerts(session=session, company_id=workspace.id)
    ids = [a.id for a in alerts]
    where = crud_alert.destinations_of(session=session, alert_ids=ids)
    counts = crud_alert.sent_counts(
        session=session, alert_ids=ids, since=datetime.now(UTC) - timedelta(days=30)
    )
    membership = crud.get_membership(
        session=session, user_id=current_user.id, agency_id=workspace.agency_id
    )
    connected = any(
        c.state.value == "connected"
        for c in crud_slack.connections_for_workspace(
            session=session, workspace=workspace
        )
    )
    return AlertsPagePublic(
        alerts=[_row(session, workspace, a, where[a.id], counts[a.id]) for a in alerts],
        workspace_name=workspace.name,
        slack=AlertSlackPublic(
            set_up=settings.slack_enabled,
            connected=settings.slack_enabled and connected,
            is_admin=membership is not None and membership.role == AgencyRole.admin,
        ),
    )


@router.get("/choices", response_model=AlertChoicesPublic)
def read_choices(session: SessionDep, company_id: CurrentCompany) -> AlertChoicesPublic:
    """What an alert's Which may name: agents, kinds and the open issues."""
    workspace = _workspace(session, company_id)
    names = crud_alert.agent_names(session=session, company_id=workspace.id)
    live = crud_alert.live_agent_ids(session=session, company_id=workspace.id)
    issues = crud_alert.open_issues(session=session, company_id=workspace.id)
    return AlertChoicesPublic(
        agents=[
            ChoicePublic(id=i, name=n)
            for i, n in sorted(names.items(), key=lambda kv: kv[1].lower())
            if uuid.UUID(i) in live
        ],
        kinds=[
            ChoicePublic(id=c.key, name=c.name)
            for c in crud.list_categories(session=session)
        ]
        + [ChoicePublic(id=c.type, name=c.title) for c in CHECKS],
        issues=[
            ChoicePublic(id=str(i.id), name=issue_title(i.check_type, i.key, i.subject))
            for i in issues
            if i.state is not IssueState.ARCHIVED
        ],
    )


@router.get("/channels", response_model=list[ChannelGroupPublic])
async def read_channels(
    session: SessionDep, company_id: CurrentCompany
) -> list[ChannelGroupPublic]:
    """The Slack channels this workspace may send to, by connection."""
    workspace = _workspace(session, company_id)
    if not settings.slack_enabled:
        return []
    groups: list[ChannelGroupPublic] = []
    for connection in crud_slack.connections_for_workspace(
        session=session, workspace=workspace
    ):
        token = crud_slack.token_of(connection)
        if token is None or connection.state.value != "connected":
            groups.append(
                ChannelGroupPublic(
                    connection_id=connection.id,
                    name=connection.team_name,
                    channels=[],
                    error=connection.state_reason or slack.ACCESS_REMOVED,
                )
            )
            continue
        try:
            channels, _ = await slack.list_channels(token)
        except slack.SlackError as error:
            if error.needs_reconnecting:
                crud_slack.mark_needs_reconnecting(
                    session=session, connection=connection, reason=error.message
                )
            groups.append(
                ChannelGroupPublic(
                    connection_id=connection.id,
                    name=connection.team_name,
                    channels=[],
                    error=error.message,
                )
            )
            continue
        groups.append(
            ChannelGroupPublic(
                connection_id=connection.id,
                name=connection.team_name,
                channels=[
                    ChannelPublic(id=c.id, name=c.name, private=c.private)
                    for c in channels
                ],
            )
        )
    return groups


@router.post("/preview", response_model=AlertPreviewPublic)
async def preview_alert(
    session: SessionDep,
    company_id: CurrentCompany,
    current_user: CurrentUser,
    body: AlertWrite,
) -> AlertPreviewPublic:
    """What the parts would have sent in the last 30 days. Saves nothing."""
    workspace = _workspace(session, company_id)
    try:
        written = await alert_writing.write_alert(
            session,
            workspace=workspace,
            user=current_user,
            body=body.model_copy(update={"save": False, "delete": False}),
            by_assistant=False,
        )
    except alert_writing.AlertRefused as refused:
        raise _refused(refused) from refused
    return _preview_public(written.sentence, written.preview)


@router.get("/{alert_id}", response_model=AlertDetailPublic)
def read_alert(
    session: SessionDep, company_id: CurrentCompany, alert_id: uuid.UUID
) -> AlertDetailPublic:
    workspace = _workspace(session, company_id)
    return _detail(session, workspace, _alert(session, workspace, alert_id))


async def _write(
    session: Session, workspace: Company, user: CurrentUser, body: AlertWrite
) -> AlertDetailPublic:
    try:
        written = await alert_writing.write_alert(
            session,
            workspace=workspace,
            user=user,
            body=body.model_copy(update={"save": True, "delete": False}),
            by_assistant=False,
        )
    except alert_writing.AlertRefused as refused:
        raise _refused(refused) from refused
    assert written.alert is not None
    return _detail(session, workspace, written.alert)


@router.post("", response_model=AlertDetailPublic)
async def create_alert(
    session: SessionDep,
    company_id: CurrentCompany,
    current_user: CurrentUser,
    body: AlertWrite,
) -> AlertDetailPublic:
    workspace = _workspace(session, company_id)
    return await _write(
        session, workspace, current_user, body.model_copy(update={"alert_id": None})
    )


@router.put("/{alert_id}", response_model=AlertDetailPublic)
async def update_alert(
    session: SessionDep,
    company_id: CurrentCompany,
    current_user: CurrentUser,
    alert_id: uuid.UUID,
    body: AlertWrite,
) -> AlertDetailPublic:
    """Change an alert: only the parts given change; `enabled` turns it off or on."""
    workspace = _workspace(session, company_id)
    _alert(session, workspace, alert_id)
    return await _write(
        session, workspace, current_user, body.model_copy(update={"alert_id": alert_id})
    )


@router.delete("/{alert_id}", status_code=204)
async def delete_alert(
    session: SessionDep,
    company_id: CurrentCompany,
    current_user: CurrentUser,
    alert_id: uuid.UUID,
) -> Response:
    workspace = _workspace(session, company_id)
    _alert(session, workspace, alert_id)
    try:
        await alert_writing.write_alert(
            session,
            workspace=workspace,
            user=current_user,
            body=AlertWrite(alert_id=alert_id, delete=True),
            by_assistant=False,
        )
    except alert_writing.AlertRefused as refused:
        raise _refused(refused) from refused
    return Response(status_code=204)


@router.post("/test", response_model=AlertTestPublic)
async def test_draft(
    session: SessionDep,
    company_id: CurrentCompany,
    current_user: CurrentUser,
    body: AlertWrite,
) -> AlertTestPublic:
    """A test of parts not saved yet, to their channels."""
    workspace = _workspace(session, company_id)
    try:
        channels = await alert_writing.send_draft_test(
            session,
            workspace=workspace,
            body=body,
            sender=current_user.full_name or current_user.email,
        )
    except alert_writing.AlertRefused as refused:
        raise _refused(refused) from refused
    return AlertTestPublic(channels=channels)


@router.post("/{alert_id}/test", response_model=AlertTestPublic)
async def test_alert(
    session: SessionDep,
    company_id: CurrentCompany,
    current_user: CurrentUser,
    alert_id: uuid.UUID,
) -> AlertTestPublic:
    """A test of the alert's message to each of its channels."""
    workspace = _workspace(session, company_id)
    alert = _alert(session, workspace, alert_id)
    try:
        channels = await alert_writing.send_test(
            session,
            workspace=workspace,
            alert=alert,
            sender=current_user.full_name or current_user.email,
        )
    except alert_writing.AlertRefused as refused:
        raise _refused(refused) from refused
    return AlertTestPublic(channels=channels)
