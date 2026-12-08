from __future__ import annotations

from connexity_mcp_server.client import ConnexityBackendClient
from connexity_mcp_server.models import (
    InvitePeopleResult,
    ListAlertsResult,
    ListDestinationsResult,
    ListPeopleResult,
    SendTestMessageResult,
    WriteAlertResult,
    PrepareWorkspaceDeletionResult,
    RemovePersonResult,
    UpdatePersonResult,
    AddAgentsResult,
    AgentToAdd,
    ConnectVoicePlatformResult,
    CreateWorkspaceResult,
    GetCallResult,
    GetNextTaskResult,
    ListTasksResult,
    GetDashboardResult,
    GetUsageResult,
    GetReadinessResult,
    AgentResult,
    AnswerClarificationsResult,
    AnswerToGive,
    IssueResult,
    ListClarificationsResult,
    QuestionToRaise,
    RaiseClarificationsResult,
    SpecResult,
    SpecRuleToWrite,
    ListAgentsResult,
    ListCallsResult,
    ReadCallsResult,
    ListCategoriesResult,
    ListIssuesResult,
    ListWorkspacesResult,
    ScanCallsResult,
    ListScenariosResult,
    RunScenariosResult,
    SendFeedbackResult,
    TestRunsResult,
    ScenarioSetResult,
    ScenarioToWrite,
    WriteScenariosResult,
)


async def list_workspaces(client: ConnexityBackendClient) -> ListWorkspacesResult:
    return ListWorkspacesResult.model_validate(await client.list_workspaces())


async def create_workspace(
    client: ConnexityBackendClient, name: str, agency_id: str | None = None
) -> CreateWorkspaceResult:
    return CreateWorkspaceResult.model_validate(
        await client.create_workspace(name=name, agency_id=agency_id)
    )


async def connect_voice_platform(
    client: ConnexityBackendClient, workspace_id: str, platform: str, api_key: str
) -> ConnectVoicePlatformResult:
    return ConnectVoicePlatformResult.model_validate(
        await client.connect_voice_platform(
            workspace_id=workspace_id, platform=platform, api_key=api_key
        )
    )


async def add_agents(
    client: ConnexityBackendClient, workspace_id: str, agents: list[AgentToAdd]
) -> AddAgentsResult:
    payload = [agent.model_dump(exclude_none=True) for agent in agents]
    return AddAgentsResult.model_validate(
        await client.add_agents(workspace_id=workspace_id, agents=payload)
    )


async def list_tasks(
    client: ConnexityBackendClient,
    workspace_id: str,
    cursor: str | None = None,
    limit: int = 25,
) -> ListTasksResult:
    return ListTasksResult.model_validate(
        await client.list_tasks(workspace_id=workspace_id, cursor=cursor, limit=limit)
    )


async def move_task(
    client: ConnexityBackendClient,
    workspace_id: str,
    key: str,
    before: str | None = None,
) -> ListTasksResult:
    return ListTasksResult.model_validate(
        await client.move_task(workspace_id=workspace_id, key=key, before=before)
    )


async def get_next_task(
    client: ConnexityBackendClient, workspace_id: str, session: str | None = None
) -> GetNextTaskResult:
    return GetNextTaskResult.model_validate(
        await client.get_next_task(workspace_id=workspace_id, session=session)
    )


async def get_readiness(
    client: ConnexityBackendClient, workspace_id: str
) -> GetReadinessResult:
    return GetReadinessResult.model_validate(
        await client.get_readiness(workspace_id=workspace_id)
    )


async def get_dashboard(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str | None = None,
    period: str | None = None,
) -> GetDashboardResult:
    return GetDashboardResult.model_validate(
        await client.get_dashboard(
            workspace_id=workspace_id, agent_id=agent_id, period=period
        )
    )


async def get_usage(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str | None = None,
    period: str | None = None,
    month: str | None = None,
    cursor: str | None = None,
    limit: int | None = None,
    agency: bool | None = None,
    agency_period: str | None = None,
) -> GetUsageResult:
    return GetUsageResult.model_validate(
        await client.get_usage(
            workspace_id=workspace_id,
            agent_id=agent_id,
            period=period,
            month=month,
            cursor=cursor,
            limit=limit,
            agency=agency,
            agency_period=agency_period,
        )
    )


async def list_agents(
    client: ConnexityBackendClient,
    workspace_id: str,
    query: str | None = None,
    period: str | None = None,
    cursor: str | None = None,
    limit: int = 25,
) -> ListAgentsResult:
    payload = await client.list_agents(
        workspace_id=workspace_id,
        query=query,
        period=period,
        cursor=cursor,
        limit=max(1, min(limit, 100)),
    )
    return ListAgentsResult.model_validate(payload)


async def scan_calls(
    client: ConnexityBackendClient, workspace_id: str
) -> ScanCallsResult:
    return ScanCallsResult.model_validate(
        await client.scan_calls(workspace_id=workspace_id)
    )


async def list_categories(
    client: ConnexityBackendClient, workspace_id: str
) -> ListCategoriesResult:
    return ListCategoriesResult.model_validate(
        await client.list_categories(workspace_id=workspace_id)
    )


async def list_issues(
    client: ConnexityBackendClient,
    workspace_id: str,
    query: str | None = None,
    agent_id: str | None = None,
    category: str | None = None,
    severity: str | None = None,
    status: str | None = None,
    period: str | None = None,
    version: str | None = None,
    cursor: str | None = None,
    limit: int | None = None,
) -> ListIssuesResult:
    return ListIssuesResult.model_validate(
        await client.list_issues(
            workspace_id=workspace_id,
            query=query,
            agent_id=agent_id,
            category=category,
            severity=severity,
            status=status,
            period=period,
            version=version,
            cursor=cursor,
            limit=limit,
        )
    )


async def list_calls(
    client: ConnexityBackendClient,
    workspace_id: str,
    query: str | None = None,
    agent_id: str | None = None,
    result: str | None = None,
    category: str | None = None,
    period: str | None = None,
    issue_id: str | None = None,
    version: str | None = None,
    cursor: str | None = None,
    limit: int | None = None,
) -> ListCallsResult:
    return ListCallsResult.model_validate(
        await client.list_calls(
            workspace_id=workspace_id,
            query=query,
            agent_id=agent_id,
            result=result,
            category=category,
            period=period,
            issue_id=issue_id,
            version=version,
            cursor=cursor,
            limit=limit,
        )
    )


async def read_calls(
    client: ConnexityBackendClient,
    workspace_id: str,
    query: str | None = None,
    agent_id: str | None = None,
    result: str | None = None,
    category: str | None = None,
    period: str | None = None,
    issue_id: str | None = None,
    version: str | None = None,
    test_run_id: str | None = None,
    failed_only: bool | None = None,
    cursor: str | None = None,
    limit: int | None = None,
) -> ReadCallsResult:
    return ReadCallsResult.model_validate(
        await client.read_calls(
            workspace_id=workspace_id,
            query=query,
            agent_id=agent_id,
            result=result,
            category=category,
            period=period,
            issue_id=issue_id,
            version=version,
            test_run_id=test_run_id,
            failed_only=failed_only,
            cursor=cursor,
            limit=limit,
        )
    )


async def get_call(
    client: ConnexityBackendClient, workspace_id: str, call_id: str
) -> GetCallResult:
    return GetCallResult.model_validate(
        await client.get_call(workspace_id=workspace_id, call_id=call_id)
    )


async def get_issue(
    client: ConnexityBackendClient,
    workspace_id: str,
    issue_id: str,
    since_version: str | None = None,
    not_counted: str | None = None,
    offset: int = 0,
) -> IssueResult:
    return IssueResult.model_validate(
        await client.get_issue(
            workspace_id=workspace_id,
            issue_id=issue_id,
            since_version=since_version,
            not_counted=not_counted,
            offset=offset,
        )
    )


async def mark_false_positives(
    client: ConnexityBackendClient,
    workspace_id: str,
    issue_id: str,
    finding_ids: list[str],
    reason: str,
    clarification_id: str | None = None,
    approved: bool = False,
) -> IssueResult:
    return IssueResult.model_validate(
        await client.mark_false_positives(
            workspace_id=workspace_id,
            issue_id=issue_id,
            finding_ids=finding_ids,
            reason=reason,
            clarification_id=clarification_id,
            approved=approved,
        )
    )


async def undo_mark_false_positives(
    client: ConnexityBackendClient,
    workspace_id: str,
    issue_id: str,
    finding_ids: list[str] | None = None,
    dismissed_call_ids: list[str] | None = None,
) -> IssueResult:
    return IssueResult.model_validate(
        await client.undo_mark_false_positives(
            workspace_id=workspace_id,
            issue_id=issue_id,
            finding_ids=finding_ids or [],
            dismissed_call_ids=dismissed_call_ids or [],
        )
    )


async def archive_issue(
    client: ConnexityBackendClient,
    workspace_id: str,
    issue_id: str,
    reason: str,
    duration: str = "until_spike",
) -> IssueResult:
    return IssueResult.model_validate(
        await client.archive_issue(
            workspace_id=workspace_id,
            issue_id=issue_id,
            reason=reason,
            duration=duration,
        )
    )


async def mark_issue_fixed(
    client: ConnexityBackendClient,
    workspace_id: str,
    issue_id: str,
    version: str,
    note: str | None = None,
) -> IssueResult:
    return IssueResult.model_validate(
        await client.mark_issue_fixed(
            workspace_id=workspace_id, issue_id=issue_id, version=version, note=note
        )
    )


async def unarchive_issue(
    client: ConnexityBackendClient,
    workspace_id: str,
    issue_id: str,
    reason: str | None = None,
) -> IssueResult:
    return IssueResult.model_validate(
        await client.unarchive_issue(
            workspace_id=workspace_id, issue_id=issue_id, reason=reason
        )
    )


async def get_spec(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str,
    version: int | None = None,
    compare: int | None = None,
) -> SpecResult:
    return SpecResult.model_validate(
        await client.get_spec(
            workspace_id=workspace_id,
            agent_id=agent_id,
            version=version,
            compare=compare,
        )
    )


async def write_spec(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str,
    rules: list[SpecRuleToWrite],
    agent_version: str | None = None,
) -> SpecResult:
    return SpecResult.model_validate(
        await client.write_spec(
            workspace_id=workspace_id,
            agent_id=agent_id,
            rules=[rule.model_dump(exclude_none=True) for rule in rules],
            agent_version=agent_version,
        )
    )


async def mark_critical_rules(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str,
    critical: list[str],
    not_critical: list[str],
) -> SpecResult:
    return SpecResult.model_validate(
        await client.mark_critical_rules(
            workspace_id=workspace_id,
            agent_id=agent_id,
            critical=critical,
            not_critical=not_critical,
        )
    )


async def get_agent(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str,
    period: str | None = None,
    version: str | None = None,
) -> AgentResult:
    return AgentResult.model_validate(
        await client.get_agent(
            workspace_id=workspace_id,
            agent_id=agent_id,
            period=period,
            version=version,
        )
    )


async def raise_clarifications(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str,
    questions: list[QuestionToRaise],
) -> RaiseClarificationsResult:
    return RaiseClarificationsResult.model_validate(
        await client.raise_clarifications(
            workspace_id=workspace_id,
            agent_id=agent_id,
            questions=[q.model_dump(exclude_none=True) for q in questions],
        )
    )


async def list_clarifications(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str | None = None,
    state: str | None = None,
    cursor: str | None = None,
    limit: int | None = None,
) -> ListClarificationsResult:
    return ListClarificationsResult.model_validate(
        await client.list_clarifications(
            workspace_id=workspace_id,
            agent_id=agent_id,
            state=state,
            cursor=cursor,
            limit=limit,
        )
    )


async def answer_clarifications(
    client: ConnexityBackendClient,
    workspace_id: str,
    answers: list[AnswerToGive],
) -> AnswerClarificationsResult:
    return AnswerClarificationsResult.model_validate(
        await client.answer_clarifications(
            workspace_id=workspace_id,
            # `proposed` only when set, so a backend from before it reads every answer.
            answers=[a.model_dump(exclude_defaults=True) for a in answers],
        )
    )


async def write_scenarios(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str,
    scenarios: list[ScenarioToWrite],
) -> WriteScenariosResult:
    return WriteScenariosResult.model_validate(
        await client.write_scenarios(
            workspace_id=workspace_id,
            agent_id=agent_id,
            scenarios=[s.model_dump(exclude_none=True) for s in scenarios],
        )
    )


async def list_scenarios(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str,
    rule_key: str | None = None,
    set_name: str | None = None,
    cursor: str | None = None,
    limit: int | None = None,
) -> ListScenariosResult:
    return ListScenariosResult.model_validate(
        await client.list_scenarios(
            workspace_id=workspace_id,
            agent_id=agent_id,
            rule_key=rule_key,
            set_name=set_name,
            cursor=cursor,
            limit=limit,
        )
    )


async def write_scenario_set(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str,
    name: str,
    scenario_ids: list[str],
    description: str | None = None,
) -> ScenarioSetResult:
    return ScenarioSetResult.model_validate(
        await client.write_scenario_set(
            workspace_id=workspace_id,
            agent_id=agent_id,
            name=name,
            scenario_ids=scenario_ids,
            description=description,
        )
    )


async def run_scenarios(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str,
    set_name: str | None = None,
    scenario_ids: list[str] | None = None,
    all_scenarios: bool = False,
    repeats: int | None = None,
    version: int | None = None,
    session: str | None = None,
    stop: str | None = None,
) -> RunScenariosResult:
    return RunScenariosResult.model_validate(
        await client.run_scenarios(
            workspace_id=workspace_id,
            agent_id=agent_id,
            set_name=set_name,
            scenario_ids=scenario_ids,
            all_scenarios=all_scenarios,
            repeats=repeats,
            version=version,
            session=session,
            stop=stop,
        )
    )


async def get_test_runs(
    client: ConnexityBackendClient,
    workspace_id: str,
    agent_id: str,
    run_id: str | None = None,
    version: str | None = None,
    status_only: bool | None = None,
    cursor: str | None = None,
    limit: int | None = None,
) -> TestRunsResult:
    return TestRunsResult.model_validate(
        await client.get_test_runs(
            workspace_id=workspace_id,
            agent_id=agent_id,
            run_id=run_id,
            version=version,
            status_only=status_only,
            cursor=cursor,
            limit=limit,
        )
    )


async def send_feedback(
    client: ConnexityBackendClient,
    workspace_id: str,
    kind: str,
    title: str,
    what_happened: str | None = None,
    wanted: str | None = None,
    tool: str | None = None,
    error: str | None = None,
    ids: list[str] | None = None,
    session: str | None = None,
) -> SendFeedbackResult:
    return SendFeedbackResult.model_validate(
        await client.send_feedback(
            workspace_id=workspace_id,
            kind=kind,
            title=title,
            what_happened=what_happened,
            wanted=wanted,
            tool=tool,
            error=error,
            ids=ids,
            session=session,
        )
    )


async def list_people(
    client: ConnexityBackendClient, workspace_id: str
) -> ListPeopleResult:
    return ListPeopleResult.model_validate(
        await client.list_people(workspace_id=workspace_id)
    )


async def invite_people(
    client: ConnexityBackendClient,
    workspace_id: str,
    emails: list[str],
    role: str = "member",
    all_workspaces: bool = True,
    workspace_ids: list[str] | None = None,
    can_approve: bool = False,
) -> InvitePeopleResult:
    return InvitePeopleResult.model_validate(
        await client.invite_people(
            workspace_id=workspace_id,
            emails=emails,
            role=role,
            all_workspaces=all_workspaces,
            workspace_ids=workspace_ids or [],
            can_approve=can_approve,
        )
    )


async def update_person(
    client: ConnexityBackendClient,
    workspace_id: str,
    person_id: str,
    role: str | None = None,
    all_workspaces: bool | None = None,
    workspace_ids: list[str] | None = None,
    can_approve: bool | None = None,
) -> UpdatePersonResult:
    given = {
        "role": role,
        "all_workspaces": all_workspaces,
        "workspace_ids": workspace_ids,
        "can_approve": can_approve,
    }
    return UpdatePersonResult.model_validate(
        await client.update_person(
            workspace_id=workspace_id,
            person_id=person_id,
            changes={k: v for k, v in given.items() if v is not None},
        )
    )


async def remove_person(
    client: ConnexityBackendClient, workspace_id: str, person_id: str
) -> RemovePersonResult:
    return RemovePersonResult.model_validate(
        await client.remove_person(workspace_id=workspace_id, person_id=person_id)
    )


async def prepare_workspace_deletion(
    client: ConnexityBackendClient, workspace_id: str
) -> PrepareWorkspaceDeletionResult:
    return PrepareWorkspaceDeletionResult.model_validate(
        await client.prepare_workspace_deletion(workspace_id=workspace_id)
    )


async def list_destinations(
    client: ConnexityBackendClient,
    workspace_id: str,
    connection_id: str | None = None,
    cursor: str | None = None,
) -> ListDestinationsResult:
    return ListDestinationsResult.model_validate(
        await client.list_destinations(
            workspace_id=workspace_id, connection_id=connection_id, cursor=cursor
        )
    )


async def send_test_message(
    client: ConnexityBackendClient,
    workspace_id: str,
    connection_id: str | None = None,
    channel_id: str | None = None,
    alert_id: str | None = None,
) -> SendTestMessageResult:
    return SendTestMessageResult.model_validate(
        await client.send_test_message(
            workspace_id=workspace_id,
            connection_id=connection_id,
            channel_id=channel_id,
            alert_id=alert_id,
        )
    )


async def list_alerts(
    client: ConnexityBackendClient, workspace_id: str, alert_id: str | None = None
) -> ListAlertsResult:
    return ListAlertsResult.model_validate(
        await client.list_alerts(workspace_id=workspace_id, alert_id=alert_id)
    )


async def write_alert(
    client: ConnexityBackendClient, workspace_id: str, **fields: object
) -> WriteAlertResult:
    """Only the inputs given are sent: one left out keeps the alert's value."""
    body = {k: v for k, v in fields.items() if v is not None}
    return WriteAlertResult.model_validate(
        await client.write_alert(workspace_id=workspace_id, body=body)
    )


async def mute_issue(
    client: ConnexityBackendClient,
    workspace_id: str,
    issue_id: str,
    duration: str,
    approved: bool = False,
    reason: str | None = None,
) -> IssueResult:
    return IssueResult.model_validate(
        await client.mute_issue(
            workspace_id=workspace_id,
            issue_id=issue_id,
            duration=duration,
            approved=approved,
            reason=reason,
        )
    )
