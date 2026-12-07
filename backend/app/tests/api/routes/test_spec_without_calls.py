"""A spec for an agent with no calls yet, written against its version on Retell
(roadmap 102.5747, plan `plans/2026-12-07-spec-without-calls.md`). Retell is mocked
with invented agents, prompts and versions."""

from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import Agent, Company, Spec, User
from app.models.enums import Platform
from app.services.rule_context import prompt_inputs
from app.tests.api.routes.test_issue_page import _call
from app.tests.api.routes.test_mcp_issues import (  # noqa: F401
    FULL,
    _agent,
    _booking,
    _headers,
    _person,
    _settings,  # the autouse fixture that sets an encryption key
)
from app.tests.api.routes.test_spec_api import PROMPT, RULES, _catalogue, _read, _write

# Every test here answers Retell itself (respx), so the default "unreachable" stand-in
# for version reads is off.
pytestmark = [pytest.mark.provider_versions, pytest.mark.platform_reads]

API = settings.API_V1_STR
RETELL = "https://api.retellai.com"
LLM_ID = "llm_invented_front_desk"
LLM_PROMPT = (
    f"{PROMPT} Greet {{{{customer_name}}}} by name. It is {{{{current_time}}}} now; "
    "{{current_time_Europe/Paris}} in Paris."
)


class Retell:
    """An invented Retell account holding one agent's versions."""

    def __init__(self, agent: Agent, versions: list[tuple[int, bool]]) -> None:
        self.agent_id = agent.platform_agent_id or ""
        self.versions = versions
        self.read_versions: list[str | None] = []

    def list_versions(self, _request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "items": [
                    {"version": v, "is_published": published}
                    for v, published in sorted(self.versions, reverse=True)
                ],
                "has_more": False,
            },
        )

    def get_agent(self, request: httpx.Request) -> httpx.Response:
        version = request.url.params.get("version")
        self.read_versions.append(version)
        return httpx.Response(
            200,
            json={
                "agent_id": self.agent_id,
                "agent_name": "Front desk",
                "version": int(version) if version else max(self.versions)[0],
                "response_engine": {
                    "type": "retell-llm",
                    "llm_id": LLM_ID,
                    "version": int(version) if version else None,
                },
            },
        )

    def get_llm(self, _request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "llm_id": LLM_ID,
                "general_prompt": LLM_PROMPT,
                "default_dynamic_variables": {"clinic_city": "Lyon"},
                "model": "gpt-invented",
            },
        )

    def mock(self) -> None:
        respx.get(f"{RETELL}/list-agent-versions/{self.agent_id}").mock(
            side_effect=self.list_versions
        )
        respx.get(f"{RETELL}/get-agent/{self.agent_id}").mock(
            side_effect=self.get_agent
        )
        respx.get(f"{RETELL}/get-retell-llm/{LLM_ID}").mock(side_effect=self.get_llm)


def _new_agent(db: Session) -> tuple[User, Agent]:
    user = _person(db)
    return user, _agent(db, user, "Front desk")


def _specs(db: Session, agent: Agent) -> list[Spec]:
    return list(db.exec(select(Spec).where(Spec.agent_id == agent.id)).all())


@respx.mock
def test_a_draft_identical_to_the_published_version_is_specced_as_it_before_any_call(
    client: TestClient, db: Session
) -> None:
    user, agent = _new_agent(db)
    retell = Retell(agent, [(3, True), (4, False)])
    retell.mock()

    before = _read(client, user, agent).json()
    assert before["data"]["current_agent_version"] is None
    steps = " ".join(before["next_steps"])
    assert "first call" not in steps and "write_spec" in steps
    assert "newest draft" in steps

    r = _write(client, user, agent, RULES)

    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["spec"]["agent_version"] == "3"
    assert (data["state"], data["current_agent_version"]) == ("current", "3")
    assert data["changes"]["quotes_checked"] is True
    # The newest draft, 4, holds what 3 published: it is specced as 3 (102.57475).
    assert retell.read_versions == ["4", "3"]

    after = _read(client, user, agent).json()["data"]
    assert (after["state"], after["current_agent_version"]) == ("current", "3")
    # The inputs the prompt names, without Retell's own call variables.
    assert [(k["name"], k["calls"]) for k in after["known_inputs"]] == [
        ("clinic_city", 0),
        ("customer_name", 0),
    ]


@respx.mock
def test_an_agent_never_published_is_specced_against_its_newest_draft(
    client: TestClient, db: Session
) -> None:
    user, agent = _new_agent(db)
    Retell(agent, [(1, False), (2, False)]).mock()

    r = _write(client, user, agent, RULES)

    assert r.status_code == 200, r.text
    assert r.json()["data"]["spec"]["agent_version"] == "2"


@respx.mock
def test_with_no_version_listed_the_latest_version_is_specced(
    client: TestClient, db: Session
) -> None:
    user, agent = _new_agent(db)
    retell = Retell(agent, [(6, False)])
    retell.mock()
    respx.get(f"{RETELL}/list-agent-versions/{agent.platform_agent_id}").mock(
        return_value=httpx.Response(200, json={"items": [], "has_more": False})
    )

    r = _write(client, user, agent, RULES)

    assert r.status_code == 200, r.text
    assert r.json()["data"]["spec"]["agent_version"] == "6"
    assert retell.read_versions == [None]


@respx.mock
@pytest.mark.parametrize(
    ("inputs", "accepted"),
    [
        (["customer_name"], True),
        (["clinic_city"], True),
        (["current_time"], False),
        (["booking_reference"], False),
    ],
)
def test_rule_inputs_are_checked_against_the_prompt_on_retell(
    client: TestClient, db: Session, inputs: list[str], accepted: bool
) -> None:
    user, agent = _new_agent(db)
    Retell(agent, [(3, True)]).mock()

    r = _write(client, user, agent, [RULES[0] | {"inputs": inputs}])

    if accepted:
        assert r.status_code == 200, r.text
        rule = r.json()["data"]["groups"][0]["rules"][0]
        assert rule["inputs"] == inputs
    else:
        assert r.status_code == 422, r.text
        problems = " ".join(r.json()["detail"]["next_steps"])
        assert f"carry an input named '{inputs[0]}'" in problems
        assert "clinic_city, customer_name" in problems
        assert _specs(db, agent) == []


@respx.mock
def test_a_quote_not_in_the_prompt_on_retell_is_refused(
    client: TestClient, db: Session
) -> None:
    user, agent = _new_agent(db)
    Retell(agent, [(3, True)]).mock()

    r = _write(
        client,
        user,
        agent,
        [RULES[0] | {"quote": "always offer a free whitening session to callers"}],
    )

    assert r.status_code == 422, r.text
    assert any(
        "not in the prompt of version 3" in s for s in r.json()["detail"]["next_steps"]
    )
    assert _specs(db, agent) == []


@respx.mock
def test_once_calls_arrive_the_spec_follows_the_agents_version(
    client: TestClient, db: Session
) -> None:
    user, agent = _new_agent(db)
    Retell(agent, [(3, True)]).mock()
    assert _write(client, user, agent, RULES).status_code == 200

    # The first call runs on the version the spec was written against.
    _call(db, agent, _booking(1, FULL), days_ago=0.5, version=3)
    assert _read(client, user, agent).json()["data"]["state"] == "current"

    # Then the agent moves on: the spec is copied to the new version for review.
    _catalogue(db, agent, "4")
    _call(db, agent, _booking(1, FULL), days_ago=0, version=4)
    body = _read(client, user, agent).json()
    assert (body["data"]["state"], body["data"]["current_agent_version"]) == (
        "needs_review",
        "4",
    )
    assert any("moved to version 4" in s for s in body["next_steps"])


@respx.mock
@pytest.mark.parametrize(
    "answer",
    [
        httpx.ReadTimeout("slow"),
        httpx.Response(500, json={"message": "boom"}),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json={"items": "not a list"}),
    ],
)
def test_when_retell_cannot_be_read_nothing_is_stored(
    client: TestClient, db: Session, answer: Any
) -> None:
    user, agent = _new_agent(db)
    route = respx.get(f"{RETELL}/list-agent-versions/{agent.platform_agent_id}")
    if isinstance(answer, Exception):
        route.mock(side_effect=answer)
    else:
        route.mock(return_value=answer)

    r = _write(client, user, agent, RULES)

    assert r.status_code == 422, r.text
    assert r.json()["detail"]["error"] == (
        "Retell could not be read, so the agent's prompt is not known"
    )
    assert _specs(db, agent) == []
    assert _read(client, user, agent).json()["data"]["current_agent_version"] is None


def test_an_agent_on_another_platform_cannot_be_specced_yet(
    client: TestClient, db: Session
) -> None:
    user, agent = _new_agent(db)
    agent.platform = Platform.VAPI
    db.add(agent)
    db.commit()

    r = _write(client, user, agent, RULES)

    assert r.status_code == 422
    assert r.json()["detail"]["error"] == (
        "Connexity cannot read this agent's prompt from Vapi yet, so it cannot check "
        "a spec"
    )
    steps = _read(client, user, agent).json()["next_steps"]
    assert any("cannot read this agent's prompt from Vapi" in s for s in steps)


def test_an_agent_with_no_calls_is_asked_for_its_spec(
    client: TestClient, db: Session
) -> None:
    user, _ = _new_agent(db)
    company = db.get(Company, user.company_id)
    assert company is not None
    company.first_scan_done_at = datetime.now(UTC)
    db.add(company)
    db.commit()
    base = f"{API}/mcp/workspaces/{user.company_id}"

    readiness = client.get(f"{base}/readiness", headers=_headers(user)).json()
    assert any(
        "Write each agent's spec" in s and "Front desk" in s
        for s in readiness["next_steps"]
    )


def test_the_inputs_a_prompt_names() -> None:
    flow = {
        "nodes": [
            {"instruction": {"text": "Confirm {{ booking_reference }} with {{name}}."}},
            {"instruction": {"text": "Today is {{current_calendar_Asia/Tokyo}}."}},
        ],
        "default_dynamic_variables": {"name": "there", "notes": "x" * 201},
    }

    known, long = prompt_inputs(flow)

    assert sorted(known) == ["booking_reference", "name", "notes"]
    assert known["notes"].longest == 201
    assert long == {"notes"}
    assert prompt_inputs(None) == ({}, set())
