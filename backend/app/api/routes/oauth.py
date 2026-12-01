import base64
import hashlib
import logging
import secrets
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse

from app.api.deps import SessionDep
from app.api.routes.assistant_connection import checked
from app.core import oauth_redirects, security
from app.core.config import settings
from app.models import (
    OAuthAuthorizationCode,
    OAuthClient,
    OAuthClientRegistrationRequest,
    OAuthClientRegistrationResponse,
    OAuthRefreshToken,
)
from app.services import assistant_connection
from app.services.assistant_connection import SUPPORTED_SCOPE, ConnectionRequest

router = APIRouter(tags=["oauth"])
logger = logging.getLogger(__name__)

SUPPORTED_GRANT_TYPES = {"authorization_code", "refresh_token"}
SUPPORTED_RESPONSE_TYPES = {"code"}
REFRESH_TOKEN_EXPIRE_DAYS = 30
SUPPORTED_REDIRECT_URIS = {
    "https://claude.ai/api/mcp/auth_callback",
    "https://claude.com/api/mcp/auth_callback",
}


def _issuer() -> str:
    return settings.oauth_issuer_url


def _metadata() -> dict[str, object]:
    issuer = _issuer()
    return {
        "issuer": issuer,
        "authorization_endpoint": f"{issuer}/oauth/authorize",
        "token_endpoint": f"{issuer}/oauth/token",
        "registration_endpoint": f"{issuer}/oauth/register",
        "jwks_uri": f"{issuer}/.well-known/jwks.json",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": [SUPPORTED_SCOPE],
        # Every authorization response carries `iss` (RFC 9207); ChatGPT then uses its
        # stable callback address.
        "authorization_response_iss_parameter_supported": True,
    }


def _allowed_redirect_uris() -> set[str]:
    return set(settings.oauth_allowed_redirect_uris) | SUPPORTED_REDIRECT_URIS


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _create_refresh_token(
    *,
    session: SessionDep,
    user_id: uuid.UUID,
    company_id: uuid.UUID,
    client_id: str,
    scope: str | None,
    resource: str,
) -> str:
    token = secrets.token_urlsafe(64)
    refresh_token = OAuthRefreshToken(
        token_hash=_hash_token(token),
        client_id=client_id,
        company_id=company_id,
        user_id=user_id,
        scope=scope or SUPPORTED_SCOPE,
        resource=resource,
        expires_at=datetime.now(UTC) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
    )
    session.add(refresh_token)
    return token


@router.get("/.well-known/oauth-authorization-server")
def oauth_authorization_server_metadata() -> Mapping[str, object]:
    return _metadata()


@router.get("/.well-known/openid-configuration")
def openid_configuration() -> Mapping[str, object]:
    return _metadata()


@router.get("/.well-known/jwks.json")
def jwks() -> Mapping[str, object]:
    return security.oauth_jwks()


@router.post("/oauth/register", response_model=OAuthClientRegistrationResponse)
async def register_oauth_client(
    request: Request,
    session: SessionDep,
    body: OAuthClientRegistrationRequest,
) -> OAuthClientRegistrationResponse:
    logger.info("OAuth DCR request body: %s", (await request.body()).decode("utf-8"))
    logger.info(
        "OAuth DCR parsed metadata: redirect_uris=%s grant_types=%s "
        "response_types=%s token_endpoint_auth_method=%s scope=%s",
        body.redirect_uris,
        body.grant_types,
        body.response_types,
        body.token_endpoint_auth_method,
        body.scope,
    )
    if not body.redirect_uris:
        logger.warning("OAuth DCR rejected: redirect_uris is required")
        raise HTTPException(status_code=400, detail="redirect_uris is required")

    allowed_redirect_uris = _allowed_redirect_uris()
    invalid_redirects = [
        uri
        for uri in body.redirect_uris
        if not oauth_redirects.may_register(uri, allowed_redirect_uris)
    ]
    if invalid_redirects:
        logger.warning(
            "OAuth DCR rejected: unsupported redirect_uri values=%s allowed=%s",
            invalid_redirects,
            sorted(allowed_redirect_uris),
        )
        raise HTTPException(status_code=400, detail="Unsupported redirect_uri")

    token_auth_method = body.token_endpoint_auth_method or "none"
    if token_auth_method != "none":
        logger.warning(
            "OAuth DCR rejected: unsupported token_endpoint_auth_method=%s",
            token_auth_method,
        )
        raise HTTPException(
            status_code=400,
            detail="Only public PKCE clients are supported",
        )

    grant_types = body.grant_types or ["authorization_code"]
    response_types = body.response_types or ["code"]
    unsupported_grants = set(grant_types) - SUPPORTED_GRANT_TYPES
    unsupported_responses = set(response_types) - SUPPORTED_RESPONSE_TYPES
    if (
        "authorization_code" not in grant_types
        or unsupported_grants
        or unsupported_responses
    ):
        logger.warning(
            "OAuth DCR rejected: unsupported grant_types=%s response_types=%s",
            grant_types,
            response_types,
        )
        raise HTTPException(status_code=400, detail="Unsupported client metadata")

    client = OAuthClient(
        client_id=secrets.token_urlsafe(32),
        client_name=body.client_name or "Claude",
        redirect_uris=body.redirect_uris,
        grant_types=grant_types,
        response_types=response_types,
        scope=body.scope or SUPPORTED_SCOPE,
        token_endpoint_auth_method=token_auth_method,
        raw_metadata=body.model_dump(mode="json"),
    )
    session.add(client)
    session.commit()
    return OAuthClientRegistrationResponse(
        client_id=client.client_id,
        client_id_issued_at=int(client.created_at.timestamp()),
        client_name=client.client_name,
        redirect_uris=client.redirect_uris,
        grant_types=client.grant_types,
        response_types=client.response_types,
        scope=client.scope,
        token_endpoint_auth_method=client.token_endpoint_auth_method,
    )


@router.get("/oauth/authorize", response_class=RedirectResponse, status_code=302)
def authorize(
    session: SessionDep, request: Annotated[ConnectionRequest, Query()]
) -> RedirectResponse:
    """Send the person to the web app's page where they answer the assistant. A request
    that is not valid goes nowhere."""
    checked(session, request)
    return RedirectResponse(assistant_connection.connect_url(request), status_code=302)


def _verify_pkce(*, code_verifier: str, code_challenge: str) -> bool:
    try:
        verifier_bytes = code_verifier.encode("ascii")
    except UnicodeEncodeError:
        return False
    digest = hashlib.sha256(verifier_bytes).digest()
    expected = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return secrets.compare_digest(expected, code_challenge)


def _is_expired(expires_at: datetime, now: datetime) -> bool:
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    return expires_at < now


def _oauth_token_response(
    *,
    subject: uuid.UUID,
    audience: str,
    issuer: str,
    client_id: str,
    scope: str,
    expires_delta: timedelta,
    refresh_token: str | None = None,
) -> JSONResponse:
    access_token, expires_at = security.create_oauth_access_token(
        subject=subject,
        audience=audience,
        issuer=issuer,
        client_id=client_id,
        scope=scope,
        expires_delta=expires_delta,
    )
    body: dict[str, object] = {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": int(expires_delta.total_seconds()),
        "expires_at": int(expires_at),
        "scope": scope,
    }
    if refresh_token:
        body["refresh_token"] = refresh_token
    return JSONResponse(body)


@router.post("/oauth/token")
def token(
    session: SessionDep,
    grant_type: Annotated[str, Form()],
    client_id: Annotated[str, Form()],
    code: Annotated[str | None, Form()] = None,
    redirect_uri: Annotated[str | None, Form()] = None,
    code_verifier: Annotated[str | None, Form()] = None,
    refresh_token: Annotated[str | None, Form()] = None,
) -> JSONResponse:
    if grant_type == "refresh_token":
        if not refresh_token:
            raise HTTPException(status_code=400, detail="Missing refresh_token")

        stored_refresh_token = session.get(
            OAuthRefreshToken, _hash_token(refresh_token)
        )
        now = datetime.now(UTC)
        if (
            stored_refresh_token is None
            or stored_refresh_token.client_id != client_id
            or stored_refresh_token.revoked_at is not None
            or _is_expired(stored_refresh_token.expires_at, now)
        ):
            raise HTTPException(status_code=400, detail="Invalid refresh_token")

        stored_refresh_token.revoked_at = now
        rotated_refresh_token = _create_refresh_token(
            session=session,
            user_id=stored_refresh_token.user_id,
            company_id=stored_refresh_token.company_id,
            client_id=stored_refresh_token.client_id,
            scope=stored_refresh_token.scope,
            resource=stored_refresh_token.resource,
        )
        session.add(stored_refresh_token)
        session.commit()

        expires_delta = timedelta(minutes=settings.OAUTH_ACCESS_TOKEN_EXPIRE_MINUTES)
        return _oauth_token_response(
            subject=stored_refresh_token.user_id,
            audience=stored_refresh_token.resource,
            issuer=_issuer(),
            client_id=stored_refresh_token.client_id,
            scope=stored_refresh_token.scope or SUPPORTED_SCOPE,
            expires_delta=expires_delta,
            refresh_token=rotated_refresh_token,
        )

    if grant_type != "authorization_code":
        raise HTTPException(status_code=400, detail="Unsupported grant_type")
    if not code or not redirect_uri or not code_verifier:
        raise HTTPException(status_code=400, detail="Missing authorization code fields")

    auth_code = session.get(OAuthAuthorizationCode, code)
    now = datetime.now(UTC)
    if (
        auth_code is None
        or auth_code.client_id != client_id
        or auth_code.redirect_uri != redirect_uri
        or auth_code.consumed_at is not None
        or _is_expired(auth_code.expires_at, now)
    ):
        raise HTTPException(status_code=400, detail="Invalid authorization code")

    if not _verify_pkce(
        code_verifier=code_verifier,
        code_challenge=auth_code.code_challenge,
    ):
        raise HTTPException(status_code=400, detail="Invalid code_verifier")

    auth_code.consumed_at = now
    client = session.get(OAuthClient, client_id)
    refresh_token_value = None
    if client and "refresh_token" in client.grant_types:
        refresh_token_value = _create_refresh_token(
            session=session,
            user_id=auth_code.user_id,
            company_id=auth_code.company_id,
            client_id=auth_code.client_id,
            scope=auth_code.scope,
            resource=auth_code.resource,
        )
    session.add(auth_code)
    session.commit()

    expires_delta = timedelta(minutes=settings.OAUTH_ACCESS_TOKEN_EXPIRE_MINUTES)
    return _oauth_token_response(
        subject=auth_code.user_id,
        audience=auth_code.resource,
        issuer=_issuer(),
        client_id=auth_code.client_id,
        scope=auth_code.scope or SUPPORTED_SCOPE,
        expires_delta=expires_delta,
        refresh_token=refresh_token_value,
    )
