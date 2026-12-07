"""A stand-in for reading an agent's version from its platform when a spec is written
(102.57475), for tests that are not about that read.

It answers with what Connexity already holds: the version of the agent's newest call
(or the one named) and the prompt the catalogue recorded for it, as if the platform
still held that prompt unchanged. Tests about the read mark themselves
``provider_versions`` and answer Retell themselves.
"""

from sqlmodel import Session

from app import crud
from app.models import Agent
from app.services.component_versions import RetellVersionContent
from app.services.spec import SpecRefused


def recorded_version(
    session: Session, agent: Agent, agent_version: str | None
) -> RetellVersionContent:
    version = agent_version or crud.current_agent_version(
        session=session, agent_id=agent.id
    )
    if version is None:
        raise SpecRefused(
            "Retell could not be read, so the agent's prompt is not known",
            ["Retell: not reachable in tests."],
        )
    prompt = crud.agent_prompt(session=session, agent=agent, agent_version=version)
    content = prompt.content if prompt is not None else None
    return RetellVersionContent(
        version=version,
        settings={},
        prompt_kind=prompt.kind if prompt is not None else "prompt",
        prompt_ref=None,
        engine_version=prompt.version if prompt is not None else None,
        prompt=content if isinstance(content, dict) else None,
    )
