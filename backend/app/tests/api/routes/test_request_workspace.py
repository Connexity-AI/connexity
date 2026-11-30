"""A web request runs in the workspace it names
(plans/2026-11-30-request-names-workspace.md)."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.api.deps import WORKSPACE_HEADER, get_current_company_id
from app.core.config import settings
from app.main import app
from app.models.ingest_token import IngestToken
from app.tests.utils.eval import create_agent_as
from app.tests.utils.user import create_random_user
from app.tests.utils.utils import random_email, random_lower_string

API = settings.API_V1_STR


def _uses_a_workspace(dependant: Dependant) -> bool:
    return any(
        d.call is get_current_company_id or _uses_a_workspace(d)
        for d in dependant.dependencies
    )


WORKSPACE_ROUTES = [
    (method, route.path)
    for route in app.routes
    if isinstance(route, APIRoute) and _uses_a_workspace(route.dependant)
    for method in sorted(route.methods)
]


@pytest.fixture(scope="module")
def web() -> Iterator[TestClient]:
    """A client that names no workspace unless the test does."""
    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def person(web: TestClient) -> tuple[dict[str, str], str, str, str]:
    """A person in two workspaces, one agent in each: their cookies, A, B and the
    agent of A. They opened A last."""
    email, password = random_email(), random_lower_string()
    body = {"email": email, "password": password}
    assert web.post(f"{API}/users/signup", json=body).status_code == 200
    login = web.post(
        f"{API}/login/access-token", data={"username": email, "password": password}
    )
    cookies = {settings.AUTH_COOKIE: login.json()["access_token"]}
    a = web.get(f"{API}/workspaces/", cookies=cookies).json()[0]["id"]
    made = web.post(f"{API}/workspaces/", json={"name": "Second"}, cookies=cookies)
    b = made.json()["id"]
    agent = create_agent_as(web, cookies, name="Agent of A", linked=True)
    return cookies, a, b, str(agent.id)


def _in(workspace: str) -> dict[str, str]:
    return {WORKSPACE_HEADER: workspace}


def _agents(web: TestClient, cookies: dict[str, str], workspace: str) -> list[str]:
    r = web.get(f"{API}/agents/list", cookies=cookies, headers=_in(workspace))
    assert r.status_code == 200, r.text
    return [agent["name"] for agent in r.json()["data"]]


def test_the_request_decides_whichever_workspace_was_opened_last(
    web: TestClient, person: tuple[dict[str, str], str, str, str]
) -> None:
    cookies, a, b, _ = person
    for opened in (a, b):
        r = web.post(f"{API}/workspaces/{opened}/open", cookies=cookies)
        assert r.status_code == 200
        assert _agents(web, cookies, a) == ["Agent of A"]
        assert _agents(web, cookies, b) == []


def test_an_item_of_another_workspace_is_not_found(
    web: TestClient, person: tuple[dict[str, str], str, str, str]
) -> None:
    cookies, a, b, agent = person
    path = f"{API}/agents/{agent}/page"
    assert web.get(path, cookies=cookies, headers=_in(a)).status_code == 200
    assert web.get(path, cookies=cookies, headers=_in(b)).status_code == 404


def test_a_write_lands_in_the_workspace_it_names(
    web: TestClient, db: Session, person: tuple[dict[str, str], str, str, str]
) -> None:
    cookies, a, b, _ = person
    web.post(f"{API}/workspaces/{b}/open", cookies=cookies)
    name = random_lower_string()[:20]

    r = web.post(
        f"{API}/ingest-tokens/", json={"name": name}, cookies=cookies, headers=_in(a)
    )

    assert r.status_code == 200, r.text
    row = db.exec(select(IngestToken).where(IngestToken.name == name)).one()
    assert str(row.company_id) == a


def test_a_workspace_the_person_cannot_reach_answers_as_one_that_does_not_exist(
    web: TestClient, db: Session, person: tuple[dict[str, str], str, str, str]
) -> None:
    cookies, *_ = person
    theirs = create_random_user(db).company_id

    answers = [
        web.get(f"{API}/agents/list", cookies=cookies, headers=_in(named))
        for named in (str(theirs), str(uuid.uuid4()), "not-an-id")
    ]

    assert [r.status_code for r in answers] == [404, 404, 404]
    assert {r.text for r in answers} == {answers[0].text}


def test_there_are_workspace_routes() -> None:
    assert len(WORKSPACE_ROUTES) > 20


@pytest.mark.parametrize(("method", "path"), WORKSPACE_ROUTES)
def test_every_workspace_route_refuses_a_request_that_names_none(
    web: TestClient,
    person: tuple[dict[str, str], str, str, str],
    method: str,
    path: str,
) -> None:
    cookies, *_ = person
    url = path
    for part in path.split("/"):
        if part.startswith("{"):
            url = url.replace(part, str(uuid.uuid4()))

    for headers in ({}, _in("")):
        r = web.request(method, url, cookies=cookies, headers=headers)
        assert r.status_code == 400, r.text
        assert (
            r.json()["detail"]
            == f"Name the workspace in the {WORKSPACE_HEADER} header."
        )
