"""Creating, changing, turning off and deleting an alert: the rules the web and the
assistant share (plans/2026-12-02-alerts-screens.md), so the two cannot drift.

On the web the person acts themselves and anyone in the workspace may do all of it
(Decided by Dmytro, 2026-12-02). Through MCP, anything that sends less needs the
person's yes (`approved`) and someone who can approve (105.185).
"""

import uuid
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime

from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.crud import alert as crud_alert
from app.crud import slack as crud_slack
from app.models.alert import (
    SPIKE_CALLS,
    SPIKE_HOURS,
    SPIKE_SHARE,
    Alert,
    AlertWrite,
    Destination,
    SpikeEvery,
)
from app.models.company import Company
from app.models.slack import SlackConnection
from app.models.user import User
from app.services import slack
from app.services.alerts import AlertSpec, Preview, narrowing, preview, sentence
from app.services.assistant_connection import site_url
from app.services.checks.registry import CHECKS
from app.services.issue_list import issue_title


class AlertRefused(Exception):
    """The change cannot be made. ``error`` is the sentence for the person; ``steps``
    are for the assistant."""

    def __init__(self, error: str, steps: list[str], status: int = 422) -> None:
        super().__init__(error)
        self.error = error
        self.steps = steps
        self.status = status


@dataclass
class Written:
    saved: bool
    preview: Preview
    alert: Alert | None = None
    destinations: list[Destination] = field(default_factory=list)
    deleted: bool = False
    change: str = ""
    narrower: list[str] = field(default_factory=list)
    # The alert, saved or not, as one sentence.
    sentence: str = ""


def connect_url() -> str:
    return f"{site_url()}/agency/?section=slack"


def spec_detail(spec: AlertSpec) -> dict[str, object]:
    return asdict(spec) | {"spike_every": spec.spike_every.value}


def usable_connection(
    session: Session, workspace: Company, connection_id: uuid.UUID
) -> SlackConnection:
    for connection in crud_slack.connections_for_workspace(
        session=session, workspace=workspace
    ):
        if connection.id == connection_id:
            return connection
    raise AlertRefused(
        "That Slack is not one this workspace may use",
        [
            "Call `list_destinations` and pass one of its `destinations` ids as "
            "`connection_id`."
        ],
        404,
    )


def slack_refusal(
    session: Session, connection: SlackConnection, error: slack.SlackError
) -> AlertRefused:
    """A Slack error as a refusal; removed access also marks the connection."""
    if error.needs_reconnecting:
        crud_slack.mark_needs_reconnecting(
            session=session, connection=connection, reason=error.message
        )
        step = (
            f"Tell the person {connection.team_name} needs reconnecting; an Admin "
            f"reconnects it at {connect_url()}."
        )
    elif error.problem is slack.SlackProblem.not_in_channel:
        step = (
            "Tell the person to invite Connexity to the channel in Slack "
            "(/invite @Connexity), then try again."
        )
    elif error.problem is slack.SlackProblem.rate_limited:
        step = f"Wait {error.retry_after or 60} seconds, then try again."
    elif error.problem is slack.SlackProblem.channel_archived:
        step = "Pick another channel (`list_destinations` with this `connection_id`)."
    else:
        step = (
            "Try again in a minute; if it fails again, report it with `send_feedback`."
        )
    status = {
        slack.SlackProblem.rate_limited: 429,
        slack.SlackProblem.unreachable: 502,
        slack.SlackProblem.refused: 502,
    }.get(error.problem, 409)
    return AlertRefused(error.message, [step], status)


def _require_approver(session: Session, user: User, workspace: Company) -> None:
    if crud.can_approve_in(session=session, user=user, workspace=workspace):
        return
    asking = crud.approver_names(session=session, workspace=workspace)
    raise AlertRefused(
        "The person you act for cannot approve this in this workspace.",
        [f"Tell the person this needs someone who can approve: {asking}."],
        403,
    )


def _empty_spec() -> AlertSpec:
    return AlertSpec(
        events=[],
        spike_calls=SPIKE_CALLS,
        spike_share=SPIKE_SHARE,
        spike_hours=SPIKE_HOURS,
        spike_every=SpikeEvery.day,
        severities=[],
        agent_ids=[],
        kinds=[],
        issue_ids=[],
    )


def _spec_from(body: AlertWrite, base: AlertSpec) -> AlertSpec:
    new = replace(base)
    if body.when is not None:
        new.events = list(dict.fromkeys(body.when))
    if body.spike_calls is not None:
        new.spike_calls = body.spike_calls
    if body.no_spike_share:
        new.spike_share = None
    elif body.spike_share is not None:
        new.spike_share = body.spike_share
    if body.spike_hours is not None:
        new.spike_hours = body.spike_hours
    if body.how_often is not None:
        new.spike_every = SpikeEvery(body.how_often)
    if body.severities is not None:
        new.severities = list(dict.fromkeys(body.severities))
    if body.enabled is not None:
        new.enabled = body.enabled
    if body.agent_ids is not None:
        new.agent_ids = [str(a) for a in dict.fromkeys(body.agent_ids)]
    if body.kinds is not None:
        new.kinds = list(dict.fromkeys(body.kinds))
    if body.issue_ids is not None:
        new.issue_ids = [str(i) for i in dict.fromkeys(body.issue_ids)]
    return new


def _problems(session: Session, workspace: Company, body: AlertWrite) -> list[str]:
    problems: list[str] = []
    if body.agent_ids is not None:
        ours = crud_alert.live_agent_ids(session=session, company_id=workspace.id)
        unknown = [str(a) for a in body.agent_ids if a not in ours]
        if unknown:
            problems.append(f"Agents not in this workspace: {', '.join(unknown)}.")
    if body.kinds is not None:
        known = crud_alert.known_kinds(session=session, company_id=workspace.id)
        unknown = sorted(set(body.kinds) - known - {c.type for c in CHECKS})
        if unknown:
            problems.append(
                f"Unknown kinds: {', '.join(unknown)}. A kind is a category key "
                "(`list_categories`) or a check type (`get_issue`'s check)."
            )
    if body.issue_ids is not None:
        ours_issues = set(
            crud_alert.issues_by_id(
                session=session, company_id=workspace.id, issue_ids=body.issue_ids
            )
        )
        unknown = [str(i) for i in body.issue_ids if i not in ours_issues]
        if unknown:
            problems.append(f"Issues not in this workspace: {', '.join(unknown)}.")
    return problems


async def _places(
    session: Session, workspace: Company, body: AlertWrite, old: list[Destination]
) -> list[tuple[uuid.UUID, str, str]]:
    """The channels, named from Slack, or the alert's own when not given."""
    if body.where is None:
        return [(d.slack_connection_id, d.channel_id, d.channel_name) for d in old]
    if body.where and not settings.slack_enabled:
        raise AlertRefused(
            "Slack is not set up on this Connexity",
            ["Tell the person alerts cannot be sent to Slack from this Connexity yet."],
            404,
        )
    places: list[tuple[uuid.UUID, str, str]] = []
    for place in body.where:
        connection = usable_connection(session, workspace, place.connection_id)
        known = next(
            (
                d
                for d in old
                if d.slack_connection_id == connection.id
                and d.channel_id == place.channel_id
            ),
            None,
        )
        if known is not None:
            places.append((connection.id, known.channel_id, known.channel_name))
            continue
        # A preview is asked on every change: it never calls Slack for a name.
        if not body.save:
            places.append(
                (
                    connection.id,
                    place.channel_id,
                    place.channel_name or place.channel_id,
                )
            )
            continue
        token = crud_slack.token_of(connection)
        try:
            if token is None:
                raise slack.SlackError(
                    slack.SlackProblem.access_removed, slack.ACCESS_REMOVED
                )
            channel = await slack.channel_info(token, channel_id=place.channel_id)
        except slack.SlackError as error:
            raise slack_refusal(session, connection, error) from error
        places.append((connection.id, channel.id, channel.name))
    return places


def _key(connection_id: uuid.UUID, channel_id: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"{connection_id}/{channel_id}")


async def write_alert(
    session: Session,
    *,
    workspace: Company,
    user: User,
    body: AlertWrite,
    assistant: str | None = None,
    by_assistant: bool,
) -> Written:
    """Create, change, turn off or delete an alert, or with ``save`` false only
    preview it. ``by_assistant``: through MCP, where sending less needs ``approved``
    and an approver; on the web the person acts themselves."""
    existing = (
        crud_alert.get_alert(
            session=session, company_id=workspace.id, alert_id=body.alert_id
        )
        if body.alert_id
        else None
    )
    if body.alert_id and existing is None:
        raise AlertRefused(
            "Alert not found in this workspace",
            ["Call `list_alerts` for this workspace's alert ids."],
            404,
        )
    old_where = (
        crud_alert.destinations_of(session=session, alert_ids=[existing.id])[
            existing.id
        ]
        if existing
        else []
    )
    old = AlertSpec.of(existing, len(old_where)) if existing else None
    recorded_by = assistant or ("your assistant" if by_assistant else None)

    if body.delete:
        if existing is None or old is None:
            raise AlertRefused(
                "Choose the alert to delete",
                ["Pass the `alert_id` of the alert to delete (`list_alerts`)."],
            )
        if by_assistant and not body.approved:
            raise AlertRefused(
                "Deleting an alert needs the person's yes",
                [
                    "Tell the person what this alert sends (its sentence in "
                    "`list_alerts`) and ask whether to delete it. Only after their yes, "
                    "call `write_alert` again with `delete` and `approved`.",
                    "Turning it off (`enabled` false) keeps it for later.",
                ],
                409,
            )
        if by_assistant:
            _require_approver(session, user, workspace)
        if body.save:
            session.add(
                crud_alert.alert_decision(
                    alert=existing,
                    change="deleted",
                    by=user,
                    assistant_name=recorded_by,
                    reason=body.reason,
                    detail={"before": spec_detail(old)},
                )
            )
            session.delete(existing)
            session.commit()
        return Written(
            saved=body.save, deleted=body.save, preview=Preview(), change="deleted"
        )

    base = old or _empty_spec()
    new = _spec_from(body, base)
    problems = _problems(session, workspace, body)
    if problems:
        raise AlertRefused(
            "The alert names agents, kinds or issues this workspace does not have",
            problems + ["Nothing was saved."],
        )
    places = await _places(session, workspace, body, old_where)
    new.destinations = len(places)
    narrower = (
        narrowing(
            old,
            new,
            {_key(d.slack_connection_id, d.channel_id) for d in old_where},
            {_key(c, ch) for c, ch, _ in places},
        )
        if old is not None
        else []
    )
    result = preview(session, workspace.id, new)
    issues = crud_alert.issues_by_id(
        session=session,
        company_id=workspace.id,
        issue_ids=[uuid.UUID(i) for i in new.issue_ids],
    )
    words = sentence(
        new,
        agent_names=crud_alert.agent_names(session=session, company_id=workspace.id),
        issue_titles={
            str(i.id): issue_title(i.check_type, i.key, i.subject)
            for i in issues.values()
        },
        channels=[name for _, _, name in places],
        kind_names=crud_alert.kind_names(session=session),
    )
    if narrower and by_assistant and not body.approved:
        raise AlertRefused(
            "This change sends less, so it needs the person's yes: "
            + "; ".join(narrower)
            + ".",
            [
                f"Tell the person what changes and that it {'; '.join(narrower)}. "
                f"Preview after the change: {result.sentence}",
                "Only after their yes, call `write_alert` again with the same inputs "
                "and `approved`.",
            ],
            409,
        )
    if narrower and by_assistant:
        _require_approver(session, user, workspace)
    if existing is None and body.save:
        missing: list[str] = []
        plain: list[str] = []
        if not new.events:
            missing.append("`when`: at least one of new, reopened, spiking")
            plain.append("at least one event")
        if not places:
            missing.append("`where`: at least one channel from `list_destinations`")
            plain.append("at least one channel")
        if missing:
            raise AlertRefused(
                "A new alert needs " + " and ".join(plain) + ".",
                [
                    "It needs " + " and ".join(missing) + ". Nothing was saved. Pass "
                    "`save` false to only preview."
                ],
            )
    if existing is not None and not new.events and body.save:
        raise AlertRefused(
            "An alert needs at least one event",
            ["To stop it, turn it off with `enabled` false (needs the person's yes)."],
        )
    if not body.save:
        return Written(saved=False, preview=result, narrower=narrower, sentence=words)

    alert = existing or Alert(company_id=workspace.id)
    if existing is None:
        alert.created_by_user_id = user.id
        alert.created_via = assistant
    alert.enabled = new.enabled
    alert.events = new.events
    alert.spike_calls = new.spike_calls
    alert.spike_share = new.spike_share
    alert.spike_hours = new.spike_hours
    alert.spike_every = new.spike_every
    alert.severities = new.severities
    alert.agent_ids = new.agent_ids
    alert.kinds = new.kinds
    alert.issue_ids = new.issue_ids
    alert.updated_at = datetime.now(UTC)
    session.add(alert)
    session.flush()
    destinations = [
        crud_alert.destination(
            session=session,
            company_id=workspace.id,
            connection_id=c,
            channel_id=ch,
            channel_name=name,
        )
        for c, ch, name in places
    ]
    if body.where is not None or existing is None:
        crud_alert.set_destinations(
            session=session, alert=alert, destination_ids=[d.id for d in destinations]
        )
    change = (
        "created"
        if existing is None
        else "turned_off"
        if old is not None and old.enabled and not new.enabled
        else "turned_on"
        if old is not None and not old.enabled and new.enabled
        else "changed"
    )
    session.add(
        crud_alert.alert_decision(
            alert=alert,
            change=change,
            by=user,
            assistant_name=recorded_by,
            reason=body.reason,
            detail={
                "before": spec_detail(old) if old else None,
                "after": spec_detail(new),
                "narrows": narrower,
            },
        )
    )
    session.commit()
    session.refresh(alert)
    return Written(
        saved=True,
        preview=result,
        alert=alert,
        destinations=destinations,
        change=change,
        narrower=narrower,
        sentence=words,
    )


async def send_test(
    session: Session, *, workspace: Company, alert: Alert, sender: str
) -> list[str]:
    """A test of an alert to each of its channels: its latest issue's card, or an
    example, marked as a test. Starts no thread. Answers the channels' names."""
    from app.services.alert_sending import test_card

    text = test_card(session, alert, sender, datetime.now(UTC))
    places = [
        (d.slack_connection_id, d.channel_id, d.channel_name)
        for d in crud_alert.destinations_of(session=session, alert_ids=[alert.id])[
            alert.id
        ]
    ]
    return await _post_test(session, workspace, places, text)


async def send_draft_test(
    session: Session, *, workspace: Company, body: AlertWrite, sender: str
) -> list[str]:
    """A test of parts not saved yet, to their channels (the design's "Send a test" on
    a draft)."""
    from app.services.alert_sending import test_card_for

    existing = (
        crud_alert.get_alert(
            session=session, company_id=workspace.id, alert_id=body.alert_id
        )
        if body.alert_id
        else None
    )
    old = (
        crud_alert.destinations_of(session=session, alert_ids=[existing.id])[
            existing.id
        ]
        if existing
        else []
    )
    base = AlertSpec.of(existing, len(old)) if existing else _empty_spec()
    spec = _spec_from(body, base)
    places = await _places(
        session, workspace, body.model_copy(update={"save": False}), old
    )
    if not places:
        raise AlertRefused(
            "Choose at least one channel.", ["Pass `where` with at least one channel."]
        )
    text = test_card_for(session, workspace.id, spec, sender, datetime.now(UTC))
    return await _post_test(session, workspace, places, text)


async def _post_test(
    session: Session,
    workspace: Company,
    places: list[tuple[uuid.UUID, str, str]],
    text: str,
) -> list[str]:
    channels: list[str] = []
    for connection_id, channel_id, name in places:
        connection = usable_connection(session, workspace, connection_id)
        token = crud_slack.token_of(connection)
        try:
            if token is None:
                raise slack.SlackError(
                    slack.SlackProblem.access_removed, slack.ACCESS_REMOVED
                )
            await slack.post_message(token, channel_id=channel_id, text=text)
        except slack.SlackError as error:
            raise slack_refusal(session, connection, error) from error
        channels.append(name)
    return channels


def describe(
    session: Session, workspace_id: uuid.UUID, alert: Alert, where: list[Destination]
) -> str:
    """The alert as one sentence."""
    issues = crud_alert.issues_by_id(
        session=session,
        company_id=workspace_id,
        issue_ids=[uuid.UUID(i) for i in alert.issue_ids],
    )
    return sentence(
        AlertSpec.of(alert, len(where)),
        agent_names=crud_alert.agent_names(session=session, company_id=workspace_id),
        issue_titles={
            str(i.id): issue_title(i.check_type, i.key, i.subject)
            for i in issues.values()
        },
        channels=[d.channel_name for d in where],
        kind_names=crud_alert.kind_names(session=session),
    )
