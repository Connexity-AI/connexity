from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class Answer(BaseModel, Generic[T]):
    """The standard answer of every Connexity tool."""

    data: T = Field(description="The facts: the result of the call")
    rules: list[str] = Field(
        default_factory=list,
        description="The rules that apply to what was returned. Follow them.",
    )
    next_steps: list[str] = Field(
        default_factory=list,
        description="What you can do next, in order, naming the tool to call",
    )
    guide: str = Field(description="URI of the guide for this part of Connexity")
    next_cursor: str | None = Field(
        default=None,
        description="On lists: pass as `cursor` for the next page; empty on the last",
    )


class AgencyRef(BaseModel):
    id: str
    name: str


class Workspace(BaseModel):
    id: str
    name: str
    agency: AgencyRef = Field(
        description="The agency the workspace belongs to; an agency has one "
        "workspace per client"
    )
    role: str = Field(
        description="The person's role in that agency: `admin` (manages people and "
        "billing, creates workspaces) or `member` (works in their workspaces)"
    )
    can_approve: bool = Field(
        description="Whether the person may make the critical decisions in this "
        "workspace"
    )
    score: int | None = None
    score_change: int | None = None


class Agent(BaseModel):
    id: str
    name: str
    platform: str | None = None
    platform_agent_id: str | None = None
    platform_agent_name: str | None = None
    spec: str | None = None
    spec_version: int | None = None
    type: str | None = None
    calls: int | None = None
    latency_p50: float | None = Field(
        default=None, description="p50 over every reply in the period, in seconds"
    )
    latency_p95: float | None = Field(
        default=None, description="p95 over every reply in the period, in seconds"
    )
    live_version: str | None = None
    live_since: datetime | None = None
    score: int | None = None
    score_change: int | None = None
    critical_issues: int = Field(
        default=0,
        description="Open or reopened critical issues that showed in the period",
    )
    created_at: datetime


class ScoreMove(BaseModel):
    issue_id: str
    title: str
    points: float
    calls: int


class Score(BaseModel):
    """An agent's or a workspace's score for a period (none before onboarding is
    complete or without a checked call; `why_none` says which)."""

    score: int | None = None
    change: int | None = None
    previous: int | None = None
    period: str
    checked_calls: int = 0
    failed_calls: int = 0
    degraded_calls: int = 0
    moves: list[ScoreMove] = Field(default_factory=list)
    why_none: str | None = None


class ReadinessStep(BaseModel):
    key: str
    name: str
    state: str = Field(description="done, in_progress or not_started")
    detail: str | None = None


class Readiness(BaseModel):
    steps: list[ReadinessStep]
    done: int
    total: int
    percent: int
    first_scan_done: bool
    mcp_url: str | None = None


class Connection(BaseModel):
    platform: str
    masked_api_key: str
    replaced_earlier_key: bool
    connected_by: str | None = None


class AgentToAdd(BaseModel):
    platform_agent_id: str = Field(description="The agent's id in Retell")
    name: str | None = Field(
        default=None, description="Defaults to the agent's name in Retell"
    )


class RefusedAgent(BaseModel):
    platform_agent_id: str
    reason: str


class AddedAgents(BaseModel):
    added: list[Agent] = Field(default_factory=list)
    already_added: list[Agent] = Field(default_factory=list)
    refused: list[RefusedAgent] = Field(default_factory=list)


class AgentScan(BaseModel):
    agent_id: str
    name: str
    stored: int
    total: int | None = None
    finished: bool


class ScanProgress(BaseModel):
    agents: list[AgentScan] = Field(default_factory=list)
    stored_this_step: int
    finished: bool
    calls_without_versions: int = 0


class WorstFinding(BaseModel):
    title: str
    key: str | None = None
    category: str
    severity: str
    found_by: str


class IssueMoment(BaseModel):
    at_seconds: float
    times: int


class IssueFindingOnCall(BaseModel):
    id: str | None = Field(
        default=None,
        description="The finding, for `mark_false_positives` and "
        "`undo_mark_false_positives`",
    )
    event_ids: list[str] = Field(default_factory=list)
    detail: dict[str, Any] | None = None
    effect: str
    check_version: int


class CallItem(BaseModel):
    id: str
    started_at: str
    agent_id: str
    agent_name: str
    caller_last_four: str | None = None
    duration_seconds: int | None = None
    result: str
    worst_finding: WorstFinding | None = None
    moment: IssueMoment | None = None
    agent_version: str | None = Field(
        default=None, description="The agent version the call ran on"
    )
    # With an issue filter: that issue's findings on the call.
    issue_findings: list[IssueFindingOnCall] | None = None


class CallTiles(BaseModel):
    calls: int
    failed: int
    degraded: int
    clean: int
    unchecked: int


class Calls(BaseModel):
    tiles: CallTiles
    calls: list[CallItem] = Field(default_factory=list)


class KeyValue(BaseModel):
    key: str
    value: str


class LatencyPart(BaseModel):
    kind: str = Field(
        description="speech_to_text, model, tool, agent_speech, voice or unexplained"
    )
    duration_ms: int
    at_seconds: float | None = None
    tool: str | None = Field(default=None, description="For a tool part: its name")
    tool_status: str | None = None


class TurnTaking(BaseModel):
    responsiveness: float | None = None
    dynamic_responsiveness: bool | None = None
    interruption_sensitivity: float | None = None
    noise_cancellation: str | None = None
    speech_to_text_mode: str | None = None
    silence_reminder_ms: int | None = None


class SlowResponse(BaseModel):
    silence_ms: int = Field(
        description="From the caller's last word to the agent's first sound"
    )
    wait_ms: int = Field(description="To the agent's real answer")
    cause: str = Field(description="tool:<name>, model, speech_to_text, voice or unknown")
    parts: list[LatencyPart] = Field(default_factory=list)
    from_platform: bool = Field(
        description="false: drawn from tool timestamps, the rest unexplained"
    )
    tools: list[str] = Field(default_factory=list, description="Tools in the wait")


class CallEntry(BaseModel):
    kind: str
    at_seconds: float
    end_seconds: float | None = None
    speaker: str | None = None
    text: str | None = None
    tool: str | None = None
    status: str | None = None
    duration_ms: int | None = None
    arguments: list[KeyValue] = Field(default_factory=list)
    result: list[KeyValue] = Field(default_factory=list)
    workflow: str | None = None
    finding_ids: list[str] = Field(default_factory=list)
    latency: list[LatencyPart] = Field(
        default_factory=list,
        description="An agent answer: where the wait before it went, in order",
    )


class CallFinding(BaseModel):
    id: str
    at_seconds: float
    text: str
    category: str
    severity: str
    found_by: str
    entry_index: int | None = None
    issue_id: str | None = None
    probability: float | None = Field(
        default=None,
        description="A broken spec rule the classifier found: its probability",
    )
    whole_call: bool = Field(
        default=False,
        description="A broken spec rule with no moment in the call: found by the "
        "classifier alone, or the LLM named no line",
    )
    reason: str | None = Field(
        default=None,
        description="A broken spec rule an LLM confirmed or found: why, in its words",
    )
    model: str | None = Field(
        default=None, description="A broken spec rule: the model that found it"
    )
    confirmed_by: str | None = Field(
        default=None,
        description="A broken spec rule: the LLM that confirmed the classifier's flag",
    )
    entry_indexes: list[int] = Field(
        default_factory=list,
        description="Every timeline entry it rests on; entry_index is the last",
    )
    slow: SlowResponse | None = Field(
        default=None, description="A slow response: its wait, part by part"
    )


class SimulatedVerdict(BaseModel):
    key: str
    text: str | None = Field(default=None, description="The rule, as the run judged it")
    critical: bool = False
    outcome: str = Field(description="passed, failed or did_not_come_up")
    reason: str | None = Field(default=None, description="The judge's reason")
    mark: str | None = Field(
        default=None,
        description="default_fake: it rests on a tool the scenario did not fake, so it "
        "is not evidence",
    )
    entry_indexes: list[int] = Field(
        default_factory=list, description="The entries the verdict rests on"
    )


class SimulatedLine(BaseModel):
    """Set on a simulated call: the run and scenario it belongs to."""

    run_id: str
    scenario_name: str
    verdicts: list[SimulatedVerdict] = Field(
        default_factory=list, description="Failed first"
    )
    stopped: str | None = Field(
        default=None,
        description="Why the conversation stopped before it could be judged",
    )


class CallDetail(BaseModel):
    id: str
    agent_id: str
    agent_name: str
    started_at: str
    duration_seconds: int | None = None
    caller_last_four: str | None = None
    result: str
    version: str | None = None
    has_recording: bool
    turn_taking: TurnTaking | None = Field(
        default=None, description="The agent version's turn-taking settings"
    )
    entries: list[CallEntry] = Field(default_factory=list)
    findings: list[CallFinding] = Field(default_factory=list)
    simulated: SimulatedLine | None = Field(
        default=None,
        description="Set on a simulated call: no recording, no timing, no caller",
    )


class Issue(BaseModel):
    id: str
    agent_id: str
    agent_name: str
    title: str
    check_type: str
    key: str | None = None
    category: str
    severity: str
    found_by: str
    state: str
    resolved_version: str | None = None
    calls_affected: int
    calls_total: int
    last_seen_at: str | None = None


class IssueTiles(BaseModel):
    open: int
    critical: int
    reopened: int
    resolved: int
    calls_affected: int
    calls: int


class Issues(BaseModel):
    tiles: IssueTiles
    issues: list[Issue] = Field(default_factory=list)


class Category(BaseModel):
    key: str
    name: str
    position: int
    kind: str


class TaskRef(BaseModel):
    key: str
    title: str


class Task(BaseModel):
    key: str
    kind: str = Field(
        description=(
            "incident, issue_fix, onboarding, spec, clarifications, calls_to_review or "
            "tests"
        )
    )
    title: str
    position: int | None = None
    agent_id: str | None = None
    agent_name: str | None = None
    facts: list[str] = Field(default_factory=list)
    waiting_for_person: bool = False
    blocks: list[TaskRef] = Field(default_factory=list)
    blocks_count: int = 0
    blocked_by: list[TaskRef] = Field(default_factory=list)
    blocked_by_count: int = 0


class EndedTask(BaseModel):
    title: str
    state: str = Field(description="done or returned")


class TaskCounts(BaseModel):
    to_do: int = 0
    waiting_for_person: int = 0
    in_progress_elsewhere: int = 0
    blocked: int = 0


class HeldTask(BaseModel):
    task: Task
    person: str
    assistant: str
    session: str = ""


class NextTask(BaseModel):
    task: Task | None = None
    previous: EndedTask | None = None
    waiting_for_person: list[Task] = Field(default_factory=list)
    counts: TaskCounts
    in_progress: list[HeldTask] = Field(default_factory=list)
    readiness_percent: int | None = None


ListWorkspacesResult = Answer[list[Workspace]]
AddAgentsResult = Answer[AddedAgents]
ConnectVoicePlatformResult = Answer[Connection]
GetReadinessResult = Answer[Readiness]


class DashboardStep(BaseModel):
    key: str
    label: str
    done: bool


class DashboardOnboarding(BaseModel):
    steps: list[DashboardStep] = Field(default_factory=list)
    areas_checked: int = 0
    areas_total: int = 0


class DashboardLatency(BaseModel):
    p50: float | None = None
    p95: float | None = None
    answers: int = 0


class DashboardDay(BaseModel):
    day: str
    calls: int
    failed: int
    degraded: int


class DashboardMark(BaseModel):
    day: str
    version: str
    agent_name: str


class DashboardArea(BaseModel):
    key: str
    name: str
    status: str
    waits_for: str | None = None
    failed: int = 0
    degraded: int = 0
    share: float | None = None
    top_issue_id: str | None = None
    top_issue_title: str | None = None


class Dashboard(BaseModel):
    """Where the workspace stands, for all agents or one, over the period."""

    period: str
    agent_id: str | None = None
    agents: list[dict[str, str]] = Field(default_factory=list)
    agents_counted: int = 0
    calls: int = 0
    onboarding: DashboardOnboarding | None = None
    score: Score | None = None
    failed: int = 0
    failed_share: float | None = None
    degraded: int = 0
    degraded_share: float | None = None
    latency: DashboardLatency | None = None
    days: list[DashboardDay] = Field(default_factory=list)
    marks: list[DashboardMark] = Field(default_factory=list)
    areas: list[DashboardArea] = Field(default_factory=list)


GetDashboardResult = Answer[Dashboard]


class UsageLine(BaseModel):
    """One meter over the period."""

    meter: str = Field(
        description="observed_minutes, simulated_caller_messages or "
        "voice_simulation_minutes"
    )
    unit: str = Field(description="What one unit is, in words")
    quantity: int
    unit_price_usd: float = Field(description="List price of one unit")
    cost_usd: float = Field(description="quantity times the list price")


class UsageAgent(BaseModel):
    agent_id: str
    name: str
    lines: list[UsageLine] = Field(default_factory=list)
    cost_usd: float = 0.0


class UsageRun(BaseModel):
    """One test run's usage in the period."""

    run_id: str
    agent_id: str
    agent_name: str
    set_name: str | None = None
    started_at: str
    simulated_calls: int
    caller_messages: int
    cost_usd: float


class UsageMover(BaseModel):
    """One of the things that added most to the period's cost."""

    kind: str = Field(description="'run' or 'calls' (an agent's real calls on a day)")
    line: str = Field(description="It in one sentence, with units and dollars")
    agent_id: str
    run_id: str | None = None
    day: str | None = Field(default=None, description="For calls: the UTC day")
    quantity: int
    cost_usd: float


class Subscription(BaseModel):
    state: str = Field(
        description="none, active, past_due (a renewal failed and is being retried; "
        "Connexity keeps working), unpaid or ended"
    )
    price_usd: int = Field(description="Dollars a month")
    included_usd: int = Field(description="Dollars of usage included each month")
    period_end: str | None = Field(
        default=None, description="When it renews, or ends if `ends_at_period_end`"
    )
    ends_at_period_end: bool = Field(
        default=False, description="Cancelled: it runs to `period_end`, not renewed"
    )


class UsagePeriodRef(BaseModel):
    key: str = Field(description="this, last or 30d")
    label: str
    starts_at: str
    ends_at: str = Field(description="Exclusive")


class UsagePart(BaseModel):
    meter: str
    label: str
    quantity: int
    unit: str
    unit_price_usd: float
    cost_usd: float


class AgentUsage(BaseModel):
    id: str
    name: str
    observed_minutes: int
    simulated_messages: int
    cost_usd: float


class WorkspaceUsage(BaseModel):
    id: str
    name: str
    deleted: bool = Field(default=False, description="Deleted; its usage stays")
    observed_minutes: int
    simulated_messages: int
    cost_usd: float
    agents: list[AgentUsage] = Field(default_factory=list)


class UsageMoverLine(BaseModel):
    label: str
    quantity: int
    unit: str
    cost_usd: float


class AgencyUsage(BaseModel):
    period: UsagePeriodRef
    periods: list[UsagePeriodRef] = Field(description="The periods on offer")
    cost_usd: float
    parts: list[UsagePart] = Field(default_factory=list)
    workspaces: list[WorkspaceUsage] = Field(
        default_factory=list, description="Most expensive first"
    )
    movers: list[UsageMoverLine] = Field(default_factory=list)


class InvoiceLine(BaseModel):
    id: str
    created_at: str
    description: str = Field(description="Subscription, Added funds or Auto top-up")
    amount_usd: float = Field(description="The total, tax included")
    status: str = Field(description="paid, processing or failed")
    url: str | None = None


class AutoTopUp(BaseModel):
    enabled: bool
    amount_usd: int = Field(
        description="What is added each time the included amount and the balance "
        "are both used up"
    )


class FirstScan(BaseModel):
    checked: int = Field(description="Calls the included first scan read")
    of: int = Field(
        description="Calls the last 30 days held; more than `checked` when the "
        "limit was reached"
    )
    minutes_checked: int = Field(
        default=0,
        description="Observed minutes the included first scan read; its limit is in "
        "minutes",
    )
    minutes_of: int = Field(
        default=0,
        description="Observed minutes the last 30 days held; more than "
        "`minutes_checked` when the limit was reached",
    )


class Money(BaseModel):
    state: str = Field(
        description="first_scan, needs_subscription, active, low, out or unpaid. "
        "Paused in needs_subscription, out and unpaid: new calls are not recorded "
        "or checked and tests cannot run"
    )
    included_usd: float = Field(description="Included in the current period")
    included_left_usd: float
    balance_usd: float = Field(
        description="Prepaid balance, used after the included amount; never negative"
    )
    period_end: str | None = Field(
        default=None, description="When the included amount is restored"
    )
    days_left: int | None = Field(
        default=None,
        description="About how many days what is left lasts; absent with too little "
        "usage to tell",
    )
    subscription_ended: bool = False
    payment_failed: bool = Field(
        default=False,
        description="An automatic payment failed and the card has not changed since",
    )
    first_scan: FirstScan | None = Field(
        default=None,
        description="The included first scan, for an agency with no subscription",
    )


class Usage(BaseModel):
    """A workspace's usage over a period, at list price. Nothing is billed."""

    period: str = Field(description="'month', '7d' or '30d'")
    starts_at: str
    ends_at: str = Field(description="Exclusive")
    agent_id: str | None = None
    lines: list[UsageLine] = Field(default_factory=list)
    cost_usd: float = Field(default=0.0, description="Every meter, at list price")
    agents: list[UsageAgent] = Field(default_factory=list)
    runs: list[UsageRun] = Field(
        default_factory=list,
        description="Runs with usage in the period, most expensive first; paged",
    )
    movers: list[UsageMover] = Field(
        default_factory=list,
        description="The three things that added most to the cost",
    )
    agency_usage: AgencyUsage | None = Field(
        default=None,
        description="The whole agency's usage per workspace and agent, when asked "
        "for with `agency`. Counted by subscription period, as the money is drawn",
    )
    invoices: list[InvoiceLine] | None = Field(
        default=None,
        description="The agency's latest invoices, newest first, with `agency`. "
        "Absent when the payment provider could not be read",
    )
    auto_top_up: AutoTopUp | None = Field(
        default=None,
        description="The agency's auto top-up setting, with `agency`. You never "
        "change it",
    )
    money: Money | None = Field(
        default=None,
        description="What the agency has left and whether it is paused, where paying "
        "is set up. You never add funds or pay",
    )
    subscription: Subscription | None = Field(
        default=None,
        description="The agency's subscription, where paying is set up. You never "
        "start, pay, cancel or change it",
    )


GetUsageResult = Answer[Usage]
GetNextTaskResult = Answer[NextTask]


class TaskHolder(BaseModel):
    person: str
    assistant: str
    session: str = ""
    taken_at: str
    quiet_since: str | None = Field(
        default=None,
        description="When its session last asked for its next task, once over 30 "
        "minutes ago",
    )


class ListedTaskRef(BaseModel):
    key: str
    title: str
    state: str
    waiting_for_person: bool = False


class ListedTask(BaseModel):
    key: str
    kind: str
    title: str
    line: str
    severity: str | None = None
    position: int
    state: str = Field(
        description="in_progress, waiting (a question for the person) or to_do"
    )
    waiting_for_person: bool = False
    agent_id: str | None = None
    agent_name: str | None = None
    issue_id: str | None = None
    holder: TaskHolder | None = None
    blocks: list[ListedTaskRef] = Field(default_factory=list)
    blocked_by: list[ListedTaskRef] = Field(default_factory=list)


class DoneItem(BaseModel):
    title: str
    by: str
    at: str


class WorkingSession(BaseModel):
    person: str
    assistant: str
    session: str = ""
    task: str


class TaskList(BaseModel):
    tasks: list[ListedTask] = Field(default_factory=list)
    done: list[DoneItem] = Field(default_factory=list)
    sessions: list[WorkingSession] = Field(default_factory=list)
    waiting: int = 0
    total: int = 0


ListTasksResult = Answer[TaskList]
CreateWorkspaceResult = Answer[Workspace]
ListAgentsResult = Answer[list[Agent]]
ScanCallsResult = Answer[ScanProgress]
ListCategoriesResult = Answer[list[Category]]


class IssueArchive(BaseModel):
    by: str
    assistant: str | None = None
    at: str
    duration: str
    reason: str | None = None


class IssuePageTiles(BaseModel):
    calls_affected: int
    calls_total: int
    first_seen_at: str | None = None
    last_seen_at: str | None = None


class IssueFound(BaseModel):
    at: str
    call_id: str
    caller_last_four: str | None = None


class IssueFixed(BaseModel):
    version: str | None = None
    at: str


class IssueChain(BaseModel):
    found: IssueFound | None = None
    fixed: IssueFixed | None = None


class IssueDay(BaseModel):
    day: str
    calls: int


class IssueMark(BaseModel):
    day: str
    kind: str
    label: str


class RuleClarification(BaseModel):
    id: str
    sentence: str
    question: str
    answer: str
    answered_by: str | None = None
    assistant: str | None = None
    answered_at: str | None = None


class IssueAffectedCall(BaseModel):
    call_id: str
    started_at: str
    caller_last_four: str | None = None
    duration_seconds: int | None = None
    result: str
    moment: IssueMoment | None = Field(
        default=None,
        description="None for a broken spec rule with no moment: found by the "
        "classifier alone, or the LLM named no line",
    )
    probability: float | None = Field(
        default=None,
        description="A broken spec rule the classifier found: its probability",
    )
    reason: str | None = Field(
        default=None,
        description="A broken spec rule an LLM confirmed or found: why, in its words",
    )
    slow: SlowResponse | None = Field(
        default=None, description="A slow response: its longest wait on this call"
    )


class IssueHistoryLine(BaseModel):
    kind: str
    what: str
    by: str | None = None
    assistant: str | None = None
    at: str
    reason: str | None = None
    duration: str | None = None


class IssueCheck(BaseModel):
    type: str
    title: str
    description: str
    kind: str
    version: int
    provider: str | None = None
    model: str | None = None
    needs: list[str] = Field(default_factory=list)
    detail_fields: dict[str, str] = Field(default_factory=dict)


class IssueSetting(BaseModel):
    mode: str
    default: str
    since: str | None = None


class IssueVersion(BaseModel):
    version: str | None = None
    calls: int


class IssueSinceVersion(BaseModel):
    version: str
    is_fix: bool = False
    live_at: str | None = None
    calls: int = 0
    calls_with_issue: int = 0
    last_call_id: str | None = None
    last_call_at: str | None = None


class CheckCounts(BaseModel):
    false_positives: int = 0
    dismissed: int = 0


class NotCountedRow(BaseModel):
    finding_id: str | None = Field(
        default=None, description="The marked finding; none for a dismissed flag"
    )
    call_id: str
    started_at: str
    caller_last_four: str | None = None
    at_seconds: float | None = Field(
        default=None, description="Its moment in the call, when it has one"
    )
    by: str | None = Field(default=None, description="The person who marked it")
    assistant: str | None = Field(
        default=None, description="The assistant that marked it"
    )
    at: str | None = Field(default=None, description="When it was marked")
    reason: str | None = Field(
        default=None, description="Why it was marked, or the model's reason to dismiss"
    )
    clarification: str | None = Field(
        default=None, description="The clarification the marking rests on"
    )
    approved_by: str | None = Field(
        default=None, description="Who approved it, when the person had to"
    )
    model: str | None = Field(default=None, description="The model that dismissed it")
    probability: float | None = Field(
        default=None, description="The classifier's probability that raised the flag"
    )


class NotCounted(BaseModel):
    group: str = Field(description="false_positives or dismissed")
    total: int
    rows: list[NotCountedRow] = Field(default_factory=list)
    next_offset: int | None = Field(
        default=None, description="Pass as `offset` for the next page"
    )


class IssuePage(BaseModel):
    id: str
    title: str
    check_type: str
    key: str | None = None
    agent_id: str
    agent_name: str
    category: dict[str, str]
    severity: str
    found_by: str
    state: str
    resolved_version: str | None = None
    archive: IssueArchive | None = None
    tiles: IssuePageTiles
    chain: IssueChain
    days: list[IssueDay] = Field(default_factory=list)
    marks: list[IssueMark] = Field(default_factory=list)
    peak: int = 0
    affected_calls: list[IssueAffectedCall] = Field(default_factory=list)
    history: list[IssueHistoryLine] = Field(default_factory=list)
    check: IssueCheck | None = None
    setting: IssueSetting | None = None
    versions: list[IssueVersion] = Field(default_factory=list)
    live_version: str | None = None
    since_version: IssueSinceVersion | None = None
    findings_all_time: int = 0
    calls_all_time: int = 0
    whole_call: bool = Field(
        default=False,
        description="A broken spec rule: its findings may judge the whole call, with "
        "no moment and no reason",
    )
    found_how: str | None = Field(
        default=None,
        description="A broken spec rule, from its newest finding: classifier (alone), "
        "confirmed (by an LLM) or llm (an LLM alone)",
    )
    clarifications: list[RuleClarification] = Field(
        default_factory=list,
        description="A broken spec rule: the clarifications in force on the rule",
    )
    false_positives: int = Field(
        default=0,
        description="Its findings marked as false positives, all time: shown on no "
        "call and counted nowhere",
    )
    dismissed: int = Field(
        default=0,
        description="A broken spec rule: flags the LLM step dismissed on its rule",
    )
    check_counts: CheckCounts | None = Field(
        default=None,
        description="For its check on this agent: findings marked false and flags "
        "dismissed, numbers only",
    )
    not_counted: NotCounted | None = Field(
        default=None, description="With `not_counted`: one page of that group"
    )
    muted: bool = Field(
        default=False, description="Muted: no alert sends about it; it still counts"
    )
    muted_until: str | None = Field(
        default=None, description="When the mute ends; empty while muted: until unmuted"
    )


ListIssuesResult = Answer[Issues]
IssueResult = Answer[IssuePage]
class ReadTurn(BaseModel):
    speaker: str | None = Field(
        default=None, description="agent, caller or other; absent on a tool call"
    )
    text: str | None = Field(default=None, description="What was said")
    tool: str | None = Field(default=None, description="The tool's name; a tool call")
    status: str | None = Field(
        default=None, description="A tool call's: ok, failed, timed out or no result"
    )
    arguments: dict[str, str] | None = Field(
        default=None, description="What the tool was called with; secrets are masked"
    )
    result: dict[str, str] | None = Field(
        default=None, description="What the tool answered; secrets are masked"
    )


class ReadVerdict(BaseModel):
    key: str
    text: str | None = Field(default=None, description="The rule, as the run judged it")
    critical: bool = False
    outcome: str = Field(description="passed, failed or did_not_come_up")
    reason: str | None = Field(default=None, description="The judge's reason")
    mark: str | None = Field(
        default=None,
        description="default_fake: it rests on a tool the scenario did not fake, so it "
        "is not evidence",
    )
    turns: list[int] = Field(
        default_factory=list,
        description="Positions in `conversation` (from 0) the verdict rests on",
    )


class ReadSimulated(BaseModel):
    run_id: str
    scenario_name: str
    repeat: int = Field(description="Which repeat of the scenario, from 1")
    verdicts: list[ReadVerdict] = Field(default_factory=list, description="Failed first")
    stopped: str | None = Field(
        default=None,
        description="Why the conversation stopped before it could be judged",
    )


class ReadCall(BaseModel):
    id: str = Field(description="Pass to `get_call` for timings and findings")
    agent_id: str
    agent_name: str
    started_at: str
    duration_seconds: int | None = None
    caller_last_four: str | None = None
    result: str = Field(description="failed, degraded, clean or unchecked")
    version: str | None = Field(default=None, description="The agent version it ran on")
    findings: list[str] = Field(
        default_factory=list, description="What the checks found, worst first"
    )
    conversation: list[ReadTurn] = Field(
        default_factory=list,
        description="In order. Empty when the call has no transcript yet",
    )
    simulated: ReadSimulated | None = Field(
        default=None, description="Set on a simulated call of a test run"
    )


class ReadCalls(BaseModel):
    calls: list[ReadCall] = Field(
        description="Newest first. A page stops at a size limit, not at a round "
        "number: go on with `next_cursor`"
    )
    matching: int = Field(description="Calls matching the filters in the period")


ListCallsResult = Answer[Calls]
ReadCallsResult = Answer[ReadCalls]
GetCallResult = Answer[CallDetail]


class SpecRule(BaseModel):
    key: str
    text: str
    source: str
    quote: str | None = None
    touches: str | None = None
    critical: bool = False
    scenarios: int = 0
    clarifications: list[RuleClarification] = Field(default_factory=list)
    check: str = "classifier"
    inputs: list[str] = Field(default_factory=list)
    data: str = "call"
    answered_by: str | None = None
    answered_at: str | None = None
    prompt_gap_id: str | None = None
    in_conflict: bool = False
    change: str | None = None


class SpecGroup(BaseModel):
    category: str
    name: str
    rules: list[SpecRule] = Field(default_factory=list)


class SpecVersion(BaseModel):
    version: int
    agent_version: str
    origin: str
    written_by: str | None = None
    assistant: str | None = None
    created_at: str
    rule_count: int


class SpecCounts(BaseModel):
    from_prompt: int = 0
    from_answers: int = 0
    clarified: int = 0
    prompt_gaps: int = 0
    in_conflict: int = 0
    critical: int = 0
    classifier_on_call: int = 0
    confirmed_by_llm: int = 0
    judged_by_llm: int = 0


class KnownInput(BaseModel):
    name: str
    long: bool = False
    calls: int = 0
    allowed: bool = True


class SpecComparison(BaseModel):
    version: int
    kept: int
    added: int
    dropped: int


class ClarificationToCheck(BaseModel):
    rule_key: str
    clarification_id: str
    sentence: str


class SpecChanges(BaseModel):
    rules: int
    kept: int
    added: int
    dropped: int
    carried: int = 0
    gaps_closed: int = 0
    check_clarifications: list[ClarificationToCheck] = Field(default_factory=list)
    quotes_checked: bool


class Spec(BaseModel):
    agent_id: str
    agent_name: str
    current_agent_version: str | None = None
    state: str
    spec: SpecVersion | None = None
    latest_version: int | None = None
    groups: list[SpecGroup] = Field(default_factory=list)
    open_clarifications: int = 0
    counts: SpecCounts | None = None
    versions: list[SpecVersion] = Field(default_factory=list)
    comparison: SpecComparison | None = None
    known_inputs: list[KnownInput] = Field(default_factory=list)
    changes: SpecChanges | None = None


class SpecRuleToWrite(BaseModel):
    """One rule for `write_spec`."""

    text: str = Field(description="The rule in one plain sentence")
    category: str = Field(description="A category key from `list_categories`")
    quote: str = Field(description="The prompt's words the rule rests on, exactly")
    touches: str | None = Field(
        default=None, description="money, safety or compliance, when it protects one"
    )
    key: str | None = Field(
        default=None, description="Only for a rule kept from the previous version"
    )
    critical: bool | None = Field(
        default=None,
        description=(
            "True when a failure of the rule must stop a release; left out, a kept "
            "rule keeps its mark and a new one is not critical"
        ),
    )
    closes: list[str] | None = Field(
        default=None,
        description="Answered prompt gaps this rule covers now that the prompt says "
        "it (their ids); for a rule from an earlier answer, its `prompt_gap_id`",
    )
    check: str | None = Field(
        default=None,
        description="classifier (the call settles it plainly), classifier_then_llm (a "
        "condition or the kind of call matters) or llm (needs long text or the call "
        "history); left out, a kept rule keeps its own and a new one is classifier",
    )
    inputs: list[str] | None = Field(
        default=None,
        description="Names of the call inputs the rule needs, from `get_spec`'s "
        "known_inputs, at most 10; [] for the call alone; left out, a kept rule keeps "
        "its own",
    )


SpecResult = Answer[Spec]


class ClarificationAnswer(BaseModel):
    letter: str
    label: str
    sentence: str


class ClarifiedRule(BaseModel):
    key: str
    text: str | None = None


class Clarification(BaseModel):
    id: str
    agent_id: str
    agent_name: str
    question: str
    answers: list[ClarificationAnswer] = Field(default_factory=list)
    category: str
    category_name: str
    touches: str | None = None
    calls_seen: int = 0
    call_ids: list[str] = Field(default_factory=list)
    spec_version: int | None = None
    kind: str
    rule: ClarifiedRule | None = None
    gap_topic: str | None = None
    replaces_id: str | None = None
    replaces_sentence: str | None = None
    closed: bool = False
    closed_rule_key: str | None = None
    state: str
    raised_by: str
    raised_assistant: str | None = None
    raised_at: str
    answer: str | None = None
    answer_text: str | None = None
    answer_proposed: bool = False
    answer_spec_version: int | None = None
    decided_by: str | None = None
    decided_assistant: str | None = None
    decided_at: str | None = None


class ClarificationCounts(BaseModel):
    open: int = 0
    answered: int = 0
    parked: int = 0
    answered_this_week: int = 0


class Clarifications(BaseModel):
    counts: ClarificationCounts
    data: list[Clarification] = Field(default_factory=list)


class AnsweredAgent(BaseModel):
    agent_id: str
    agent_name: str
    clarifications: int = 0
    prompt_gaps: int = 0


class ClarificationsAnswered(BaseModel):
    answered: int
    parked: int
    reopened: int = 0
    agents: list[AnsweredAgent] = Field(default_factory=list)
    open: int


class AnswerToRaise(BaseModel):
    """One answer of a question for `raise_clarifications`."""

    label: str = Field(description="What the person picks, e.g. 'Only when asked'")
    sentence: str = Field(
        description="What this answer adds, one sentence: the clarification on the "
        "rule, or for a prompt gap what the prompt would need to say"
    )


class QuestionToRaise(BaseModel):
    """One question for `raise_clarifications`."""

    question: str = Field(
        description="One plain sentence, with how often it happened"
    )
    answers: list[AnswerToRaise] = Field(description="Two to four, a to d")
    rule_key: str | None = Field(
        default=None,
        description="The key of the rule it explains (a clarification), from "
        "`get_spec`; leave out for behaviour no rule covers (a prompt gap)",
    )
    gap_topic: str | None = Field(
        default=None,
        description="For a prompt gap: the behaviour in a few words, e.g. 'changing "
        "appointments'",
    )
    category: str | None = Field(
        default=None,
        description="For a prompt gap: a category key from `list_categories`; a "
        "clarification takes its rule's",
    )
    touches: str | None = Field(
        default=None,
        description="For a prompt gap: money, safety or compliance, when it protects one",
    )
    call_ids: list[str] | None = Field(
        default=None,
        description="The calls where it was seen, at most 50; none for a prompt change",
    )
    replaces_id: str | None = Field(
        default=None,
        description="For a clarification: the earlier clarification on the same rule "
        "its answer replaces",
    )


class AnswerToGive(BaseModel):
    """One decision for `answer_clarifications`."""

    clarification_id: str
    answer: str = Field(
        description="The letter the person chose (a to d), 'other' with text, 'park', "
        "or 'reopen' for a parked one"
    )
    text: str | None = Field(
        default=None,
        description="For 'other': the person's own answer, in their words",
    )
    proposed: bool = Field(
        default=False,
        description="True when you proposed this answer and the person confirmed it; "
        "never for an answer they have not seen",
    )


RaiseClarificationsResult = Answer[list[Clarification]]
ListClarificationsResult = Answer[Clarifications]
AnswerClarificationsResult = Answer[ClarificationsAnswered]


class AgentSystem(BaseModel):
    kind: str
    name: str
    version: str | None = None


class AgentLatencyDay(BaseModel):
    day: str
    p50: float | None = Field(default=None, description="The day's p50, in seconds")
    replies: int = 0
    score: int | None = Field(
        default=None, description="The day's score over its checked calls"
    )
    checked_calls: int = Field(default=0, description="Checked calls that day")


class AgentVersionMark(BaseModel):
    day: str
    label: str


class AgentVersionOption(BaseModel):
    version: str
    calls: int = Field(description="Its calls, all time")
    live: bool = Field(default=False, description="The version of the latest call")


class AgentPage(BaseModel):
    id: str
    name: str
    platform: str | None = None
    type: str | None = None
    live_version: str | None = None
    live_since: str | None = None
    model: str | None = None
    systems: list[AgentSystem] = Field(default_factory=list)
    spec: str
    period: str
    calls: int
    latency_p50: float | None = None
    latency_p95: float | None = None
    latency_replies: int = Field(default=0, description="Replies the latency rests on")
    latency_days: list[AgentLatencyDay] = Field(default_factory=list)
    latency_peak: float | None = None
    version_marks: list[AgentVersionMark] = Field(default_factory=list)
    critical_issues: int = Field(
        default=0,
        description="Open or reopened critical issues that showed in the period",
    )
    open_issues: int = Field(
        default=0, description="Open or reopened issues that showed in the period"
    )
    versions: list[AgentVersionOption] = Field(
        default_factory=list,
        description="Every agent version that has a call, the latest call's first",
    )
    version: str | None = Field(
        default=None, description="The version the numbers count; none for all"
    )
    version_days: list[str] = Field(
        default_factory=list, description="With a version: the period's days it ran"
    )
    score: Score | None = None


AgentResult = Answer[AgentPage]


class FakeToolResult(BaseModel):
    """A tool result the simulated call returns instead of calling the tool."""

    tool: str = Field(description="The tool's name, as the agent calls it")
    arguments: dict[str, Any] | None = Field(
        default=None,
        description="The arguments it answers (their keys must be present); leave out "
        "to answer any call of the tool",
    )
    result: dict[str, Any] | None = Field(
        default=None, description="What the tool returns, as JSON; invented values only"
    )


class ScenarioToWrite(BaseModel):
    """One scenario for `write_scenarios`: a stage for a simulated call."""

    id: str | None = Field(
        default=None, description="Only to replace or archive an existing scenario"
    )
    archive: bool = Field(
        default=False, description="True, with id, to archive it (it leaves its sets)"
    )
    name: str = ""
    description: str | None = Field(default=None, description="For people")
    caller: str | None = Field(default=None, description="Who the caller is")
    caller_goal: str | None = Field(
        default=None, description="What the caller wants from the call, in one line"
    )
    caller_behaviour: str | None = Field(
        default=None, description="How they behave: in a hurry, unsure, pushing back"
    )
    caller_knows: dict[str, Any] | None = Field(
        default=None, description="What the caller knows, such as their policy number"
    )
    agent_variables: dict[str, Any] | None = Field(
        default=None,
        description="The values the agent's platform passes in (dynamic variables)",
    )
    first_turn: str | None = Field(
        default=None, description="Who speaks first: agent or user (the default)"
    )
    first_message: str | None = Field(
        default=None, description="The first speaker's opening line"
    )
    fake_tool_results: list[FakeToolResult] = Field(default_factory=list)
    rules: list[str] = Field(
        default_factory=list,
        description="Keys from `get_spec` of the rules it expects to come up",
    )
    from_call_id: str | None = Field(
        default=None, description="A call of this agent the scenario was written from"
    )


class ScenarioRule(BaseModel):
    key: str
    text: str | None = None
    critical: bool = False
    gone: bool = False


class Scenario(BaseModel):
    id: str
    name: str
    description: str | None = None
    caller: str | None = None
    caller_goal: str | None = None
    caller_behaviour: str | None = None
    caller_knows: dict[str, Any] | None = None
    agent_variables: dict[str, Any] | None = None
    first_turn: str
    first_message: str | None = None
    fake_tool_results: list[FakeToolResult] = Field(default_factory=list)
    rules: list[ScenarioRule] = Field(default_factory=list)
    sets: list[str] = Field(default_factory=list)
    from_call_id: str | None = None
    updated_at: str


class ScenarioSet(BaseModel):
    id: str
    name: str
    description: str | None = None
    scenario_ids: list[str] = Field(default_factory=list)


class ScenarioCounts(BaseModel):
    scenarios: int = 0
    rules: int = 0
    rules_listed: int = 0
    critical_unlisted: int = 0
    listing_gone_rules: int = 0


class Scenarios(BaseModel):
    agent_id: str
    agent_name: str
    data: list[Scenario] = Field(default_factory=list)
    next_cursor: str | None = None
    sets: list[ScenarioSet] = Field(default_factory=list)
    counts: ScenarioCounts = Field(default_factory=ScenarioCounts)
    unlisted_rules: list[ScenarioRule] = Field(default_factory=list)


class WrittenScenarios(BaseModel):
    scenarios: list[Scenario] = Field(default_factory=list)
    archived: int = 0


WriteScenariosResult = Answer[WrittenScenarios]
ListScenariosResult = Answer[Scenarios]
ScenarioSetResult = Answer[ScenarioSet | None]



class RunCost(BaseModel):
    """What an earlier run of the same scenarios came to, at list price."""

    run_id: str
    caller_messages: int
    cost_usd: float


class RunStop(BaseModel):
    """Where a run stood when it was stopped."""

    finished: int = Field(
        description="Calls that had finished with verdicts; they keep them"
    )
    errors: int = Field(
        default=0, description="Calls that had finished with an error, without verdicts"
    )
    ending: int = Field(
        description="Calls in progress: they end at their next turn, without verdicts"
    )
    dropped: int = Field(description="Calls not started; they never will")
    caller_messages: int = Field(
        description="Messages the simulated caller had sent; the ending calls add theirs"
    )
    cost_usd: float = Field(description="caller_messages at list price")


class StartedRun(BaseModel):
    """The run started; with `stop`, the run stopped."""

    run_id: str
    calls: int = Field(description="Simulated calls the run makes")
    price_per_caller_message_usd: float | None = Field(
        default=None,
        description="List price of each message the simulated caller sends",
    )
    last_run: RunCost | None = Field(
        default=None,
        description="The last completed run of the same set, or of every scenario",
    )
    stopped: RunStop | None = Field(
        default=None, description="With `stop`: where the run stood when it stopped"
    )


class RuleTotal(BaseModel):
    key: str
    text: str | None = None
    critical: bool = False
    passed: int = 0
    failed: int = 0
    did_not_come_up: int = 0
    default_fake: int = Field(
        default=0, description="Verdicts not counted: they rest on a default fake"
    )
    flaky: bool = Field(
        default=False, description="It both passed and failed across repeats"
    )


class CheckTotal(BaseModel):
    check_type: str
    title: str
    found: int = Field(description="Simulated calls where it found something")
    critical: bool = Field(
        default=False, description="It fails calls, rather than only flagging them"
    )


class RuleVerdict(BaseModel):
    key: str
    outcome: str = Field(description="passed, failed or did_not_come_up")
    reason: str | None = None
    turns: list[int] = Field(default_factory=list)
    mark: str | None = Field(
        default=None,
        description="Set when the verdict is not evidence and is not counted: "
        "default_fake when it rests on a tool the scenario did not fake. Do not act "
        "on a marked verdict",
    )
    mark_detail: list[str] = Field(
        default_factory=list, description="For default_fake: the tools' names"
    )


class SimulatedFinding(BaseModel):
    check_type: str
    check_version: int
    kind: str
    mode: str
    key: str | None = None
    event_ids: list[str] = Field(default_factory=list)
    detail: dict[str, Any] | None = None


class SchemaViolation(BaseModel):
    tool: str
    field: str
    problem: str = Field(description="What is wrong, in plain words")
    turn: int = Field(description="The turn of the tool call")


class SchemaViolationTotal(BaseModel):
    tool: str
    field: str
    problem: str
    calls: int = Field(description="Simulated calls where it happened")


class RunSchemaCheck(BaseModel):
    tools_checked: int = Field(
        default=0, description="Tools of the tested version that declare a schema"
    )
    tools_unreadable: list[str] = Field(
        default_factory=list,
        description="Tools whose schema could not be read, so were not checked",
    )
    calls_with_violations: int = 0
    violations: list[SchemaViolationTotal] = Field(
        default_factory=list,
        description="Each tool and field, most calls first. A violation is a fact "
        "about what the agent sent: nothing refused it and it does not change the "
        "verdict",
    )


class SimulatedCall(BaseModel):
    id: str
    scenario_id: str
    scenario_name: str
    repeat: int = Field(description="Which repeat, from 1")
    finished: bool
    error: str | None = None
    turns: int | None = None
    verdicts: list[RuleVerdict] = Field(default_factory=list)
    findings: list[SimulatedFinding] = Field(default_factory=list)
    default_fakes: list[str] = Field(
        default_factory=list,
        description="Tools no scenario fake answered; they got the default fake",
    )
    schema_violations: list[SchemaViolation] = Field(
        default_factory=list,
        description="Tool arguments that break the tool's own schema",
    )
    caller_messages: int = Field(
        default=0, description="Messages the simulated caller sent: what is counted"
    )
    cost_usd: float | None = Field(
        default=None, description="caller_messages at the list price; nothing is billed"
    )
    timing: CallTiming | None = Field(
        default=None, description="Where its time went, once finished"
    )
    throttled: int = Field(
        default=0,
        description="Times the platform answered 'too many requests' during the call",
    )
    url: str | None = Field(
        default=None, description="The simulated call in the app; give it to the person"
    )


class RunProgress(BaseModel):
    calls: int = Field(default=0, description="Simulated calls the run makes")
    queued: int = Field(default=0, description="Not started yet")
    running: int = Field(default=0, description="Started and not finished")
    started: int = Field(default=0, description="Started, finished or not")
    finished: int = 0
    errors: int = Field(
        default=0, description="Finished without verdicts: stopped, or a judge error"
    )
    judge_errors: int = Field(
        default=0,
        description="Of those: the conversation is there, the judge gave no usable "
        "answer. The rest stopped",
    )


class CallTiming(BaseModel):
    total_s: float
    agent_s: float = Field(description="Seconds waiting for the agent's platform")
    caller_s: float = Field(description="Seconds waiting for the simulated caller")
    judge_s: float | None = Field(
        default=None, description="Seconds waiting for the judge; none for older calls"
    )
    server_s: float = Field(
        description="The rest: Connexity's own server, mostly waiting for its turn"
    )


class RunTiming(BaseModel):
    calls: int = Field(description="Finished calls the medians are over")
    total_s: float
    agent_s: float
    caller_s: float
    judge_s: float | None = None
    server_s: float
    server_share_pct: int = Field(
        description="The server's share of a call's time; over a third means the run "
        "was slowed by Connexity's server, not by the agent"
    )


class RunStatus(BaseModel):
    id: str
    status: str = Field(description="pending, running, completed or failed")
    status_detail: str | None = None
    progress: RunProgress = Field(default_factory=RunProgress)
    created_at: str
    started_at: str | None = None
    completed_at: str | None = None
    last_progress_at: str | None = Field(
        default=None, description="When a simulated call last started or finished"
    )
    stalled: bool = Field(
        default=False,
        description="Running, but the server running it has given no sign of life",
    )
    stalled_since: str | None = Field(
        default=None, description="Its last sign of life, when stalled"
    )


class TestRunCounts(RunProgress):
    rules_failed: int = 0
    critical_failed: int = 0
    flaky: int = 0
    findings: int = 0


class RunTotals(BaseModel):
    rules: int = Field(description="Rules in the run's spec")
    passed: int = 0
    failed: int = 0
    did_not_come_up: int = 0
    no_scenario: int = Field(default=0, description="Rules no scenario of the run lists")
    not_judged: int = Field(
        default=0, description="Rules only calls that stopped listed; in no column"
    )
    critical: int = Field(
        default=0,
        description="Critical rules that failed and critical code checks that found "
        "something",
    )
    default_fake: int = Field(
        default=0,
        description="Rules whose every verdict rests on a default fake; in no column",
    )
    stopped: int = Field(default=0, description="Simulated calls that ended in an error")
    judged_calls: int = Field(
        default=0, description="Simulated calls a judge read; none means no result"
    )


class TestRun(BaseModel):
    id: str
    status: str = Field(description="pending, running, completed or failed")
    status_detail: str | None = None
    scope: str = Field(description="set, pick or all")
    set_name: str | None = None
    repeats: int
    spec_version: int | None = Field(
        default=None, description="The spec version whose rules the run judged"
    )
    spec_written_for: str | None = Field(
        default=None, description="The agent version that spec's rules were written for"
    )
    spec_behind: bool = Field(
        default=False,
        description="The run tested an agent version newer than the one its spec was "
        "written for: the rules may describe the old behaviour",
    )
    platform_version: str | None = Field(
        default=None, description="The agent's version tested; none for the latest"
    )
    content: str = Field(
        default="unknown",
        description="Whether the version still has the content this run tested: same, "
        "edited (its number now holds other content) or unknown (could not be read)",
    )
    content_checked_at: str | None = Field(
        default=None, description="When the version was read on the platform for it"
    )
    tool_schemas_checked: bool = Field(
        default=False,
        description="Whether the agent's tool calls were checked against the tools' "
        "own schemas; false when the tested version could not be read",
    )
    schema_check: RunSchemaCheck | None = Field(
        default=None, description="What that check found, when it ran"
    )
    created_at: str
    started_at: str | None = None
    completed_at: str | None = None
    counts: TestRunCounts = Field(default_factory=TestRunCounts)
    caller_messages: int = Field(
        default=0, description="Messages the simulated caller sent, over its calls"
    )
    cost_usd: float | None = Field(
        default=None, description="caller_messages at the list price; nothing is billed"
    )
    full: bool = Field(
        default=False, description="A run of every scenario: only it decides the verdict"
    )
    verdict: str | None = Field(
        default=None,
        description="A completed full run's verdict: verified, failed, partial or "
        "not_verified",
    )
    result: str | None = Field(
        default=None,
        description="A completed on-demand run's result: passed, failed, or incomplete "
        "when nothing failed but some calls gave no verdicts",
    )
    last_progress_at: str | None = Field(
        default=None, description="When a simulated call last started or finished"
    )
    stalled: bool = Field(
        default=False,
        description="Running, but the server running it has given no sign of life",
    )
    stalled_since: str | None = Field(
        default=None, description="Its last sign of life, when stalled"
    )
    timing: RunTiming | None = Field(
        default=None, description="Where a call's time went, as medians"
    )
    throttled: int = Field(
        default=0,
        description="Times the platform answered 'too many requests' across the run",
    )
    totals: RunTotals | None = Field(
        default=None, description="Rules by outcome, each counted once per run"
    )
    ran_by: str | None = Field(default=None, description="The person")
    assistant_name: str | None = None
    session_name: str | None = None


class TestRunDetail(TestRun):
    rules: list[RuleTotal] = Field(
        default_factory=list, description="Failed rules first, critical first"
    )
    dropped_rules: list[str] = Field(default_factory=list)
    checks: list[CheckTotal] = Field(default_factory=list)
    calls: list[SimulatedCall] = Field(default_factory=list)


class UncheckedRule(BaseModel):
    key: str
    text: str
    category: str
    critical: bool = False
    why: str = Field(
        description="no_scenario, did_not_come_up, not_judged or default_fake"
    )


class Coverage(BaseModel):
    rules: int = Field(description="Rules in the agent's latest spec")
    covered: int = Field(description="Rules at least one active scenario lists")
    pct: int
    uncovered: list[UncheckedRule] = Field(
        default_factory=list, description="Rules no scenario lists"
    )


class StoppedCalls(BaseModel):
    calls: int = Field(description="Simulated calls that ended in an error")
    reason: str = Field(description="The most common error, in plain words")
    run_id: str = Field(description="A run with one of those calls")


class VerifiedVersion(BaseModel):
    version: str
    at: str = Field(description="When its full run completed")


class SameContent(BaseModel):
    version: str = Field(description="The version number its full run tested")
    run_id: str
    at: str = Field(description="When that full run completed")


class LiveVersion(BaseModel):
    version: str
    verdict: str = Field(description="From the live version's latest full run")
    at: str | None = Field(default=None, description="When that full run completed")


class VersionResults(BaseModel):
    version: str | None = Field(
        default=None, description="The newest tested version, live or not, or the one asked"
    )
    edited_since: str | None = Field(
        default=None,
        description="When its last full run ran, if the version was edited after it",
    )
    same_content: SameContent | None = Field(
        default=None,
        description="The other version whose full run of the same content decided",
    )
    live_version: str | None = None
    live: LiveVersion | None = Field(
        default=None, description="The live version's state, when it is not the one shown"
    )
    verdict: str = Field(
        description="From the latest full run: verified, failed, partial or not_verified"
    )
    full_run: TestRun | None = Field(
        default=None, description="The full run that decided the verdict"
    )
    last_verified: VerifiedVersion | None = Field(
        default=None, description="The newest other version a full run verified"
    )
    critical_failed: list[str] = Field(default_factory=list)
    critical_checks: list[str] = Field(default_factory=list)
    rules: list[RuleTotal] = Field(default_factory=list)
    checks: list[CheckTotal] = Field(default_factory=list)
    unchecked: list[UncheckedRule] = Field(
        default_factory=list, description="Rules the full run did not check"
    )
    runs: list[TestRun] = Field(default_factory=list)
    coverage: Coverage | None = Field(
        default=None, description="Tests written: the latest spec's rules with a scenario"
    )
    stopped: StoppedCalls | None = Field(
        default=None,
        description="The full run's simulated calls that ended in an error",
    )


class TestRuns(BaseModel):
    run: TestRunDetail | None = None
    status: RunStatus | None = Field(
        default=None, description="With `status_only`: the run's status alone"
    )
    results: VersionResults | None = Field(
        default=None,
        description="Without a run id: the tested version's results across its runs",
    )
    runs: list[TestRun] = Field(default_factory=list)


RunScenariosResult = Answer[StartedRun]
TestRunsResult = Answer[TestRuns]


class FeedbackSent(BaseModel):
    report_id: str = Field(description="Give it to the person if they ask")


SendFeedbackResult = Answer[FeedbackSent]


class Person(BaseModel):
    id: str = Field(description="Pass as `person_id` to change or remove them")
    name: str | None = None
    email: str
    role: str = Field(description="`admin` or `member`")
    all_workspaces: bool = Field(
        description="Reaches every workspace of the agency, including later ones"
    )
    workspace_ids: list[str] = Field(description="The workspaces they reach")
    can_approve: bool
    assistants: int = Field(description="How many assistants they have connected")
    is_you: bool = Field(description="The person you act for")


class Invite(BaseModel):
    id: str = Field(description="Pass as `person_id` to cancel the invite")
    email: str
    role: str
    all_workspaces: bool
    workspace_ids: list[str]
    can_approve: bool
    expires_at: str
    invited_by: str | None = None


class People(BaseModel):
    agency: AgencyRef
    your_role: str = Field(description="The role of the person you act for")
    workspaces: list[AgencyRef] = Field(
        description="The agency's workspaces, to read `workspace_ids` by name"
    )
    people: list[Person]
    invites: list[Invite] = Field(
        description="Invites still waiting; empty unless your person is an admin"
    )


class Invited(BaseModel):
    sent: list[Invite]
    refused: list[dict[str, str]] = Field(
        description="Addresses that got no invite, each with `email`, `reason` "
        "(invalid, member or invited) and `message`"
    )


class Removed(BaseModel):
    removed: str = Field(description="`person` or `invite`")
    who: str


class WorkspaceDeletion(BaseModel):
    workspace: AgencyRef
    agency: AgencyRef
    calls: int = Field(description="Calls, with their transcripts and findings")
    agents: int = Field(description="Agents, with their specs, scenarios and test runs")
    issues: int
    connections: list[str] = Field(
        description="Connected platforms whose stored keys would be removed. Nothing "
        "is deleted on the platform itself"
    )
    is_last_workspace: bool = Field(
        description="The agency's only workspace. It can be deleted; the agency then "
        "has none, and its subscription keeps running until an admin cancels it"
    )
    your_person_can_delete: bool = Field(
        description="Whether the person you act for is an admin who can approve"
    )
    who_can_delete: str
    where: str = Field(description="Where the person deletes it, on the web")


PrepareWorkspaceDeletionResult = Answer[WorkspaceDeletion]
ListPeopleResult = Answer[People]
InvitePeopleResult = Answer[Invited]
UpdatePersonResult = Answer[Person]
RemovePersonResult = Answer[Removed]


class Destination(BaseModel):
    id: str = Field(description="Pass as `connection_id`")
    kind: str = Field(description="Where it sends: slack")
    name: str = Field(description="The Slack workspace's name")
    state: str = Field(description="connected or needs_reconnecting")
    state_reason: str | None = Field(
        default=None, description="Why it needs reconnecting, for the person"
    )


class DestinationChannel(BaseModel):
    id: str = Field(description="Pass as `channel_id`")
    name: str = Field(description="The channel's name, without #")
    private: bool


class Destinations(BaseModel):
    destinations: list[Destination] = Field(
        description="The Slack connections this workspace may use"
    )
    channels: list[DestinationChannel] | None = Field(
        default=None,
        description="With `connection_id`: a page of its channels, sorted by name",
    )
    connect_url: str = Field(
        description="Where an Admin connects Slack and chooses the workspaces"
    )
    you_are_admin: bool


ListDestinationsResult = Answer[Destinations]


class TestMessageSent(BaseModel):
    connection_id: str | None = None
    channel_id: str | None = None
    channels: list[str] = Field(
        default_factory=list, description="With an alert: the channels the test went to"
    )
    sent_by: str = Field(description="The person named in the message as its sender")
    sent_at: datetime


SendTestMessageResult = Answer[TestMessageSent]


class AlertWhere(BaseModel):
    connection_id: str
    connection_name: str
    channel_id: str
    channel_name: str
    connection_state: str = Field(description="connected, needs_reconnecting or disconnected")


class AlertSpike(BaseModel):
    calls: int
    share: int | None = Field(default=None, description="Percent of the agent's calls")
    hours: int
    how_often: str


class WouldSend(BaseModel):
    event: str
    issue_id: str
    issue: str
    at: datetime
    why: str | None = None


class PreviewDay(BaseModel):
    day: str
    messages: int


class PreviewIssue(BaseModel):
    issue_id: str
    title: str
    messages: int


class AlertPreview(BaseModel):
    sentence: str
    messages: int
    issues: int
    by_event: dict[str, int] = Field(default_factory=dict)
    examples: list[str] = Field(default_factory=list)
    by_day: list[PreviewDay] = Field(
        default_factory=list, description="Messages on each of the 30 days"
    )
    by_issue: list[PreviewIssue] = Field(
        default_factory=list, description="Messages per issue, most first"
    )
    critical_only: int | None = Field(
        default=None,
        description="What the same alert for critical issues only would send",
    )


class SentNotification(BaseModel):
    event: str
    issue: str | None = None
    channel: str
    state: str = Field(description="waiting, held, sent, failed or dropped")
    reason: str | None = None
    at: datetime


class AlertOut(BaseModel):
    id: str
    sentence: str = Field(description="The alert in one sentence, for the person")
    state: str = Field(description="on, off, or silent (every named issue archived)")
    when: list[str]
    spike: AlertSpike | None = None
    severities: list[str] = Field(default_factory=list)
    agent_ids: list[str] = Field(default_factory=list)
    kinds: list[str] = Field(default_factory=list)
    issue_ids: list[str] = Field(default_factory=list)
    where: list[AlertWhere] = Field(default_factory=list)
    would_send: list[WouldSend] = Field(
        default_factory=list,
        description="Live events of the last 7 days it takes that are not sent yet",
    )
    cannot_deliver: str | None = Field(
        default=None, description="Why it cannot deliver now; empty when it can"
    )
    sent: list[SentNotification] = Field(
        default_factory=list, description="Its last 20 messages, newest first"
    )
    preview: AlertPreview | None = None


class MutedIssue(BaseModel):
    id: str
    title: str
    until: datetime | None = None


class Alerts(BaseModel):
    alerts: list[AlertOut]
    muted_issues: list[MutedIssue] = Field(default_factory=list)


class AlertWritten(BaseModel):
    saved: bool
    deleted: bool = False
    alert: AlertOut | None = None
    preview: AlertPreview | None = None


ListAlertsResult = Answer[Alerts]
WriteAlertResult = Answer[AlertWritten]
