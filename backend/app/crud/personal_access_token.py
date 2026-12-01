import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlmodel import Session, col, func, select, update

from app.core.security import hash_api_token as hash_token
from app.models.personal_access_token import (
    PERSONAL_ACCESS_TOKEN_PREFIX,
    PERSONAL_ACCESS_TOKEN_VISIBLE_CHARS,
    PersonalAccessToken,
)
from app.models.workspace_member import WorkspaceMember

# "Last used" is written at most this often, so a busy assistant does not write a row
# on every call.
LAST_USED_RESOLUTION = timedelta(minutes=1)


def create_personal_access_token(
    *, session: Session, user_id: uuid.UUID, name: str
) -> tuple[PersonalAccessToken, str]:
    """Create a token for the person and return it with its secret.

    Earlier tokens keep working: one may be installed on another machine and not used
    yet. The person revokes them in Account.
    """
    token = f"{PERSONAL_ACCESS_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    created = PersonalAccessToken(
        user_id=user_id,
        name=name,
        prefix=token[:PERSONAL_ACCESS_TOKEN_VISIBLE_CHARS],
        token_hash=hash_token(token),
    )
    session.add(created)
    session.commit()
    session.refresh(created)
    return created, token


def list_personal_access_tokens(
    *, session: Session, user_id: uuid.UUID
) -> list[PersonalAccessToken]:
    """The person's tokens that still work, newest first."""
    return list(
        session.exec(
            select(PersonalAccessToken)
            .where(
                PersonalAccessToken.user_id == user_id,
                col(PersonalAccessToken.revoked_at).is_(None),
            )
            .order_by(col(PersonalAccessToken.created_at).desc())
        ).all()
    )


def is_token_name_taken(*, session: Session, user_id: uuid.UUID, name: str) -> bool:
    """Whether a token of the person's that still works has this name, in any case."""
    tokens = list_personal_access_tokens(session=session, user_id=user_id)
    return name.casefold() in {token.name.casefold() for token in tokens}


def next_token_name(*, session: Session, user_id: uuid.UUID, name: str) -> str:
    """The name, or the first free "name 2", "name 3"."""
    tokens = list_personal_access_tokens(session=session, user_id=user_id)
    taken = {token.name.casefold() for token in tokens}
    free = name
    number = 1
    while free.casefold() in taken:
        number += 1
        free = f"{name} {number}"
    return free


def get_personal_access_token(
    *, session: Session, token_id: uuid.UUID, user_id: uuid.UUID
) -> PersonalAccessToken | None:
    """The person's own token that still works; anyone else's is not found."""
    row = session.get(PersonalAccessToken, token_id)
    if row is None or row.user_id != user_id or row.revoked_at is not None:
        return None
    return row


def revoke_personal_access_token(
    *, session: Session, token: PersonalAccessToken
) -> PersonalAccessToken:
    if token.revoked_at is None:
        token.revoked_at = datetime.now(UTC)
        session.add(token)
        session.commit()
        session.refresh(token)
    return token


def use_personal_access_token(
    *, session: Session, token: str
) -> PersonalAccessToken | None:
    """The token's row if it still works, recording that it was used."""
    row = session.exec(
        select(PersonalAccessToken).where(
            PersonalAccessToken.token_hash == hash_token(token)
        )
    ).first()
    if row is None or row.revoked_at is not None:
        return None
    now = datetime.now(UTC)
    last = row.last_used_at
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=UTC)
    if row.first_used_at is None or last is None or now - last >= LAST_USED_RESOLUTION:
        # The database keeps the first one, so two first calls at once agree.
        session.execute(
            update(PersonalAccessToken)
            .where(col(PersonalAccessToken.id) == row.id)
            .values(
                first_used_at=func.coalesce(
                    col(PersonalAccessToken.first_used_at), last or now
                ),
                last_used_at=now,
            )
        )
        session.commit()
        session.refresh(row)
    return row


def assistants_by_token(
    *, session: Session, company_id: uuid.UUID
) -> list[tuple[datetime, str, uuid.UUID]]:
    """Tokens of the workspace's members that an assistant has used and still work.

    Each as (first used, name, the person); a token counts as connected from its first
    use until it is revoked.
    """
    members = select(WorkspaceMember.user_id).where(
        WorkspaceMember.company_id == company_id
    )
    rows = session.exec(
        select(PersonalAccessToken).where(
            col(PersonalAccessToken.user_id).in_(members),
            col(PersonalAccessToken.revoked_at).is_(None),
            col(PersonalAccessToken.last_used_at).is_not(None),
        )
    ).all()
    found: list[tuple[datetime, str, uuid.UUID]] = []
    for row in rows:
        first = row.first_used_at or row.created_at
        if first.tzinfo is None:
            first = first.replace(tzinfo=UTC)
        found.append((first, row.name, row.user_id))
    return found
