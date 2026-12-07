"""Work out which version of each component served a call, and keep each version once.

Voice side (Retell): a call carries the agent's version number. The first time a
version is seen, it is read from Retell and recorded as three components: the agent's
settings, its prompt, and its model. Skill side (n8n): an execution carries the
workflow as it ran, which is recorded when the execution is copied.

A provider that cannot be read never stops a call from being stored.
"""

import logging
import time
import uuid
from dataclasses import dataclass, replace
from typing import Any

from sqlmodel import Session, col, delete, select

from app import crud
from app.core.encryption import decrypt
from app.models.agent import Agent
from app.models.call import Call, CallComponent
from app.models.component_version import (
    STATE_KINDS,
    ComponentVersion,
    ServedBy,
    VersionResolveResult,
)
from app.models.enums import Platform
from app.models.execution import CallExecution
from app.models.integration import Integration
from app.models.trace import Trace, TraceComponent, TurnTaking
from app.services.fingerprint import (
    combined_fingerprint,
    fingerprint,
    mask_secrets,
    without,
)
from app.services.n8n import N8nError, get_n8n_execution
from app.services.retell_versions import (
    RetellReadError,
    get_retell_agent_at_version,
    get_retell_conversation_flow_at_version,
    get_retell_llm_at_version,
    list_retell_agent_versions,
)

logger = logging.getLogger(__name__)

# Fields that change without the content changing. Left out of a fingerprint.
_VOLATILE = (
    "version",
    "base_version",
    "is_published",
    "version_title",
    "last_modification_timestamp",
)
# The agent's link to its prompt is its own component, not part of its settings.
_AGENT_NOT_SETTINGS = (*_VOLATILE, "response_engine")
# The model an LLM or flow runs on. ``model_config`` is Retell's current field (a
# cascading, speech-to-speech or duplex model); the flat ones are older and still sent
# alongside it, except ``model`` on a speech-to-speech LLM, which sends ``s2s_model``.
_MODEL_FIELDS = (
    "model_config",
    "model",
    "s2s_model",
    "model_temperature",
    "model_high_priority",
    "model_choice",
)
_PROMPT_NOT_CONTENT = (*_VOLATILE, *_MODEL_FIELDS)
# Where a node sits on the canvas is not what the workflow does.
_NODE_NOT_CONTENT = ("position",)

SKILL_PROVIDER = "n8n"


def _link(kind: str, ref: str, version: str) -> dict[str, str]:
    return {"kind": kind, "ref": ref, "version": version}


def turn_taking_of(content: object) -> TurnTaking | None:
    """A Retell agent version's turn-taking settings, in the standard's names (105.07).
    None when it has none of them."""
    if not isinstance(content, dict):
        return None

    def number(key: str) -> float | None:
        value = content.get(key)
        if isinstance(value, bool) or not isinstance(value, int | float):
            return None
        return float(value) if 0 <= value <= 1 else None

    def text(key: str) -> str | None:
        value = content.get(key)
        return value[:64] if isinstance(value, str) and value else None

    reminder = content.get("reminder_trigger_ms")
    dynamic = content.get("enable_dynamic_responsiveness")
    settings = TurnTaking(
        responsiveness=number("responsiveness"),
        dynamic_responsiveness=dynamic if isinstance(dynamic, bool) else None,
        interruption_sensitivity=number("interruption_sensitivity"),
        noise_cancellation=text("denoising_mode"),
        speech_to_text_mode=text("stt_mode"),
        silence_reminder_ms=int(reminder)
        if isinstance(reminder, int | float)
        and not isinstance(reminder, bool)
        and reminder >= 0
        else None,
    )
    return settings if settings.model_dump(exclude_none=True) else None


def _as_component(row: ComponentVersion) -> TraceComponent:
    return TraceComponent(
        kind=row.kind,
        name=row.name,
        ref=row.ref,
        version=row.version or None,
        fingerprint=row.fingerprint,
        turn_taking=turn_taking_of(row.content) if row.kind == "agent" else None,
    )


def _model_of(prompt: dict[str, Any]) -> dict[str, Any]:
    return {key: prompt[key] for key in _MODEL_FIELDS if prompt.get(key) is not None}


def _model_name(model: dict[str, Any]) -> str | None:
    config = model.get("model_config")
    primary = config.get("primary") if isinstance(config, dict) else None
    choice = model.get("model_choice")
    for name in (
        primary.get("model") if isinstance(primary, dict) else None,
        model.get("model"),
        model.get("s2s_model"),
        choice.get("model") if isinstance(choice, dict) else None,
    ):
        if isinstance(name, str) and name:
            return name
    return None


@dataclass(frozen=True)
class RetellVersionContent:
    """One agent version as Retell holds it: its settings, and its prompt or flow."""

    version: str
    settings: dict[str, Any]
    prompt_kind: str  # prompt or flow
    prompt_ref: str | None
    engine_version: Any
    prompt: dict[str, Any] | None

    @property
    def prompt_content(self) -> dict[str, Any] | None:
        """The prompt or flow as the catalogue keeps it: secrets masked, without the
        fields that change while the content does not, and without the model."""
        if self.prompt is None:
            return None
        return prompt_content(self.prompt)


def prompt_content(prompt: dict[str, Any]) -> dict[str, Any]:
    """A prompt or flow without its volatile and model fields, secrets masked: what a
    prompt fingerprint covers today."""
    return mask_secrets(without(prompt, _PROMPT_NOT_CONTENT))


async def fetch_retell_version(
    *, api_key: str, provider_agent_id: str, version: str | int | None
) -> RetellVersionContent:
    """Read one agent version from Retell (the latest when ``version`` is none).

    Raises:
        RetellReadError: Retell cannot be read.
    """
    settings = await get_retell_agent_at_version(api_key, provider_agent_id, version)
    engine = settings.get("response_engine")
    engine = engine if isinstance(engine, dict) else {}
    engine_type = engine.get("type")
    engine_version = engine.get("version")
    prompt: dict[str, Any] | None = None
    prompt_kind, prompt_ref = "prompt", None
    if engine_type == "retell-llm" and engine.get("llm_id"):
        prompt_ref = str(engine["llm_id"])
        prompt = await get_retell_llm_at_version(api_key, prompt_ref, engine_version)
    elif engine_type == "conversation-flow" and engine.get("conversation_flow_id"):
        prompt_kind, prompt_ref = "flow", str(engine["conversation_flow_id"])
        prompt = await get_retell_conversation_flow_at_version(
            api_key, prompt_ref, engine_version
        )
    number = settings.get("version")
    return RetellVersionContent(
        version=str(version)
        if version is not None
        else str(number)
        if isinstance(number, int)
        else "",
        settings=settings,
        prompt_kind=prompt_kind,
        prompt_ref=prompt_ref,
        engine_version=engine_version,
        prompt=prompt,
    )


class RetellVersionMissing(RetellReadError):
    """The version asked for is not one Retell holds for the agent."""

    def __init__(self, version: str, known: list[int]) -> None:
        self.known = known
        super().__init__(f"Retell holds no version {version} of the agent")


def same_version_content(a: RetellVersionContent, b: RetellVersionContent) -> bool:
    """Whether two versions hold the same settings, prompt and model: on Retell,
    publishing leaves a new draft identical to what was published."""

    def settings(read: RetellVersionContent) -> str:
        return fingerprint(without(read.settings, _AGENT_NOT_SETTINGS))

    def prompt(read: RetellVersionContent) -> str | None:
        return fingerprint(without(read.prompt, _VOLATILE)) if read.prompt else None

    return settings(a) == settings(b) and prompt(a) == prompt(b)


async def fetch_retell_version_to_spec(
    *, api_key: str, provider_agent_id: str, version: str | None = None
) -> RetellVersionContent:
    """The version a spec is written against, as Retell holds it now (102.57475).

    By default the newest version, the latest draft (Decided, Dmytro 2026-12-07,
    "the spec follows the latest draft"). A draft identical to the newest published
    version is that published version under a new number, so the published number is
    used. With ``version``, that version.

    Raises:
        RetellVersionMissing: Retell lists versions, and ``version`` is not one.
        RetellReadError: Retell cannot be read, or names no version.
    """
    versions = await list_retell_agent_versions(api_key, provider_agent_id)
    every = sorted({v["version"] for v in versions})
    published = [v["version"] for v in versions if v.get("is_published") is True]
    if version is not None:
        if every and (not version.isdigit() or int(version) not in every):
            raise RetellVersionMissing(version, every)
        chosen: int | str | None = version
    else:
        chosen = every[-1] if every else None
    try:
        read = await fetch_retell_version(
            api_key=api_key, provider_agent_id=provider_agent_id, version=chosen
        )
    except RetellReadError as error:
        if version is not None and str(error) == "Retell answered 404":
            raise RetellVersionMissing(version, every) from error
        raise
    if not read.version:
        msg = "Retell named no version of the agent"
        raise RetellReadError(msg)
    if version is None and published and max(published) != chosen:
        live = await fetch_retell_version(
            api_key=api_key, provider_agent_id=provider_agent_id, version=max(published)
        )
        if same_version_content(read, live):
            return live
    return read


def record_retell_version(
    *,
    session: Session,
    agent: Agent,
    provider_agent_id: str,
    read: RetellVersionContent,
) -> ComponentVersion:
    """Record a version read from Retell in the catalogue: its settings, its prompt or
    flow, and its model. A version already recorded is left as it is."""
    links: list[dict[str, str]] = []
    content = read.prompt_content
    if read.prompt is not None and content is not None and read.prompt_ref is not None:
        # No version named: the content's own hash stands in, so that two different
        # prompts are never filed as one.
        prompt_version = (
            str(read.engine_version)
            if read.engine_version is not None
            else fingerprint(content)[:12]
        )
        crud.record_component_version(
            session=session,
            agent_id=agent.id,
            company_id=agent.company_id,
            kind=read.prompt_kind,
            name="Conversation flow" if read.prompt_kind == "flow" else "Prompt",
            ref=read.prompt_ref,
            version=prompt_version,
            fingerprint=fingerprint(content),
            content=content,
        )
        links.append(_link(read.prompt_kind, read.prompt_ref, prompt_version))

        model = _model_of(read.prompt)
        model_name = _model_name(model)
        if model_name:
            crud.record_component_version(
                session=session,
                agent_id=agent.id,
                company_id=agent.company_id,
                kind="model",
                name=model_name,
                ref=model_name,
                # A model has no version of its own; its settings tell two uses apart.
                version=fingerprint(model)[:12],
                fingerprint=fingerprint(model),
                content=model,
            )
            links.append(_link("model", model_name, fingerprint(model)[:12]))

    settings = mask_secrets(without(read.settings, _AGENT_NOT_SETTINGS))
    row, _created = crud.record_component_version(
        session=session,
        agent_id=agent.id,
        company_id=agent.company_id,
        kind="agent",
        name=str(read.settings.get("agent_name") or provider_agent_id),
        ref=provider_agent_id,
        version=read.version,
        fingerprint=fingerprint(settings),
        content=settings,
        links=links,
    )
    return row


async def _read_retell_version(
    *,
    session: Session,
    agent: Agent,
    api_key: str,
    provider_agent_id: str,
    version: str,
) -> ComponentVersion:
    """Read one agent version from Retell and record its components."""
    read = await fetch_retell_version(
        api_key=api_key, provider_agent_id=provider_agent_id, version=version
    )
    return record_retell_version(
        session=session, agent=agent, provider_agent_id=provider_agent_id, read=read
    )


# Retell tools that end the conversation: a test lets them run as on a real call.
ENDING_TOOL_TYPES = frozenset({"end_call", "transfer_call"})


@dataclass(frozen=True)
class RetellTool:
    name: str
    ends_call: bool
    # The tool's own JSON Schema for its arguments; none for a tool without one (a
    # hang-up, a transfer, Retell's built-in tools).
    parameters: dict[str, Any] | None = None


@dataclass(frozen=True)
class RetellVersionRead:
    """What a run reads of the Retell version it tests, in one go."""

    version: int | None
    fingerprint: str
    tools: list[RetellTool]


def _tools_in(body: object) -> list[RetellTool]:
    """Every tool a prompt or flow declares (``general_tools``, a state's or a
    flow's ``tools``), by name, once each."""
    found: dict[str, RetellTool] = {}
    variants: dict[str, list[dict[str, Any]]] = {}

    def walk(node: object) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
            return
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            if key in ("general_tools", "tools") and isinstance(value, list):
                for tool in value:
                    if not isinstance(tool, dict):
                        continue
                    name = tool.get("name")
                    if not (isinstance(name, str) and name):
                        continue
                    parameters = tool.get("parameters")
                    schema = (
                        parameters
                        if isinstance(parameters, dict) and parameters
                        else None
                    )
                    if name not in found:
                        found[name] = RetellTool(
                            name=name,
                            ends_call=tool.get("type") in ENDING_TOOL_TYPES,
                            parameters=schema,
                        )
                        variants[name] = [schema] if schema else []
                    elif schema and schema not in variants[name]:
                        # The same tool declared again with another schema (another
                        # state or node): a call obeys the tool when it obeys any.
                        variants[name].append(schema)
                        found[name] = replace(
                            found[name],
                            parameters=variants[name][0]
                            if len(variants[name]) == 1
                            else {"anyOf": list(variants[name])},
                        )
            walk(value)

    walk(body)
    return list(found.values())


async def read_retell_version(
    *, api_key: str, provider_agent_id: str, version: int | None
) -> RetellVersionRead:
    """The version's number (the latest when ``version`` is none), one fingerprint of
    everything it does (its settings, and its prompt or flow with the model) and the
    tools it declares.

    Read fresh from Retell every time, never from the catalogue: an unpublished version
    is edited in place under the same number, and the catalogue keeps the first content
    it saw.

    Raises:
        RetellReadError: Retell cannot be read.
    """
    settings = await get_retell_agent_at_version(api_key, provider_agent_id, version)
    engine = settings.get("response_engine")
    engine = engine if isinstance(engine, dict) else {}
    engine_version = engine.get("version")
    prompt: dict[str, Any] | None = None
    if engine.get("type") == "retell-llm" and engine.get("llm_id"):
        prompt = await get_retell_llm_at_version(
            api_key, str(engine["llm_id"]), engine_version
        )
    elif engine.get("type") == "conversation-flow" and engine.get(
        "conversation_flow_id"
    ):
        prompt = await get_retell_conversation_flow_at_version(
            api_key, str(engine["conversation_flow_id"]), engine_version
        )
    number = settings.get("version")
    return RetellVersionRead(
        version=number if isinstance(number, int) else version,
        fingerprint=fingerprint(
            {
                "agent": mask_secrets(without(settings, _AGENT_NOT_SETTINGS)),
                "engine": {k: v for k, v in engine.items() if k != "version"},
                "prompt": mask_secrets(without(prompt, _VOLATILE))
                if prompt is not None
                else None,
            }
        ),
        tools=_tools_in(prompt),
    )


def _components_from_catalogue(
    *, session: Session, agent: Agent, agent_row: ComponentVersion
) -> list[TraceComponent]:
    components = [_as_component(agent_row)]
    for link in agent_row.links or []:
        linked = crud.get_component_version(
            session=session,
            agent_id=agent.id,
            kind=link["kind"],
            ref=link["ref"],
            version=link["version"],
        )
        if linked is not None:
            component = _as_component(linked)
            if linked.kind == "model":
                component.version = None
            components.append(component)
    return components


async def retell_components(
    *,
    session: Session,
    agent: Agent,
    api_key: str,
    provider_agent_id: str,
    version: str,
) -> tuple[list[TraceComponent], bool]:
    """What served a call on ``version`` of a Retell agent.

    Reads Retell only the first time a version is seen.

    Returns:
        The components, and whether Retell was read.

    Raises:
        RetellReadError: The version is not in the catalogue and Retell cannot be read.
    """
    row = crud.get_component_version(
        session=session,
        agent_id=agent.id,
        kind="agent",
        ref=provider_agent_id,
        version=version,
    )
    read = row is None
    if row is None:
        row = await _read_retell_version(
            session=session,
            agent=agent,
            api_key=api_key,
            provider_agent_id=provider_agent_id,
            version=version,
        )
    return (
        _components_from_catalogue(session=session, agent=agent, agent_row=row),
        read,
    )


async def add_retell_components(
    *, session: Session, agent: Agent, api_key: str, trace: Trace
) -> Trace:
    """``trace`` with its agent component replaced by agent, prompt and model.

    Never raises: when the version cannot be resolved the trace is returned unchanged,
    and the agent's stored calls can be resolved later.
    """
    agent_component = next(
        (c for c in trace.components or [] if c.kind == "agent"), None
    )
    if (
        agent_component is None
        or not agent_component.ref
        or not agent_component.version
    ):
        return trace
    try:
        resolved, _read = await retell_components(
            session=session,
            agent=agent,
            api_key=api_key,
            provider_agent_id=agent_component.ref,
            version=agent_component.version,
        )
    except RetellReadError as exc:
        logger.warning(
            "Version %s of agent %s could not be read: %s",
            agent_component.version,
            agent.id,
            exc,
        )
        return trace
    except Exception:  # noqa: BLE001 - a call is stored whether or not this works
        session.rollback()
        logger.exception("Version of agent %s could not be resolved", agent.id)
        return trace
    others = [c for c in trace.components or [] if c.kind not in STATE_KINDS]
    return trace.model_copy(update={"components": [*resolved, *others]})


# ── Skills ─────────────────────────────────────────────────────────


def record_skill_version(
    *, session: Session, call: Call, payload: dict[str, Any]
) -> tuple[str, bool] | None:
    """Record the workflow an n8n execution carried.

    n8n can only return a workflow's current version, so the copy inside an execution
    is the only record of what ran.

    Returns:
        The version it is filed under and whether it was new; ``None`` when the
        execution carries no workflow.
    """
    workflow = payload.get("workflowData")
    workflow_id = payload.get("workflowId")
    if not isinstance(workflow, dict) or workflow_id is None:
        return None
    nodes = [
        without(node, _NODE_NOT_CONTENT)
        for node in workflow.get("nodes") or []
        if isinstance(node, dict)
    ]
    content = mask_secrets(
        {
            "nodes": sorted(nodes, key=lambda node: str(node.get("name"))),
            "connections": workflow.get("connections"),
            "settings": workflow.get("settings"),
        }
    )
    digest = fingerprint(content)
    # An n8n too old to report a version id: the content's own hash stands in.
    version = str(payload.get("workflowVersionId") or digest[:12])
    _row, created = crud.record_component_version(
        session=session,
        agent_id=call.agent_id,
        company_id=call.company_id,
        kind="skill",
        name=str(workflow.get("name") or workflow_id),
        ref=str(workflow_id),
        version=version,
        fingerprint=digest,
        content=content,
    )
    return version, created


def served_by(*, session: Session, call: Call, trace: Trace) -> list[ServedBy]:
    """What served ``call``: the trace's components, and a skill per workflow that ran."""
    rows = crud.list_component_versions(session=session, agent_id=call.agent_id)
    by_version = {(row.kind, row.ref, row.version): row for row in rows}
    # A model has no version of its own; it is found by its fingerprint.
    by_fingerprint = {(row.kind, row.ref, row.fingerprint): row for row in rows}
    listed: list[ServedBy] = []
    for component in trace.components or []:
        ref = component.ref or ""
        row = by_version.get((component.kind, ref, component.version or "")) or (
            by_fingerprint.get((component.kind, ref, component.fingerprint or ""))
        )
        listed.append(
            ServedBy(
                kind=component.kind,
                name=component.name,
                ref=component.ref,
                version=component.version,
                fingerprint=component.fingerprint,
                component_version_id=row.id if row else None,
            )
        )

    skills = {(row.ref, row.version): row for row in rows if row.kind == "skill"}
    seen: set[tuple[str, str | None]] = set()
    for execution in session.exec(
        select(CallExecution)
        .where(CallExecution.call_id == call.id)
        .order_by(col(CallExecution.started_at))
    ).all():
        key = (execution.workflow_id or "", execution.workflow_version)
        if not execution.workflow_id or key in seen:
            continue
        seen.add(key)
        row = skills.get((execution.workflow_id, execution.workflow_version or ""))
        listed.append(
            ServedBy(
                kind="skill",
                name=execution.workflow_name or execution.workflow_id,
                ref=execution.workflow_id,
                version=execution.workflow_version,
                fingerprint=row.fingerprint if row else None,
                component_version_id=row.id if row else None,
            )
        )
    return listed


# ── Stored calls ───────────────────────────────────────────────────


def _apply(session: Session, call: Call, components: list[TraceComponent]) -> None:
    """Replace the state components of a stored call, keeping any others it has."""
    kept = [
        row
        for row in session.exec(
            select(CallComponent)
            .where(CallComponent.call_id == call.id)
            .order_by(col(CallComponent.seq))
        ).all()
        if row.kind not in STATE_KINDS
    ]
    others = [
        TraceComponent(
            kind=row.kind,
            name=row.name,
            ref=row.ref,
            version=row.version,
            fingerprint=row.fingerprint,
        )
        for row in kept
    ]
    session.exec(delete(CallComponent).where(col(CallComponent.call_id) == call.id))
    session.flush()
    for seq, component in enumerate([*components, *others]):
        session.add(
            CallComponent(
                company_id=call.company_id,
                call_id=call.id,
                seq=seq,
                kind=component.kind,
                name=component.name,
                ref=component.ref,
                version=component.version,
                fingerprint=component.fingerprint,
            )
        )
    call.agent_version = components[0].version if components else call.agent_version
    call.state_fingerprint = combined_fingerprint(
        {c.kind: c.fingerprint for c in components if c.fingerprint}
    )
    session.add(call)


async def resolve_agent_versions(
    *, session: Session, agent: Agent
) -> VersionResolveResult:
    """Resolve what served the agent's stored calls. Safe to run again.

    Each agent version is read from the provider once. A workflow version is recorded
    for each stored execution the backend still holds.
    """
    result = VersionResolveResult(
        calls_resolved=0, calls_unresolved=0, versions_read=0, skills_recorded=0
    )
    problems: set[str] = set()

    if agent.platform == Platform.RETELL and agent.integration_id is not None:
        integration = session.get(Integration, agent.integration_id)
        api_key = decrypt(integration.encrypted_api_key) if integration else None
        pending = session.exec(
            select(Call, CallComponent)
            .join(CallComponent, col(CallComponent.call_id) == col(Call.id))
            .where(
                Call.agent_id == agent.id,
                col(Call.deleted_at).is_(None),
                col(Call.state_fingerprint).is_(None),
                CallComponent.kind == "agent",
            )
        ).all()
        resolved: dict[tuple[str, str], list[TraceComponent] | None] = {}
        for call, component in pending:
            if not component.ref or not component.version or api_key is None:
                result.calls_unresolved += 1
                continue
            key = (component.ref, component.version)
            if key not in resolved:
                try:
                    components, read = await retell_components(
                        session=session,
                        agent=agent,
                        api_key=api_key,
                        provider_agent_id=component.ref,
                        version=component.version,
                    )
                    result.versions_read += int(read)
                    resolved[key] = components
                except RetellReadError as exc:
                    problems.add(f"version {component.version}: {exc}")
                    resolved[key] = None
            components_for_call = resolved[key]
            if components_for_call is None:
                result.calls_unresolved += 1
                continue
            _apply(session, call, components_for_call)
            result.calls_resolved += 1
        session.commit()

    result.skills_recorded = await _record_missing_skills(
        session=session, agent_id=agent.id, problems=problems
    )
    result.problems = sorted(problems)
    return result


async def _record_missing_skills(
    *, session: Session, agent_id: uuid.UUID, problems: set[str]
) -> int:
    known = {
        (row.ref, row.version)
        for row in crud.list_component_versions(
            session=session, agent_id=agent_id, kind="skill"
        )
    }
    recorded = 0
    executions = session.exec(
        select(CallExecution, Call)
        .join(Call, col(Call.id) == col(CallExecution.call_id))
        .where(
            Call.agent_id == agent_id,
            CallExecution.provider == SKILL_PROVIDER,
            col(CallExecution.integration_id).is_not(None),
        )
        .order_by(col(CallExecution.started_at))
    ).all()
    integrations: dict[uuid.UUID, Integration | None] = {}
    for execution, call in executions:
        key = (execution.workflow_id or "", execution.workflow_version or "")
        if key in known or execution.integration_id is None:
            continue
        # One read per missing version, whether or not it succeeds.
        known.add(key)
        if execution.integration_id not in integrations:
            integrations[execution.integration_id] = session.get(
                Integration, execution.integration_id
            )
        integration = integrations[execution.integration_id]
        if integration is None:
            continue
        try:
            payload = await get_n8n_execution(
                integration.base_url or "",
                decrypt(integration.encrypted_api_key),
                execution.external_id,
            )
        except N8nError as exc:
            problems.add(f"{integration.name}: {exc}")
            continue
        skill = record_skill_version(session=session, call=call, payload=payload)
        if skill is None:
            continue
        version, created = skill
        recorded += int(created)
        if execution.workflow_version != version:
            # Filed under the content's hash: the execution must point at the same.
            execution.workflow_version = version
            session.add(execution)
            session.commit()
    return recorded


# ── Without being asked ────────────────────────────────────────────

# After a pass that left something unresolved (a version the provider no longer has, a
# provider that is down), the next automatic pass for that agent waits this long. Kept
# in this process only: another worker may try once more, which is harmless.
_RETRY_AFTER_SECONDS = 600.0
_retry_not_before: dict[uuid.UUID, float] = {}


def has_unresolved_versions(*, session: Session, agent_id: uuid.UUID) -> bool:
    """Whether any stored call of the agent names an agent version but no state yet."""
    return (
        session.exec(
            select(Call.id)
            .join(CallComponent, col(CallComponent.call_id) == col(Call.id))
            .where(
                Call.agent_id == agent_id,
                col(Call.deleted_at).is_(None),
                col(Call.state_fingerprint).is_(None),
                CallComponent.kind == "agent",
                col(CallComponent.version).is_not(None),
            )
            .limit(1)
        ).first()
        is not None
    )


async def resolve_agent_versions_quietly(*, session: Session, agent: Agent) -> None:
    """Resolve the agent's stored calls as part of background work. Never raises.

    Does nothing when every call is resolved, or when a recent pass could not finish.
    """
    now = time.monotonic()
    if _retry_not_before.get(agent.id, 0.0) > now:
        return
    try:
        if not has_unresolved_versions(session=session, agent_id=agent.id):
            return
        result = await resolve_agent_versions(session=session, agent=agent)
    except Exception:  # noqa: BLE001 - background work has no one to raise to
        session.rollback()
        logger.exception("Versions of agent %s could not be resolved", agent.id)
        _retry_not_before[agent.id] = now + _RETRY_AFTER_SECONDS
        return
    if result.calls_unresolved or result.problems:
        _retry_not_before[agent.id] = now + _RETRY_AFTER_SECONDS
        logger.warning(
            "Versions of agent %s: %d call(s) unresolved: %s",
            agent.id,
            result.calls_unresolved,
            "; ".join(result.problems),
        )
