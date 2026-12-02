"""Alerts: which issue events an alert takes, Spiking per alert, and the preview.

Plan: plans/2026-12-02-alerts.md. Sending is the second pull request; until then the
events an alert would send are only shown.
"""

import uuid
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import exists
from sqlmodel import Session, col, func, select

from app.crud.check import counted_finding
from app.crud.issue_event import record_event
from app.models.agent import Agent
from app.models.alert import (
    ALERT_EVENTS,
    Alert,
    AlertSpikeState,
    IssueEvent,
    IssueEventKind,
    SpikeEvery,
)
from app.models.call import Call
from app.models.category import Category
from app.models.check import DecisionRecord, Finding, Issue
from app.models.company import Company
from app.models.enums import (
    DecisionKind,
    FindingEffect,
    IssueState,
    TraceSource,
)
from app.services.issue_list import issue_title

PREVIEW_DAYS = 30
# Over this many messages in 30 days the assistant suggests a narrower alert.
LARGE_PREVIEW = 20
EVERY = {
    SpikeEvery.hour: timedelta(hours=1),
    SpikeEvery.day: timedelta(days=1),
    SpikeEvery.week: timedelta(weeks=1),
}
LIVE_STATES = (IssueState.OPEN, IssueState.REOPENED)
EVENT_WORDS = {"new": "New", "reopened": "Reopened", "spiking": "Spiking"}


@dataclass
class AlertSpec:
    """An alert's four parts, saved or not (for a preview)."""

    events: list[str]
    spike_calls: int
    spike_share: int | None
    spike_hours: int
    spike_every: SpikeEvery
    severities: list[str]
    agent_ids: list[str]
    kinds: list[str]
    issue_ids: list[str]
    destinations: int = 0
    enabled: bool = True

    @classmethod
    def of(cls, alert: Alert, destinations: int) -> "AlertSpec":
        return cls(
            events=list(alert.events),
            spike_calls=alert.spike_calls,
            spike_share=alert.spike_share,
            spike_hours=alert.spike_hours,
            spike_every=alert.spike_every,
            severities=list(alert.severities),
            agent_ids=list(alert.agent_ids),
            kinds=list(alert.kinds),
            issue_ids=list(alert.issue_ids),
            destinations=destinations,
            enabled=alert.enabled,
        )


@dataclass(frozen=True)
class IssueFacts:
    """What the filters read of an issue."""

    issue: Issue
    severity: str
    category_key: str


def muted(issue: Issue, now: datetime) -> bool:
    if issue.muted_at is None:
        return False
    return issue.muted_until is None or issue.muted_until > now


def severities(session: Session, issue_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Critical when any counted finding fails the call, else warning."""
    if not issue_ids:
        return {}
    rows = session.exec(
        select(
            Finding.issue_id,
            func.bool_or(Finding.effect == FindingEffect.FAILS),
        )
        .where(col(Finding.issue_id).in_(issue_ids), counted_finding())
        .group_by(col(Finding.issue_id))
    ).all()
    found = {issue_id: bool(fails) for issue_id, fails in rows}
    return {i: "critical" if found.get(i) else "warning" for i in issue_ids}


def facts(session: Session, issues: list[Issue]) -> list[IssueFacts]:
    if not issues:
        return []
    level = severities(session, [i.id for i in issues])
    keys = dict(
        session.exec(
            select(Category.id, Category.key).where(
                col(Category.id).in_({i.category_id for i in issues})
            )
        ).all()
    )
    return [
        IssueFacts(
            issue=i, severity=level[i.id], category_key=keys.get(i.category_id, "")
        )
        for i in issues
    ]


def filters_match(spec: AlertSpec, fact: IssueFacts) -> bool:
    """Every filter with choices must match, any choice within one. Named issues
    replace the other three. No agent chosen means every agent, later ones too."""
    issue = fact.issue
    if spec.issue_ids:
        return str(issue.id) in spec.issue_ids
    if spec.severities and fact.severity not in spec.severities:
        return False
    if spec.agent_ids and str(issue.agent_id) not in spec.agent_ids:
        return False
    if spec.kinds and not (
        fact.category_key in spec.kinds or issue.check_type in spec.kinds
    ):
        return False
    return True


def can_alert_about(issue: Issue, agent: Agent | None, now: datetime) -> bool:
    """Archived and muted issues, and deleted agents, send nothing."""
    if issue.state is IssueState.ARCHIVED or muted(issue, now):
        return False
    return agent is not None and agent.deleted_at is None


def alerts_for_event(
    session: Session, event: IssueEvent, now: datetime | None = None
) -> list[Alert]:
    """The alerts that are on and would send ``event``."""
    now = now or datetime.now(UTC)
    if not event.live or event.kind not in ALERT_EVENTS:
        return []
    issue = session.get(Issue, event.issue_id)
    company = session.get(Company, event.company_id)
    if issue is None or company is None or company.deleted_at is not None:
        return []
    if not can_alert_about(issue, session.get(Agent, issue.agent_id), now):
        return []
    if event.kind is IssueEventKind.spiking:
        alert = session.get(Alert, event.alert_id) if event.alert_id else None
        candidates = [alert] if alert is not None else []
    else:
        candidates = list(
            session.exec(
                select(Alert).where(Alert.company_id == event.company_id)
            ).all()
        )
    [fact] = facts(session, [issue])
    return [
        a
        for a in candidates
        if a.enabled
        and event.kind.value in a.events
        and filters_match(AlertSpec.of(a, 0), fact)
    ]


def silent(session: Session, alert: Alert) -> bool:
    """Named issues that are all archived: the alert stays and says so."""
    if not alert.issue_ids:
        return False
    states = session.exec(
        select(Issue.state).where(
            col(Issue.id).in_([uuid.UUID(i) for i in alert.issue_ids])
        )
    ).all()
    return bool(states) and all(s is IssueState.ARCHIVED for s in states)


# --- Spiking ---------------------------------------------------------------------


def issue_counts(
    session: Session, issue: Issue, start: datetime, end: datetime
) -> tuple[int, int, bool]:
    """The issue's production calls with counted findings, the agent's production
    calls, between ``start`` and ``end``, and whether one of the issue's calls there
    arrived live."""
    window = (
        Call.agent_id == issue.agent_id,
        Call.source == TraceSource.PRODUCTION,
        col(Call.deleted_at).is_(None),
        Call.started_at >= start.replace(tzinfo=None),
        Call.started_at <= end.replace(tzinfo=None),
    )
    on_issue = exists().where(
        Finding.call_id == Call.id, Finding.issue_id == issue.id, counted_finding()
    )
    calls, live = session.exec(
        select(func.count(), func.bool_or(Call.arrived_live)).where(*window, on_issue)
    ).one()
    agent_calls = session.exec(select(func.count()).where(*window)).one()
    return int(calls or 0), int(agent_calls or 0), bool(live)


def above_line(spec: AlertSpec, calls: int, agent_calls: int) -> bool:
    if calls < spec.spike_calls:
        return False
    if spec.spike_share is None:
        return True
    return agent_calls > 0 and calls * 100 >= spec.spike_share * agent_calls


def record_spikes(session: Session, now: datetime | None = None) -> int:
    """For each alert on that takes Spiking, record a Spiking event for each issue that
    crossed its line, at most once per its How often; an issue below the line again is
    ready to fire. Run from the scheduled run. Returns how many events were recorded."""
    now = now or datetime.now(UTC)
    alerts = session.exec(
        select(Alert)
        .join(Company, col(Company.id) == Alert.company_id)
        .where(col(Alert.enabled).is_(True), col(Company.deleted_at).is_(None))
    ).all()
    recorded = 0
    for alert in alerts:
        if IssueEventKind.spiking.value not in alert.events:
            continue
        spec = AlertSpec.of(alert, 0)
        start = now - timedelta(hours=alert.spike_hours)
        states = {
            s.issue_id: s
            for s in session.exec(
                select(AlertSpikeState).where(AlertSpikeState.alert_id == alert.id)
            ).all()
        }
        recent = select(Finding.issue_id).where(
            Finding.company_id == alert.company_id,
            Finding.created_at >= start,
            counted_finding(),
        )
        issues = list(
            session.exec(
                select(Issue).where(
                    Issue.company_id == alert.company_id,
                    col(Issue.state).in_(LIVE_STATES),
                    col(Issue.id).in_(recent) | col(Issue.id).in_(list(states)),
                )
            ).all()
        )
        for fact in facts(session, issues):
            issue = fact.issue
            calls, agent_calls, live = issue_counts(session, issue, start, now)
            state = states.get(issue.id) or AlertSpikeState(
                alert_id=alert.id, issue_id=issue.id, company_id=issue.company_id
            )
            above = filters_match(spec, fact) and above_line(spec, calls, agent_calls)
            if above and not state.above and live:
                every = EVERY[alert.spike_every]
                if state.fired_at is None or state.fired_at <= now - every:
                    record_event(
                        session=session,
                        issue=issue,
                        kind=IssueEventKind.spiking,
                        live=True,
                        alert_id=alert.id,
                        reason=spike_reason(spec, calls, agent_calls),
                        detail={"calls": calls, "agent_calls": agent_calls},
                    )
                    state.fired_at = now
                    recorded += 1
            if above != state.above or issue.id not in states:
                state.above = above
                session.add(state)
    session.commit()
    return recorded


def spike_reason(spec: AlertSpec, calls: int, agent_calls: int) -> str:
    share = f" ({round(calls * 100 / agent_calls)}%)" if agent_calls else ""
    line = f"{spec.spike_calls} calls" + (
        f" and {spec.spike_share}%" if spec.spike_share is not None else ""
    )
    return (
        f"{calls} of {agent_calls} calls{share} in the last {spec.spike_hours} hours, "
        f"over this alert's line of {line}"
    )


# --- The preview -----------------------------------------------------------------


@dataclass
class Preview:
    messages: int = 0
    issues: int = 0
    by_event: dict[str, int] = field(default_factory=dict)
    examples: list[str] = field(default_factory=list)
    # Messages on each of the 30 days, oldest first.
    by_day: list[tuple[date, int]] = field(default_factory=list)
    # (issue id, title, messages), most first.
    by_issue: list[tuple[uuid.UUID, str, int]] = field(default_factory=list)
    # What the same alert for critical issues only would send, when it is not already.
    critical_only: int | None = None

    @property
    def sentence(self) -> str:
        return (
            f"In the last {PREVIEW_DAYS} days this alert would have sent "
            f"{self.messages} message{'s' if self.messages != 1 else ''} about "
            f"{self.issues} issue{'s' if self.issues != 1 else ''}. An estimate: it "
            "counts every stored finding as if it had arrived live."
        )


def preview(
    session: Session,
    company_id: uuid.UUID,
    spec: AlertSpec,
    now: datetime | None = None,
    *,
    with_suggestion: bool = True,
) -> Preview:
    """Replay the last 30 days with the alert's parts. Bursts are not replayed. Also
    what critical only would send, for the suggestion of a narrower alert."""
    now = now or datetime.now(UTC)
    start = now - timedelta(days=PREVIEW_DAYS)
    issues = list(
        session.exec(
            select(Issue)
            .join(Agent, col(Agent.id) == Issue.agent_id)
            .where(
                Issue.company_id == company_id,
                Issue.state != IssueState.ARCHIVED,
                col(Agent.deleted_at).is_(None),
            )
        ).all()
    )
    matching = [
        f
        for f in facts(session, issues)
        if filters_match(spec, f) and not muted(f.issue, now)
    ]
    events: dict[uuid.UUID, list[tuple[str, datetime]]] = defaultdict(list)
    ids = [f.issue.id for f in matching]
    if ids and "new" in spec.events:
        firsts = session.exec(
            select(Finding.issue_id, func.min(Call.started_at))
            .join(Call, col(Call.id) == Finding.call_id)
            .where(
                col(Finding.issue_id).in_(ids),
                counted_finding(),
                Call.source == TraceSource.PRODUCTION,
                col(Call.deleted_at).is_(None),
            )
            .group_by(col(Finding.issue_id))
        ).all()
        for issue_id, first in firsts:
            if first is not None and first.replace(tzinfo=UTC) >= start:
                events[issue_id].append(("new", first.replace(tzinfo=UTC)))
    if ids and "reopened" in spec.events:
        rows = session.exec(
            select(DecisionRecord.subject, DecisionRecord.created_at).where(
                DecisionRecord.kind == DecisionKind.ISSUE_STATE,
                DecisionRecord.new_value == IssueState.REOPENED.value,
                col(DecisionRecord.subject).in_([str(i) for i in ids]),
                DecisionRecord.created_at >= start,
            )
        ).all()
        for subject, at in rows:
            events[uuid.UUID(subject)].append(("reopened", at.astimezone(UTC)))
    if ids and "spiking" in spec.events:
        for issue_id, times in _replay_spikes(session, matching, spec, start).items():
            events[issue_id].extend(("spiking", t.replace(tzinfo=UTC)) for t in times)
    result = Preview()
    per_day: dict[date, int] = defaultdict(int)
    titles = {
        f.issue.id: issue_title(f.issue.check_type, f.issue.key, f.issue.subject)
        for f in matching
    }
    channels = max(1, spec.destinations)
    for issue_id, happened in sorted(events.items(), key=lambda kv: -len(kv[1])):
        if not happened:
            continue
        result.issues += 1
        result.messages += len(happened) * channels
        result.by_issue.append((issue_id, titles[issue_id], len(happened) * channels))
        for kind, at in happened:
            result.by_event[kind] = result.by_event.get(kind, 0) + 1
            per_day[at.date()] += channels
        if len(result.examples) < 5:
            result.examples.append(titles[issue_id])
    first_day = start.date()
    result.by_day = [
        (first_day + timedelta(days=i), per_day.get(first_day + timedelta(days=i), 0))
        for i in range(PREVIEW_DAYS + 1)
    ]
    if with_suggestion and not spec.issue_ids and spec.severities != ["critical"]:
        narrower = replace(spec, severities=["critical"])
        result.critical_only = preview(
            session, company_id, narrower, now, with_suggestion=False
        ).messages
    return result


def _replay_spikes(
    session: Session,
    matching: list[IssueFacts],
    spec: AlertSpec,
    start: datetime,
) -> dict[uuid.UUID, list[datetime]]:
    """Spiking replayed at each of the issue's calls: fires on crossing, quiet while
    above, at most once per How often."""
    window = timedelta(hours=spec.spike_hours)
    every = EVERY[spec.spike_every]
    since = (start - window).replace(tzinfo=None)
    agent_ids = {f.issue.agent_id for f in matching}
    agent_calls: dict[uuid.UUID, list[datetime]] = defaultdict(list)
    for agent_id, started in session.exec(
        select(Call.agent_id, Call.started_at)
        .where(
            col(Call.agent_id).in_(agent_ids),
            Call.source == TraceSource.PRODUCTION,
            col(Call.deleted_at).is_(None),
            Call.started_at >= since,
        )
        .order_by(col(Call.started_at))
    ).all():
        agent_calls[agent_id].append(started)
    issue_calls: dict[uuid.UUID, list[datetime]] = defaultdict(list)
    for issue_id, started in session.exec(
        select(Finding.issue_id, Call.started_at)
        .join(Call, col(Call.id) == Finding.call_id)
        .where(
            col(Finding.issue_id).in_([f.issue.id for f in matching]),
            counted_finding(),
            Call.source == TraceSource.PRODUCTION,
            col(Call.deleted_at).is_(None),
            Call.started_at >= since,
        )
        .distinct()
        .order_by(col(Call.started_at))
    ).all():
        issue_calls[issue_id].append(started)
    fired: dict[uuid.UUID, list[datetime]] = {}
    naive_start = start.replace(tzinfo=None)
    for fact in matching:
        times = issue_calls.get(fact.issue.id, [])
        agent = agent_calls.get(fact.issue.agent_id, [])
        above = False
        last: datetime | None = None
        for t in times:
            calls = bisect_right(times, t) - bisect_left(times, t - window)
            total = bisect_right(agent, t) - bisect_left(agent, t - window)
            now_above = above_line(spec, calls, total)
            if now_above and not above and t >= naive_start:
                if last is None or t - last >= every:
                    fired.setdefault(fact.issue.id, []).append(t)
                    last = t
            above = now_above
    return fired


# --- Words -----------------------------------------------------------------------


def _join(items: list[str], word: str) -> str:
    """ "a", "a or b", "a, b or c" (the design's join)."""
    if len(items) <= 1:
        return items[0] if items else ""
    return f"{', '.join(items[:-1])} {word} {items[-1]}"


def sentence(
    spec: AlertSpec,
    *,
    agent_names: dict[str, str],
    issue_titles: dict[str, str],
    channels: list[str],
    kind_names: dict[str, str] | None = None,
) -> str:
    """The alert as one sentence, worded as the design words it (Connexity
    Settings.dc.html, `parts`): "When a Critical issue is New or Reopened on any agent,
    tell #voice-alerts." The web app builds the same words client-side."""
    kind_names = kind_names or {}
    if spec.issue_ids:
        titles = [f"“{issue_titles[i]}”" for i in spec.issue_ids if i in issue_titles]
        which = (
            "a named issue"
            if not titles
            else f"{len(titles)} named issues"
            if len(titles) > 2
            else _join(titles, "or")
        )
    else:
        level = (
            ("Critical" if spec.severities[0] == "critical" else "Warning")
            if len(spec.severities) == 1
            else ""
        )
        kind = (
            kind_names.get(spec.kinds[0], spec.kinds[0]) if len(spec.kinds) == 1 else ""
        )
        noun = (f"{kind} " if kind else "") + "issue"
        if len(spec.kinds) > 1:
            noun += f" of {len(spec.kinds)} kinds"
        which = (
            f"a {level + ' ' if level else ''}{noun}"
            if level or kind
            else f"any {noun}"
        )
    when = (
        _join([EVENT_WORDS[e] for e in ALERT_EVENT_ORDER if e in spec.events], "or")
        or "…"
    )
    words = f"When {which} is {when}"
    if not spec.issue_ids:
        agents = (
            "any agent"
            if not spec.agent_ids
            else f"{len(spec.agent_ids)} agents"
            if len(spec.agent_ids) > 2
            else _join([agent_names.get(a, "an agent") for a in spec.agent_ids], "or")
        )
        words += f" on {agents}"
    words += f", tell {_join([f'#{c}' for c in channels], 'and') or 'a channel'}"
    if "spiking" in spec.events:
        words += f", at most once per issue per {spec.spike_every.value}"
    return words + "."


ALERT_EVENT_ORDER = ("new", "reopened", "spiking")


def narrowing(
    old: AlertSpec, new: AlertSpec, old_where: set[uuid.UUID], new_where: set[uuid.UUID]
) -> list[str]:
    """What in a change sends less: these need the person's yes."""
    why: list[str] = []
    if old.enabled and not new.enabled:
        why.append("turns the alert off")
    if set(old.events) - set(new.events):
        why.append("removes an event")
    if "spiking" in new.events and "spiking" in old.events:
        if new.spike_calls > old.spike_calls:
            why.append("raises the Spiking calls")
        if new.spike_share is not None and (
            old.spike_share is None or new.spike_share > old.spike_share
        ):
            why.append("raises the Spiking share")
        if new.spike_hours < old.spike_hours:
            why.append("shortens the Spiking window")
        if EVERY[new.spike_every] > EVERY[old.spike_every]:
            why.append("sends Spiking less often")
    for name, before, after in (
        ("severity", old.severities, new.severities),
        ("agent", old.agent_ids, new.agent_ids),
        ("kind", old.kinds, new.kinds),
        ("named issues", old.issue_ids, new.issue_ids),
    ):
        if after and (not before or set(before) - set(after)):
            why.append(f"narrows the {name} filter")
    if old_where - new_where:
        why.append("removes a destination")
    return why
