"""Personal access tokens: created on the web, used by an assistant over MCP."""

import importlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session

from app import crud
from app.core import security
from app.core.config import settings
from app.core.db import engine
from app.models import User, UserCreate
from app.models.personal_access_token import PersonalAccessToken
from app.tests.utils.utils import random_email, random_lower_string

API = settings.API_V1_STR
MCP_URL = "https://mcp.example.com/mcp"
ISSUER = "https://backend.example.com"


@pytest.fixture(autouse=True)
def _mcp_address(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "OAUTH_DEFAULT_RESOURCE_URL", MCP_URL)
    monkeypatch.setattr(settings, "OAUTH_ISSUER_URL", ISSUER)


def _person(db: Session) -> User:
    return crud.create_user(
        session=db,
        user_create=UserCreate(email=random_email(), password=random_lower_string()),
    )


def _web(user: User) -> dict[str, str]:
    token, _ = security.create_session_token(
        user_id=user.id,
        company_id=user.company_id,
        session_version=user.session_version,
    )
    return {settings.AUTH_COOKIE: token}


def _create(client: TestClient, user: User) -> dict:
    r = client.post(f"{API}/personal-access-tokens", cookies=_web(user))
    assert r.status_code == 201, r.text
    return r.json()


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _workspaces(client: TestClient, token: str):
    return client.get(f"{API}/mcp/workspaces", headers=_bearer(token))


def _listed(client: TestClient, user: User) -> list[dict]:
    r = client.get(f"{API}/personal-access-tokens", cookies=_web(user))
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _assistant_step(client: TestClient, user: User) -> tuple[str, str]:
    body = client.get(f"{API}/readiness", cookies=_web(user)).json()
    step = body["steps"][0]
    return step["state"], step["detail"]


# ── Creating, listing, revoking on the web ──


def test_creating_answers_the_token_once_inside_the_setup_prompt(
    client: TestClient, db: Session
) -> None:
    user = _person(db)

    body = _create(client, user)

    token = body["token"]
    assert token.startswith("cxp_")
    assert len(token) > 40
    assert body["name"] == "Claude Code"
    assert token.startswith(body["prefix"])
    assert body["last_used_at"] is None
    prompt = body["setup_prompt"]
    assert (
        f"claude mcp add --transport http --scope user connexity {MCP_URL} "
        f'--header "Authorization: Bearer {token}"'
    ) in prompt
    assert "do not repeat the token" in prompt

    listed = _listed(client, user)
    assert [t["id"] for t in listed] == [body["id"]]
    assert "token" not in listed[0]
    assert token not in str(listed)

    stored = db.get(PersonalAccessToken, uuid.UUID(body["id"]))
    assert stored is not None
    assert token not in (stored.token_hash, stored.prefix)


def test_creating_again_keeps_earlier_tokens_working(
    client: TestClient, db: Session
) -> None:
    """One token may be installed on another machine and not used yet."""
    user = _person(db)
    first = _create(client, user)

    second = _create(client, user)

    assert {t["id"] for t in _listed(client, user)} == {first["id"], second["id"]}
    assert _workspaces(client, first["token"]).status_code == 200
    assert _workspaces(client, second["token"]).status_code == 200


def _named(client: TestClient, user: User, name: str):
    return client.post(
        f"{API}/personal-access-tokens", json={"name": name}, cookies=_web(user)
    )


def test_a_token_takes_the_name_it_is_given(client: TestClient, db: Session) -> None:
    user = _person(db)

    r = _named(client, user, "  Claude Code, work laptop ")

    assert r.status_code == 201, r.text
    assert r.json()["name"] == "Claude Code, work laptop"
    assert [t["name"] for t in _listed(client, user)] == ["Claude Code, work laptop"]


def test_tokens_without_a_name_are_numbered(client: TestClient, db: Session) -> None:
    user = _person(db)

    first, second = _create(client, user), _create(client, user)
    assert [first["name"], second["name"]] == ["Claude Code", "Claude Code 2"]

    page = client.get(f"{API}/personal-access-tokens", cookies=_web(user)).json()
    assert page["suggested_name"] == "Claude Code 3"
    assert page["can_create"] is True

    # A revoked token's name is free again.
    client.delete(f"{API}/personal-access-tokens/{first['id']}", cookies=_web(user))
    assert _create(client, user)["name"] == "Claude Code"


def test_a_name_in_use_is_refused_in_any_case(client: TestClient, db: Session) -> None:
    user, other = _person(db), _person(db)
    assert _named(client, user, "Work laptop").status_code == 201

    taken = _named(client, user, "work LAPTOP")

    assert taken.status_code == 409
    assert taken.json()["detail"] == "You already have a token with this name."
    assert len(_listed(client, user)) == 1
    # Another person's tokens have names of their own.
    assert _named(client, other, "Work laptop").status_code == 201


def test_a_name_has_1_to_60_characters(client: TestClient, db: Session) -> None:
    user = _person(db)

    for name in ("", "   ", "x" * 61):
        assert _named(client, user, name).status_code == 422
    assert _named(client, user, "x" * 60).status_code == 201


def test_the_setup_prompt_replaces_an_entry_that_exists(
    client: TestClient, db: Session
) -> None:
    prompt = _create(client, _person(db))["setup_prompt"]

    assert "already exists" in prompt
    assert "claude mcp remove --scope user connexity" in prompt


def test_a_tokens_name_is_the_assistant_people_see(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    token = _named(client, user, "Work laptop").json()["token"]
    assert _workspaces(client, token).status_code == 200

    assert _assistant_step(client, user)[1].startswith("Work laptop")


def test_tokens_need_a_signed_in_person(client: TestClient) -> None:
    assert client.post(f"{API}/personal-access-tokens").status_code == 401
    assert client.get(f"{API}/personal-access-tokens").status_code == 401


def test_without_an_mcp_address_no_token_is_created(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "OAUTH_DEFAULT_RESOURCE_URL", None)
    monkeypatch.setattr(settings, "MCP_OAUTH_AUDIENCE", None)
    user = _person(db)

    r = client.post(f"{API}/personal-access-tokens", cookies=_web(user))

    assert r.status_code == 409
    assert crud.list_personal_access_tokens(session=db, user_id=user.id) == []
    page = client.get(f"{API}/personal-access-tokens", cookies=_web(user)).json()
    assert page["can_create"] is False


def test_revoking_cuts_the_assistant_off(client: TestClient, db: Session) -> None:
    user = _person(db)
    created = _create(client, user)
    assert _workspaces(client, created["token"]).status_code == 200

    r = client.delete(
        f"{API}/personal-access-tokens/{created['id']}", cookies=_web(user)
    )

    assert r.status_code == 204
    assert _workspaces(client, created["token"]).status_code == 401
    assert _listed(client, user) == []
    again = client.delete(
        f"{API}/personal-access-tokens/{created['id']}", cookies=_web(user)
    )
    assert again.status_code == 404


def test_another_persons_token_cannot_be_revoked(
    client: TestClient, db: Session
) -> None:
    owner = _person(db)
    other = _person(db)
    created = _create(client, owner)

    r = client.delete(
        f"{API}/personal-access-tokens/{created['id']}", cookies=_web(other)
    )

    assert r.status_code == 404
    assert _workspaces(client, created["token"]).status_code == 200
    assert _listed(client, other) == []


# ── Using a token over MCP ──


def test_a_token_reaches_exactly_the_persons_workspaces(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    other = _person(db)
    token = _create(client, user)["token"]

    r = _workspaces(client, token)

    assert r.status_code == 200, r.text
    assert [w["id"] for w in r.json()["data"]] == [str(user.company_id)]
    elsewhere = client.get(
        f"{API}/mcp/workspaces/{other.company_id}/readiness", headers=_bearer(token)
    )
    assert elsewhere.status_code == 404


def test_using_a_token_records_when(client: TestClient, db: Session) -> None:
    user = _person(db)
    created = _create(client, user)

    _workspaces(client, created["token"])

    [listed] = _listed(client, user)
    assert listed["last_used_at"] is not None


def _row(db: Session, token_id: str) -> PersonalAccessToken:
    db.expire_all()
    row = db.get(PersonalAccessToken, uuid.UUID(token_id))
    assert row is not None
    return row


def test_the_first_use_is_recorded_once(client: TestClient, db: Session) -> None:
    user = _person(db)
    created = _create(client, user)
    row = _row(db, created["id"])
    assert (row.first_used_at, row.last_used_at) == (None, None)

    _workspaces(client, created["token"])
    row = _row(db, created["id"])
    first = row.first_used_at
    assert first is not None and first == row.last_used_at

    # A later call moves the last use only.
    row.last_used_at = first - timedelta(minutes=5)
    db.add(row)
    db.commit()
    _workspaces(client, created["token"])
    row = _row(db, created["id"])
    assert row.first_used_at == first
    assert row.last_used_at is not None and row.last_used_at >= first
    assert "first_used_at" not in _listed(client, user)[0]


def test_two_first_calls_at_once_keep_one_first_use(
    client: TestClient, db: Session
) -> None:
    created = _create(client, _person(db))
    with Session(engine) as one, Session(engine) as two:
        # Both read the token before either has written.
        for session in (one, two):
            assert session.get(PersonalAccessToken, uuid.UUID(created["id"]))
        crud.use_personal_access_token(session=one, token=created["token"])
        first = _row(db, created["id"]).first_used_at
        crud.use_personal_access_token(session=two, token=created["token"])

    assert first is not None
    assert _row(db, created["id"]).first_used_at == first


def test_a_token_used_while_the_change_was_deploying(
    client: TestClient, db: Session
) -> None:
    """Used by the version before, which records no first use."""
    created = _create(client, _person(db))
    row = _row(db, created["id"])
    before = datetime.now(UTC) - timedelta(seconds=20)
    row.last_used_at = before
    db.add(row)
    db.commit()

    _workspaces(client, created["token"])

    assert _row(db, created["id"]).first_used_at == before


def test_a_refused_token_records_nothing(client: TestClient, db: Session) -> None:
    user = _person(db)
    created = _create(client, user)
    client.delete(f"{API}/personal-access-tokens/{created['id']}", cookies=_web(user))

    assert _workspaces(client, created["token"]).status_code == 401
    assert _row(db, created["id"]).first_used_at is None


def test_connected_is_when_the_token_was_first_used(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    later, sooner = _create(client, user), _create(client, user)
    for made, days in ((later, 3), (sooner, 2)):
        row = _row(db, made["id"])
        row.created_at = datetime.now(UTC) - timedelta(days=days)
        db.add(row)
        db.commit()

    # The token made last is the one used first.
    _workspaces(client, sooner["token"])
    _workspaces(client, later["token"])

    assistants = crud.assistants_by_token(session=db, company_id=user.company_id)
    assert [name for _, name, _ in sorted(assistants)] == [
        sooner["name"],
        later["name"],
    ]
    done = client.get(f"{API}/work", cookies=_web(user)).json()["done"]
    at = next(d["at"] for d in done if d["title"] == "Assistant connected")
    assert datetime.now(UTC) - datetime.fromisoformat(at) < timedelta(minutes=1)


def test_tokens_used_before_take_their_creation_time(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    used, unused = _create(client, user), _create(client, user)
    _workspaces(client, used["token"])
    made = _row(db, used["id"]).created_at
    # End the session's transaction, or its lock on the table blocks the ALTER below.
    db.commit()
    migration = importlib.import_module("app.alembic.versions.0063_token_first_used")

    with engine.connect() as conn:
        tx = conn.begin()
        try:
            # As before the migration: no column yet.
            conn.execute(
                text("ALTER TABLE personal_access_token DROP COLUMN first_used_at")
            )
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
            first = dict(
                conn.execute(  # type: ignore[arg-type]
                    text(
                        "SELECT id, first_used_at FROM personal_access_token "
                        "WHERE user_id = :user"
                    ),
                    {"user": user.id},
                ).all()
            )
        finally:
            tx.rollback()

    assert first == {uuid.UUID(used["id"]): made, uuid.UUID(unused["id"]): None}


@pytest.mark.parametrize(
    "token",
    ["cxp_" + "x" * 43, "cxp_", "not-a-token"],
    ids=["made-up", "prefix-only", "garbage"],
)
def test_an_unknown_token_is_refused(client: TestClient, token: str) -> None:
    assert _workspaces(client, token).status_code == 401


def test_a_deactivated_persons_token_is_refused(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    token = _create(client, user)["token"]
    user.is_active = False
    db.add(user)
    db.commit()

    assert _workspaces(client, token).status_code == 401


def test_the_web_session_token_is_not_an_mcp_token(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    session_token = _web(user)[settings.AUTH_COOKIE]

    assert _workspaces(client, session_token).status_code == 401


def test_last_used_is_written_at_most_once_a_minute(db: Session) -> None:
    user = _person(db)
    row, token = crud.create_personal_access_token(
        session=db, user_id=user.id, name="Claude Code"
    )
    crud.use_personal_access_token(session=db, token=token)
    first = row.last_used_at
    assert first is not None

    crud.use_personal_access_token(session=db, token=token)
    assert row.last_used_at == first

    row.last_used_at = datetime.now(UTC) - timedelta(minutes=2)
    db.add(row)
    db.commit()
    crud.use_personal_access_token(session=db, token=token)
    assert row.last_used_at is not None
    assert row.last_used_at > first


# ── Readiness step 1 ──


def test_step_one_ticks_on_the_first_use_and_unticks_on_revoke(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    created = _create(client, user)
    assert _assistant_step(client, user)[0] == "not_started"

    _workspaces(client, created["token"])

    assert _assistant_step(client, user) == ("done", "Claude Code")
    client.delete(f"{API}/personal-access-tokens/{created['id']}", cookies=_web(user))
    assert _assistant_step(client, user)[0] == "not_started"


def test_a_token_ticks_step_one_in_every_workspace_of_the_person_only(
    client: TestClient, db: Session
) -> None:
    user = _person(db)
    other = _person(db)
    token = _create(client, user)["token"]
    second = client.post(
        f"{API}/mcp/workspaces", headers=_bearer(token), json={"name": "Second"}
    )
    assert second.status_code in (200, 201), second.text
    second_id = second.json()["data"]["id"]

    readiness = client.get(
        f"{API}/mcp/workspaces/{second_id}/readiness", headers=_bearer(token)
    )

    assert readiness.json()["data"]["steps"][0]["state"] == "done"
    assert _assistant_step(client, user)[0] == "done"
    assert _assistant_step(client, other)[0] == "not_started"
