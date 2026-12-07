"""Writing a spec reads the agent's prompt live from Retell (roadmap 102.57475, plan
`plans/2026-12-07-spec-reads-live-prompt.md`). Retell is mocked with invented agents,
prompts and versions."""

from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import crud
from app.models import Agent, ComponentVersion, Spec, User
from app.tests.api.routes.test_issue_page import _call
from app.tests.api.routes.test_mcp_issues import (  # noqa: F401
    FULL,
    _agent,
    _booking,
    _headers,
    _person,
    _settings,  # the autouse fixture that sets an encryption key
)
from app.tests.api.routes.test_spec_api import PROMPT, RULES, _catalogue, _url

pytestmark = [pytest.mark.provider_versions, pytest.mark.platform_reads]

RETELL = "https://api.retellai.com"
LLM_ID = "llm_invented_desk"
EDITED = (
    f"{PROMPT} Always confirm the caller's name before booking. "
    "Mention the {{clinic_city}} clinic by name."
)
# Only in the edited prompt, and only in the old one.
NEW_QUOTE = {
    "text": "Confirm the caller's name before booking",
    "category": "booking",
    "quote": "Always confirm the caller's name before booking",
}
OLD_ONLY = "Never book on public holidays under any circumstances at all"


class Retell:
    """An invented Retell account: each version's prompt, and whether it is
    published. A version's LLM carries the same number."""

    def __init__(self, agent: Agent, versions: dict[int, tuple[bool, str]]) -> None:
        self.agent_id = agent.platform_agent_id or ""
        self.versions = versions
        self.reads: list[str | None] = []
        self.down = False

    def _list(self, _request: httpx.Request) -> httpx.Response:
        if self.down:
            return httpx.Response(503, json={"message": "down"})
        return httpx.Response(
            200,
            json=[
                {"version": v, "is_published": published}
                for v, (published, _) in sorted(self.versions.items(), reverse=True)
            ],
        )

    def _agent(self, request: httpx.Request) -> httpx.Response:
        version = int(request.url.params.get("version") or max(self.versions))
        self.reads.append(str(version))
        return httpx.Response(
            200,
            json={
                "agent_id": self.agent_id,
                "agent_name": "Front desk",
                "version": version,
                "is_published": self.versions[version][0],
                "voice_id": "voice_invented",
                "response_engine": {
                    "type": "retell-llm",
                    "llm_id": LLM_ID,
                    "version": version,
                },
            },
        )

    def _llm(self, request: httpx.Request) -> httpx.Response:
        version = int(request.url.params.get("version") or max(self.versions))
        return httpx.Response(
            200,
            json={
                "llm_id": LLM_ID,
                "version": version,
                "general_prompt": self.versions[version][1],
                "model": "gpt-invented",
            },
        )

    def mock(self) -> "Retell":
        respx.get(f"{RETELL}/list-agent-versions/{self.agent_id}").mock(
            side_effect=self._list
        )
        respx.get(f"{RETELL}/get-agent/{self.agent_id}").mock(side_effect=self._agent)
        respx.get(f"{RETELL}/get-retell-llm/{LLM_ID}").mock(side_effect=self._llm)
        return self


def _setup(db: Session) -> tuple[User, Agent]:
    user = _person(db)
    return user, _agent(db, user, "Front desk")


def _write(
    client: TestClient, user: User, agent: Agent, rules: list[Any], **body: Any
) -> Any:
    return client.post(
        _url(user, agent), headers=_headers(user), json={"rules": rules, **body}
    )


def _read(client: TestClient, user: User, agent: Agent) -> Any:
    r = client.get(_url(user, agent), headers=_headers(user))
    assert r.status_code == 200, r.text
    return r.json()


def _specs(db: Session, agent: Agent) -> list[Spec]:
    return list(db.exec(select(Spec).where(Spec.agent_id == agent.id)).all())


@respx.mock
def test_a_draft_edited_under_the_same_number_is_specced_from_its_edited_text(
    client: TestClient, db: Session
) -> None:
    """The reported bug: version 6 was recorded at its first call, then edited on
    Retell under the same number, with no call since."""
    user, agent = _setup(db)
    _catalogue(db, agent, "6", prompt=f"{PROMPT} {OLD_ONLY}.")
    _call(db, agent, _booking(1, FULL), days_ago=1, version=6)
    Retell(agent, {6: (True, EDITED)}).mock()

    old = _write(
        client, user, agent, [RULES[0] | {"quote": OLD_ONLY, "text": "No holidays"}]
    )
    assert old.status_code == 422, old.text
    assert any(
        "not in the prompt of version 6" in s
        for s in old.json()["detail"]["next_steps"]
    )

    r = _write(client, user, agent, [RULES[0], NEW_QUOTE])
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert (data["spec"]["agent_version"], data["state"]) == ("6", "current")
    (spec,) = _specs(db, agent)
    # The spec records the text it was checked against, not the recorded copy.
    recorded = crud.agent_prompt(session=db, agent=agent, agent_version="6")
    assert recorded is not None and spec.prompt_fingerprint != recorded.fingerprint


@respx.mock
def test_a_spec_written_on_a_draft_is_current_until_calls_move_past_it(
    client: TestClient, db: Session
) -> None:
    user, agent = _setup(db)
    _call(db, agent, _booking(1, FULL), days_ago=2, version=6)
    Retell(agent, {6: (True, PROMPT), 7: (False, EDITED)}).mock()

    r = _write(client, user, agent, [RULES[0], NEW_QUOTE])
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert (data["spec"]["agent_version"], data["state"]) == ("7", "current")
    assert data["current_agent_version"] == "6"

    # Another live call on 6: the draft spec is never copied back onto it.
    _call(db, agent, _booking(1, FULL), days_ago=1, version=6)
    assert [s.agent_version for s in _specs(db, agent)] == ["7"]
    assert _read(client, user, agent)["data"]["state"] == "current"

    # Published as 7: still current. Then calls move on to 8: review.
    _call(db, agent, _booking(1, FULL), days_ago=0.5, version=7)
    assert _read(client, user, agent)["data"]["state"] == "current"
    _call(db, agent, _booking(1, FULL), days_ago=0, version=8)
    body = _read(client, user, agent)
    assert (body["data"]["state"], body["data"]["current_agent_version"]) == (
        "needs_review",
        "8",
    )


@respx.mock
def test_live_calls_are_judged_by_the_spec_for_their_own_version(
    client: TestClient, db: Session
) -> None:
    user, agent = _setup(db)
    _call(db, agent, _booking(1, FULL), days_ago=3, version=5)
    retell = Retell(agent, {5: (True, PROMPT)}).mock()
    assert _write(client, user, agent, [RULES[0]]).status_code == 200

    retell.versions |= {6: (True, PROMPT + " "), 7: (False, EDITED)}
    _call(db, agent, _booking(1, FULL), days_ago=2, version=6)
    assert _write(client, user, agent, [RULES[0], NEW_QUOTE]).status_code == 200

    covering = crud.spec_covering(session=db, agent_id=agent.id, agent_version="6")
    assert covering is not None
    # The spec at 5 was copied to 6 when calls moved there; the draft's (7) is not in
    # force for 6.
    assert covering.agent_version == "6"
    assert covering.written_for == "5"
    newest = crud.latest_spec(session=db, agent_id=agent.id)
    assert newest is not None and newest.agent_version == "7"


@respx.mock
def test_a_first_spec_on_a_draft_judges_no_live_call_until_it_is_published(
    client: TestClient, db: Session
) -> None:
    user, agent = _setup(db)
    _call(db, agent, _booking(1, FULL), days_ago=1, version=6)
    Retell(agent, {6: (True, PROMPT), 7: (False, EDITED)}).mock()
    assert _write(client, user, agent, [RULES[0], NEW_QUOTE]).status_code == 200

    assert crud.spec_covering(session=db, agent_id=agent.id, agent_version="6") is None


@respx.mock
def test_a_draft_identical_to_the_published_version_is_specced_as_published(
    client: TestClient, db: Session
) -> None:
    user, agent = _setup(db)
    _call(db, agent, _booking(1, FULL), days_ago=1, version=7)
    retell = Retell(agent, {7: (True, EDITED), 8: (False, EDITED)}).mock()

    r = _write(client, user, agent, [RULES[0], NEW_QUOTE])

    assert r.status_code == 200, r.text
    assert r.json()["data"]["spec"]["agent_version"] == "7"
    assert retell.reads == ["8", "7"]


@respx.mock
def test_a_named_version_is_read_and_an_unknown_one_refused(
    client: TestClient, db: Session
) -> None:
    user, agent = _setup(db)
    _call(db, agent, _booking(1, FULL), days_ago=1, version=6)
    retell = Retell(agent, {6: (True, PROMPT), 7: (False, EDITED)}).mock()

    unknown = _write(client, user, agent, [RULES[0]], agent_version="9")
    assert unknown.status_code == 422, unknown.text
    detail = unknown.json()["detail"]
    assert detail["error"] == "Retell holds no version 9 of the agent"
    assert "Its versions: 6, 7." in detail["next_steps"][0]
    assert _specs(db, agent) == []

    # The published version, though the draft is newer: the draft's quote is refused.
    assert (
        _write(client, user, agent, [NEW_QUOTE], agent_version="6").status_code == 422
    )
    r = _write(client, user, agent, [RULES[0]], agent_version="6")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["spec"]["agent_version"] == "6"
    assert retell.reads[-1] == "6"


@respx.mock
@pytest.mark.parametrize(
    ("inputs", "accepted"),
    [
        (["clinic_city"], True),  # only the draft names it
        (["customer_name"], True),  # only calls carry it
        (["booking_reference"], False),  # neither
    ],
)
def test_a_rule_may_name_an_input_calls_carried_or_the_prompt_names(
    client: TestClient, db: Session, inputs: list[str], accepted: bool
) -> None:
    user, agent = _setup(db)
    _call(db, agent, _booking(1, FULL), days_ago=1, version=6)
    Retell(agent, {6: (True, PROMPT), 7: (False, EDITED)}).mock()

    r = _write(client, user, agent, [RULES[0] | {"inputs": inputs}])

    if accepted:
        assert r.status_code == 200, r.text
    else:
        assert r.status_code == 422, r.text
        problems = " ".join(r.json()["detail"]["next_steps"])
        assert "nor its prompt (version 7 on Retell)" in problems
        assert "Known inputs: clinic_city, customer_name." in problems


@respx.mock
def test_get_spec_says_when_the_newest_draft_has_moved_on(
    client: TestClient, db: Session
) -> None:
    user, agent = _setup(db)
    _call(db, agent, _booking(1, FULL), days_ago=1, version=6)
    retell = Retell(agent, {6: (True, PROMPT)}).mock()
    assert _write(client, user, agent, [RULES[0]]).status_code == 200

    def behind(body: dict[str, Any]) -> list[str]:
        return [s for s in body["next_steps"] if s.startswith("For information")]

    assert behind(_read(client, user, agent)) == []

    # The operator goes on editing a new draft: information, never a task.
    retell.versions[7] = (False, EDITED)
    body = _read(client, user, agent)
    assert body["data"]["state"] == "current"
    (line,) = behind(body)
    assert "newest version on the platform, 7," in line
    assert "(version 6)" in line

    # Retell down: the line is left out, the answer still comes.
    retell.down = True
    assert behind(_read(client, user, agent)) == []


@respx.mock
def test_a_failed_read_never_falls_back_to_the_recorded_copy(
    client: TestClient, db: Session
) -> None:
    user, agent = _setup(db)
    _catalogue(db, agent, "6")
    _call(db, agent, _booking(1, FULL), days_ago=1, version=6)
    respx.get(f"{RETELL}/list-agent-versions/{agent.platform_agent_id}").mock(
        side_effect=httpx.ReadTimeout("slow")
    )

    r = _write(client, user, agent, RULES)

    assert r.status_code == 422, r.text
    assert r.json()["detail"]["error"] == (
        "Retell could not be read, so the agent's prompt is not known"
    )
    assert _specs(db, agent) == []
    prompts = db.exec(
        select(ComponentVersion).where(
            ComponentVersion.agent_id == agent.id, ComponentVersion.ref == LLM_ID
        )
    ).all()
    assert list(prompts) == []


@respx.mock
def test_a_spec_stored_with_an_older_fingerprint_is_not_behind(
    client: TestClient, db: Session
) -> None:
    """A spec stored before the prompt fingerprint left out the model (105.6) keeps
    its old fingerprint; its recorded prompt, taken under today's rules, settles it."""
    user, agent = _setup(db)
    Retell(agent, {6: (True, EDITED)}).mock()
    # The first write records version 6 in the catalogue, as Retell holds it.
    assert _write(client, user, agent, [RULES[0], NEW_QUOTE]).status_code == 200
    assert crud.agent_prompt(session=db, agent=agent, agent_version="6") is not None
    (spec,) = _specs(db, agent)
    spec.prompt_fingerprint = "0" * 64
    db.add(spec)
    db.commit()

    body = _read(client, user, agent)

    assert not [s for s in body["next_steps"] if s.startswith("For information")]
