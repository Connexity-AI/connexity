import secrets
from datetime import UTC, datetime, timedelta

from sqlmodel import Session

from app.core.config import settings
from app.models import OAuthAuthorizationCode, User


def create_authorization_code(
    *,
    session: Session,
    user: User,
    client_id: str,
    redirect_uri: str,
    scope: str,
    resource: str,
    code_challenge: str,
    code_challenge_method: str,
) -> str:
    """The code an approved assistant exchanges for its tokens, once."""
    code = secrets.token_urlsafe(48)
    session.add(
        OAuthAuthorizationCode(
            code=code,
            client_id=client_id,
            company_id=user.company_id,
            user_id=user.id,
            redirect_uri=redirect_uri,
            scope=scope,
            resource=resource,
            code_challenge=code_challenge,
            code_challenge_method=code_challenge_method,
            expires_at=datetime.now(UTC)
            + timedelta(minutes=settings.OAUTH_AUTH_CODE_EXPIRE_MINUTES),
        )
    )
    session.commit()
    return code
