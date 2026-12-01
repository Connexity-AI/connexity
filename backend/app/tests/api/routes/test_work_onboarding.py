"""Work shows the step the assistant is on during onboarding
(plans/2026-12-01-work-shows-onboarding.md). Every Retell answer here is invented."""

import importlib
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import crud
from app.core import security
from app.core.config import settings
from app.models import Agent, Company, OAuthClient, User
from app.models.assistant_task import AssistantTask
from app.models.enums import AssistantTaskState, TaskKind
from app.services.spec import write_agent_spec
from app.services.work import work_list
from app.services.work_follow import follow_onboarding
from app.tests.api.routes.test_issue_page import _call as _checked_call
from app.tests.api.routes.test_mcp_scan_calls import (  # noqa: F401
    LIST_AGENTS,
    RetellAccount,
    _add,
    _call,
    _connect,
    _person,
    _scan,
    _scan_to_the_end,
    _settings,  # the autouse fixture that sets an encryption key and one page per step
)
from app.tests.api.routes.test_next_task import (
    FULL,
    MISSING,
    _agent,
    _booking,
    _unchecked,
)
from app.tests.api.routes.test_spec_api import _catalogue
from app.tests.services.test_clarifications import RULES

API = settings.API_V1_STR
pytestmark = pytest.mark.provider_versions


def _headers(user: User, client_id: str = "claude-code") -> dict[str, str]:
    token, _ = security.create_oauth_access_token(
        subject=user.id,
        audience="https://mcp.example.com/mcp",
        issuer="https://backend.example.com",
        client_id=client_id,
        scope="mcp:access",
        expires_delta=timedelta(minutes=60),
    )
    return {"Authorization": f"Bearer {token}"}


def _client(db: Session, name: str) -> str:
    row = OAuthClient(
        client_id=f"client-{name}-{datetime.now(UTC).timestamp()}",
        client_name=name,
        redirect_uris=["http://localhost/callback"],
        grant_types=["authorization_code"],
        response_types=["code"],
        token_endpoint_auth_method="none",
        raw_metadata={},
    )
    db.add(row)
    db.commit()
    return row.client_id


def _web(user: User) -> dict[str, str]:
    token, _ = security.create_session_token(
        user_id=user.id,
        company_id=user.company_id,
        session_version=user.session_version,
    )
    return {settings.AUTH_COOKIE: token}


def _work(client: TestClient, user: User) -> dict[str, Any]:
    r = client.get(f"{API}/work", cookies=_web(user))
    assert r.status_code == 200, r.text
    return r.json()


def _held(client: TestClient, user: User) -> list[tuple[str, str]]:
    """What is in progress: each key, and its holder's session."""
    return [
        (task["key"], task["holder"]["session"])
        for task in _work(client, user)["in_progress"]
        if task["holder"]
    ]


def _next(
    client: TestClient, user: User, session: str = "Onboarding", **kwargs: Any
) -> dict[str, Any] | None:
    r = client.get(
        f"{API}/mcp/workspaces/{user.company_id}/next-task",
        headers=kwargs.get("headers") or _headers(user),
        params={"session": session},
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]["task"]


def _row(page: dict[str, Any], key: str) -> dict[str, Any]:
    return next(t for t in page["in_progress"] + page["to_do"] if t["key"] == key)


# ── Following ──


@respx.mock
def test_the_row_follows_an_assistant_that_never_asks_again(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    account = RetellAccount([_call(f"call_{i}", 10 - i) for i in range(5)])
    account.mock()
    respx.get(url__regex=r"https://api.retellai.com/.*list-agents.*").mock(
        return_value=httpx.Response(200, json={"items": []})
    )
    respx.post(LIST_AGENTS).mock(
        return_value=httpx.Response(
            200,
            json={"items": [{"agent_id": "agent_scan", "agent_name": "Front desk"}]},
        )
    )
    base = f"{API}/mcp/workspaces/{user.company_id}"

    task = _next(client, user)
    assert task is not None and task["key"] == "onboarding:voice_platform"

    _connect(db, user)  # what `connect_voice_platform` stores
    # Connected another way, the step is done and nothing says who goes on.
    assert _held(client, user) == []
    added = client.post(
        f"{base}/agents",
        headers=_headers(user),
        json={"agents": [{"platform_agent_id": "agent_scan"}]},
    )
    assert added.status_code == 200, added.text
    assert _held(client, user) == [("onboarding:first_scan", "Onboarding")]

    _scan(client, user)
    _scan(client, user)
    page = _work(client, user)
    scan = _row(page, "onboarding:first_scan")
    assert scan["line"] == "Onboarding · 2 of 5 calls · 0 of 1 agent done"
    assert scan["scan"] | {"issues": 0, "critical": 0} == {
        "stored": 2,
        "total": 5,
        "agents_done": 0,
        "agents": 1,
        "issues": 0,
        "critical": 0,
    }
    assert [t["key"] for t in page["to_do"]] == [
        "onboarding:assistant",
        "onboarding:specs",
        "onboarding:answers",
    ]
    assert [r["key"] for r in _row(page, "onboarding:specs")["blocked_by"]] == [
        "onboarding:first_scan"
    ]

    _scan_to_the_end(client, user)
    page = _work(client, user)
    assert _held(client, user) == []
    done = {d["title"]: d["link"] for d in page["done"]}
    scanned = next(t for t in done if t.startswith("Scan recent calls · 5 calls, "))
    assert scanned.endswith("found")
    assert done[scanned] == {"kind": "issues", "id": None}
    assert "First scan done" not in done
    # The questions step is taken only by asking: it decides when onboarding ends.
    assert not db.exec(
        select(AssistantTask).where(
            AssistantTask.company_id == user.company_id,
            AssistantTask.task_key == "onboarding:answers",
        )
    ).all()


@respx.mock
def test_connecting_the_platform_moves_on_to_adding_agents(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    respx.post(LIST_AGENTS).mock(return_value=httpx.Response(200, json={"items": []}))
    respx.get(url__regex=r"https://api\.retellai\.com/.*").mock(
        return_value=httpx.Response(200, json=[])
    )
    _next(client, user)

    r = client.post(
        f"{API}/mcp/workspaces/{user.company_id}/connections",
        headers=_headers(user),
        json={"platform": "retell", "api_key": "key_invented_connect"},
    )

    assert r.status_code == 200, r.text
    assert _held(client, user) == [("onboarding:sync", "Onboarding")]
    assert any("get_next_task" in step for step in r.json()["next_steps"])
    done = {d["title"]: d["by"] for d in _work(client, user)["done"]}
    assert done["Connect your voice platform"].endswith("· Onboarding")


def test_asking_gets_the_step_connexity_put_in_progress(
    client: TestClient, db: Session
) -> None:
    """Another task is free too: the step is not skipped as one just handed back."""
    user = _person(db)
    # No issue on it, which would put its spec on top.
    desk = _agent(db, user, "Front desk")
    _catalogue(db, desk, "7")
    _unchecked(db, desk)
    _finish(db, user, desk)
    later = _agent(db, user, "Night line")
    _catalogue(db, later, "7")
    follow_onboarding(
        session=db,
        company_id=user.company_id,
        person=user,
        assistant_name=None,
        scanning=True,
    )
    assert _held(client, user) == [("onboarding:first_scan", "")]
    tasks = work_list(session=db, company_id=user.company_id, assistant_asking=True)
    assert any(t.key == f"spec:{desk.id}" and not t.blocked_by for t in tasks)

    first = _next(client, user)
    second = _next(client, user)

    assert first is not None and first["key"] == "onboarding:first_scan"
    # Handed out, then asked past: the next one, as for any task.
    assert second is not None and second["key"] == f"spec:{desk.id}"


@respx.mock
def test_a_scan_nobody_holds_is_its_callers(client: TestClient, db: Session) -> None:
    user = _person(db)
    _add(db, user, _connect(db, user))
    RetellAccount([_call(f"call_{i}", 10 - i) for i in range(5)]).mock()

    _scan(client, user)

    assert _held(client, user) == [("onboarding:first_scan", "")]
    # The same assistant's session, whatever it is called, has that step.
    task = _next(client, user)
    assert task is not None and task["key"] == "onboarding:first_scan"
    assert _held(client, user) == [("onboarding:first_scan", "Onboarding")]


@respx.mock
def test_a_scan_another_session_holds_stays_its_own(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    _add(db, user, _connect(db, user))
    RetellAccount([_call(f"call_{i}", 10 - i) for i in range(5)]).mock()
    other = _headers(user, _client(db, "ChatGPT"))
    task = _next(client, user, "Setup", headers=other)
    assert task is not None and task["key"] == "onboarding:first_scan"

    _scan(client, user)

    held = [t for t in _work(client, user)["in_progress"] if t["holder"]]
    assert [(t["holder"]["assistant"], t["holder"]["session"]) for t in held] == [
        ("ChatGPT", "Setup")
    ]


@respx.mock
def test_scanning_is_activity(client: TestClient, db: Session) -> None:
    user = _person(db)
    _add(db, user, _connect(db, user))
    RetellAccount([_call(f"call_{i}", 10 - i) for i in range(9)]).mock()
    _scan(client, user)
    row = db.exec(
        select(AssistantTask).where(AssistantTask.company_id == user.company_id)
    ).one()
    row.taken_at = row.last_seen_at = datetime.now(UTC) - timedelta(minutes=45)
    db.add(row)
    db.commit()
    page = _work(client, user)
    assert _row(page, "onboarding:first_scan")["holder"]["quiet_since"] is not None

    _scan(client, user)

    page = _work(client, user)
    assert _row(page, "onboarding:first_scan")["holder"]["quiet_since"] is None


# ── What the scan finds ──


def _desk(db: Session, user: User, *, scanned: bool) -> Agent:
    """A linked agent with a critical issue on its calls."""
    agent = _agent(db, user, "Front desk")
    _catalogue(db, agent, "7")
    _checked_call(db, agent, _booking(1, MISSING), days_ago=2)
    _checked_call(db, agent, _booking(1, FULL), days_ago=1)
    if not scanned:
        # An agent whose traces are sent in: no voice platform, no scan.
        agent.integration_id = None
        agent.platform_agent_id = None
        db.add(agent)
        db.commit()
    return agent


def _fixes(db: Session, user: User) -> list[str]:
    tasks = work_list(session=db, company_id=user.company_id)
    return [t.key for t in tasks if t.kind is TaskKind.ISSUE_FIX]


def _finish(db: Session, user: User, agent: Agent) -> None:
    agent.scan_done_at = datetime.now(UTC)
    company = db.get(Company, user.company_id)
    assert company is not None
    company.first_scan_done_at = datetime.now(UTC)
    db.add(agent)
    db.add(company)
    db.commit()


def test_issues_wait_for_the_first_scan(client: TestClient, db: Session) -> None:
    user = _person(db)
    agent = _desk(db, user, scanned=True)

    page = _work(client, user)
    assert {t["kind"] for t in page["to_do"]} == {"onboarding"}
    found = _row(page, "onboarding:first_scan")["scan"]
    assert found["issues"] >= 1 and 1 <= found["critical"] <= found["issues"]
    assert found["total"] is None  # not counted yet
    assert _row(page, "onboarding:specs")["scan"] is None
    # The Issues page has them all along.
    listed = client.get(
        f"{API}/issues", cookies=_web(user), params={"period": "30d"}
    ).json()
    assert listed["total"] == found["issues"]
    # Never handed out in the middle of the scan.
    task = _next(client, user)
    assert task is not None and task["key"] == "onboarding:first_scan"
    assert any("found so far" in fact for fact in task["facts"])

    _finish(db, user, agent)

    fixes = _fixes(db, user)
    assert len(fixes) == found["issues"]


def test_issues_on_agents_with_no_scan_are_tasks_all_along(db: Session) -> None:
    user = _person(db)
    _desk(db, user, scanned=False)

    assert _fixes(db, user)


def test_an_issue_held_when_the_scan_starts_stays_held(db: Session) -> None:
    user = _person(db)
    agent = _desk(db, user, scanned=True)
    _finish(db, user, agent)
    key = _fixes(db, user)[0]
    db.add(
        AssistantTask(
            company_id=user.company_id,
            task_key=key,
            kind=TaskKind.ISSUE_FIX,
            title="The fix",
            taken_by=user.id,
            taken_by_email=user.email,
            assistant_name="Claude Code",
        )
    )
    company = db.get(Company, user.company_id)
    assert company is not None
    company.first_scan_done_at = None
    db.add(company)
    db.commit()

    assert _fixes(db, user) == [key]


def test_an_agent_added_later_holds_back_only_its_own_work(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    agent = _desk(db, user, scanned=True)
    _finish(db, user, agent)
    write_agent_spec(
        session=db, agent=agent, drafts=RULES, author=user, assistant_name="Claude"
    )
    fixes = _fixes(db, user)
    unspecified = _agent(db, user, "Back office")
    _catalogue(db, unspecified, "7")
    _unchecked(db, unspecified)
    unspecified.scan_done_at = datetime.now(UTC)
    db.add(unspecified)
    later = _agent(db, user, "Night line")
    _catalogue(db, later, "7")
    _unchecked(db, later)
    _checked_call(db, later, _booking(1, MISSING), days_ago=1)
    db.commit()

    tasks = {t.key: t for t in work_list(session=db, company_id=user.company_id)}

    assert fixes and set(fixes) <= set(tasks)
    scan = _row(_work(client, user), "onboarding:first_scan")
    assert scan["line"].startswith("Setup · Night line")
    assert (scan["agent_name"], scan["scan"]["agents"]) == ("Night line", 1)
    specs = {k: t.blocked_by for k, t in tasks.items() if k.startswith("spec:")}
    assert "onboarding:first_scan" in specs[f"spec:{later.id}"]
    assert "onboarding:first_scan" not in specs[f"spec:{unspecified.id}"]
    # What its scan finds is counted there too, and only that.
    assert scan["scan"]["issues"] >= 1
    its = [t for t in tasks.values() if t.agent_id == later.id]
    assert {t.kind for t in its} <= {TaskKind.SPEC, TaskKind.ONBOARDING}


# ── The assistant's name ──


def test_the_chip_shows_the_product_name(client: TestClient, db: Session) -> None:
    user = _person(db)
    headers = _headers(user, _client(db, "Claude Code (connexity)"))

    _next(client, user, headers=headers)

    held = next(t for t in _work(client, user)["in_progress"] if t["holder"])
    assert held["holder"]["assistant"] == "Claude Code"


def test_a_tokens_name_is_never_shortened(client: TestClient, db: Session) -> None:
    user = _person(db)
    _, token = crud.create_personal_access_token(
        session=db, user_id=user.id, name="Claude Code (laptop)"
    )

    _next(client, user, headers={"Authorization": f"Bearer {token}"})

    held = next(t for t in _work(client, user)["in_progress"] if t["holder"])
    assert held["holder"]["assistant"] == "Claude Code (laptop)"


def test_a_task_held_before_the_change_is_still_its_holders(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    headers = _headers(user, _client(db, "Claude Code (connexity)"))
    crud.create_personal_access_token(session=db, user_id=user.id, name="Desk (token)")
    for key, name, state in (
        ("onboarding:voice_platform", "Claude Code (connexity)", "in_progress"),
        ("spec:held", "Desk (token)", "in_progress"),
        ("spec:old", "Claude Code (connexity)", "done"),
    ):
        db.add(
            AssistantTask(
                company_id=user.company_id,
                task_key=key,
                kind=TaskKind.ONBOARDING,
                title=key,
                taken_by=user.id,
                taken_by_email=user.email,
                assistant_name=name,
                session_name="Onboarding",
                state=AssistantTaskState(state),
            )
        )
    db.commit()
    migration = importlib.import_module("app.alembic.versions.0062_product_names")

    with Operations.context(MigrationContext.configure(db.connection())):
        migration.upgrade()
    db.commit()
    db.expire_all()

    names = dict(
        db.exec(
            select(AssistantTask.task_key, AssistantTask.assistant_name).where(
                AssistantTask.company_id == user.company_id
            )
        ).all()
    )
    assert names == {
        "onboarding:voice_platform": "Claude Code",
        "spec:held": "Desk (token)",
        "spec:old": "Claude Code (connexity)",
    }
    # Asking again, the assistant is the one that holds it.
    task = _next(client, user, headers=headers)
    assert task is not None and task["key"] == "onboarding:voice_platform"
