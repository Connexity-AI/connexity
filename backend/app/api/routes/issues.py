"""Issues: all findings with the same symptom on one agent."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from app import crud
from app.api.deps import (
    CurrentCompany,
    CurrentUser,
    SessionDep,
    get_current_user,
    require_approver,
)
from app.crud import alert as crud_alert
from app.crud.check import IssueSummary
from app.models import (
    Category,
    CategoryPublic,
    IssuePublic,
    IssueStateUpdate,
)
from app.models.alert import MuteRequest
from app.models.enums import IssueState
from app.models.issue_list import IssueListPublic, IssuePeriod, IssueStatusFilter
from app.models.issue_page import (
    CountAgainRequest,
    CountedAgainPublic,
    IssuePagePublic,
    NotCountedPublic,
)
from app.services.agent_page import agent_versions
from app.services.checks.registry import get_check
from app.services.false_positive import (
    PAGE,
    MarkRefused,
    bring_back,
    not_counted,
    undo_marks,
)
from app.services.issue_list import IssueFilters, workspace_issues
from app.services.issue_page import issue_page

router = APIRouter(tags=["issues"], dependencies=[Depends(get_current_user)])


def _public(
    summary: IssueSummary, categories: dict[uuid.UUID, Category]
) -> IssuePublic:
    issue = summary.issue
    category = categories[issue.category_id]
    check = get_check(issue.check_type)
    return IssuePublic(
        id=issue.id,
        agent_id=issue.agent_id,
        check_type=issue.check_type,
        title=issue.subject or (check.title if check else ""),
        category=CategoryPublic(
            key=category.key,
            name=category.name,
            position=category.position,
            kind=category.kind,
        ),
        key=issue.key or None,
        state=issue.state,
        resolved_at=issue.resolved_at,
        resolved_version=issue.resolved_version,
        finding_count=summary.finding_count,
        call_count=summary.call_count,
        first_seen_at=summary.first_seen_at,
        last_seen_at=summary.last_seen_at,
        created_at=issue.created_at,
    )


@router.get("/issues", response_model=IssueListPublic)
def list_issues(
    session: SessionDep,
    company_id: CurrentCompany,
    period: IssuePeriod = "30d",
    agent_id: uuid.UUID | None = None,
    category: str | None = Query(default=None, max_length=64),
    severity: Literal["critical", "warning"] | None = None,
    status: IssueStatusFilter = "open",
    q: str | None = Query(default=None, max_length=255),
    version: str | None = Query(
        default=None,
        max_length=64,
        description="Only issues found on this agent version's calls; with agent_id",
    ),
) -> IssueListPublic:
    """The Issues page: the workspace's issues grouped by category, worst first.

    The tiles follow the agent, its version and the period only. ``q`` matches words in
    an issue's title, or its whole id.
    """
    page, _ = workspace_issues(
        session=session,
        company_id=company_id,
        filters=IssueFilters(
            period=period,
            agent_id=agent_id,
            category=category,
            severity=severity,
            status=status,
            query=q,
            version=version,
        ),
    )
    page.version = version
    agent = (
        crud.get_agent(session=session, agent_id=agent_id, company_id=company_id)
        if agent_id
        else None
    )
    if agent is not None:
        page.versions = agent_versions(
            session=session,
            agent=agent,
            live=crud.current_agent_version(session=session, agent_id=agent.id),
        )
    return page


@router.get("/agents/{agent_id}/issues", response_model=list[IssuePublic])
def list_agent_issues(
    session: SessionDep, company_id: CurrentCompany, agent_id: uuid.UUID
) -> list[IssuePublic]:
    """The agent's issues, the one seen most recently first."""
    if (
        crud.get_agent(session=session, agent_id=agent_id, company_id=company_id)
        is None
    ):
        raise HTTPException(status_code=404, detail="Agent not found")
    categories = crud.categories_by_id(session=session)
    return [
        _public(summary, categories)
        for summary in crud.list_issues(session=session, agent_id=agent_id)
    ]


@router.get("/issues/{issue_id}", response_model=IssuePagePublic)
def get_issue(
    session: SessionDep, company_id: CurrentCompany, issue_id: uuid.UUID
) -> IssuePagePublic:
    """One issue's page: tiles, the chain, affected calls per day with marks, the latest
    affected calls with their moment, and history. The last 30 days."""
    issue = crud.get_issue(session=session, issue_id=issue_id, company_id=company_id)
    if issue is None:
        raise HTTPException(status_code=404, detail="Issue not found")
    return issue_page(
        session=session,
        issue=issue,
        summary=crud.summarise_issue(session=session, issue=issue),
    )


@router.post("/issues/{issue_id}/mute", response_model=IssuePagePublic)
def mute_issue(
    session: SessionDep,
    company_id: CurrentCompany,
    current_user: CurrentUser,
    issue_id: uuid.UUID,
    body: MuteRequest,
) -> IssuePagePublic:
    """Mute an issue for alerts for a day, a week or until unmuted, or unmute it. It
    still counts in the score. Anyone in the workspace (Decided by Dmytro,
    2026-12-02)."""
    issue = crud.get_issue(session=session, issue_id=issue_id, company_id=company_id)
    if issue is None:
        raise HTTPException(status_code=404, detail="Issue not found")
    issue = crud_alert.mute_issue(
        session=session,
        issue=issue,
        duration=body.duration,
        by=current_user,
        assistant_name=None,
        reason=None,
    )
    return issue_page(
        session=session,
        issue=issue,
        summary=crud.summarise_issue(session=session, issue=issue),
    )


@router.get("/issues/{issue_id}/not-counted", response_model=NotCountedPublic)
def get_not_counted(
    session: SessionDep,
    company_id: CurrentCompany,
    issue_id: uuid.UUID,
    group: Literal["false_positives", "dismissed"] = Query(),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=PAGE, ge=1, le=100),
) -> NotCountedPublic:
    """One group of the issue's "Not counted" list, newest first: findings marked as
    false positives, or flags the LLM step dismissed. Read only when the list is
    opened."""
    issue = crud.get_issue(session=session, issue_id=issue_id, company_id=company_id)
    if issue is None:
        raise HTTPException(status_code=404, detail="Issue not found")
    return not_counted(
        session=session, issue=issue, group=group, offset=offset, limit=limit
    )


@router.post(
    "/issues/{issue_id}/not-counted/count-again", response_model=CountedAgainPublic
)
def count_again(
    session: SessionDep,
    company_id: CurrentCompany,
    current_user: CurrentUser,
    issue_id: uuid.UUID,
    body: CountAgainRequest,
) -> CountedAgainPublic:
    """Undo marks and bring back dismissed flags: each shows on its call again and
    counts in the score. Recorded on the issue as the person's."""
    issue = crud.get_issue(session=session, issue_id=issue_id, company_id=company_id)
    if issue is None:
        raise HTTPException(status_code=404, detail="Issue not found")
    try:
        undone = (
            undo_marks(
                session=session,
                issue=issue,
                finding_ids=body.finding_ids,
                by=current_user,
                assistant_name=None,
            ).count
            if body.finding_ids
            else 0
        )
        back = (
            bring_back(
                session=session,
                issue=issue,
                call_ids=body.call_ids,
                by=current_user,
                assistant_name=None,
            ).count
            if body.call_ids
            else 0
        )
    except MarkRefused as refused:
        raise HTTPException(status_code=422, detail=refused.error) from refused
    return CountedAgainPublic(undone=undone, brought_back=back)


@router.put("/issues/{issue_id}/state", response_model=IssuePublic)
def set_issue_state(
    session: SessionDep,
    company_id: CurrentCompany,
    current_user: CurrentUser,
    issue_id: uuid.UUID,
    body: IssueStateUpdate,
) -> IssuePublic:
    """Resolve an issue, archive it, or open it again.

    Kept as a decision record. Archiving requires a reason and takes a duration: until
    it spikes (the default) or forever. "Reopened" is not
    something a person sets: it happens when a resolved issue is found again on a call
    that started after the resolution.
    """
    issue = crud.get_issue(session=session, issue_id=issue_id, company_id=company_id)
    if issue is None:
        raise HTTPException(status_code=404, detail="Issue not found")
    if body.state is IssueState.ARCHIVED or issue.state is IssueState.ARCHIVED:
        require_approver(session, current_user, company_id)
    if body.state is IssueState.REOPENED:
        raise HTTPException(
            status_code=422,
            detail="An issue is set to open, resolved or archived, not to reopened",
        )
    reason = (body.reason or "").strip() or None
    if body.state is IssueState.ARCHIVED and reason is None:
        raise HTTPException(
            status_code=422, detail="A reason is required to archive an issue"
        )
    issue = crud.set_issue_state(
        session=session,
        issue_id=issue.id,
        state=body.state,
        version=(body.version or "").strip() or None,
        reason=reason,
        decided_by=current_user,
        until_spike=body.duration != "forever",
    )
    return _public(
        crud.summarise_issue(session=session, issue=issue),
        crud.categories_by_id(session=session),
    )
