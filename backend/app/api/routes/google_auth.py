"""Sign in with Google for the web app.

`/start` sends the browser to Google. Google sends it back to `/callback`, which signs
the person in (creating the account and its first workspace for a new email) and hands
the session token to the frontend's `/api/auth/set-cookie`, as the web login does.
A failure goes back to the sign-in page with `?error=google`. A person who started from
an assistant's request to connect (`connect`) goes back to that request either way.
"""

import logging
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import jwt
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from app import crud
from app.api.deps import SessionDep
from app.core import security
from app.core.config import settings
from app.models.user import User
from app.services import google_auth
from app.services.assistant_connection import (
    connect_url,
    request_from_query,
    site_url,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/google", tags=["auth"])

NONCE_COOKIE = "cx_google_nonce"
STATE_TTL = timedelta(minutes=10)
STATE_AUDIENCE = "connexity:google-sign-in"


class GoogleSignInStatus(BaseModel):
    enabled: bool
    password_reset: bool = Field(
        description="Whether the deployment can send the reset email; without it "
        'the sign-in page shows no "Forgot password?"'
    )


@router.get("", response_model=GoogleSignInStatus)
def google_status() -> GoogleSignInStatus:
    """What the sign-in page offers: Google (both Google settings are present) and
    password reset (the deployment can send email)."""
    return GoogleSignInStatus(
        enabled=settings.google_enabled,
        password_reset=settings.password_reset_enabled,
    )


@router.get("/start", response_class=RedirectResponse, status_code=302)
def start(invite: str | None = None, connect: str | None = None) -> RedirectResponse:
    """Send the browser to Google. `invite` is an agency invite's link token: the
    person joins that agency when Google answers with the invited email. `connect` is an
    assistant's request to connect, as a query string: the person goes back to it."""
    if not settings.google_enabled:
        raise HTTPException(status_code=404, detail="Sign-in with Google is not set up")
    nonce = secrets.token_urlsafe(32)
    state = jwt.encode(
        {
            "aud": STATE_AUDIENCE,
            "nonce": nonce,
            **({"invite": invite} if invite else {}),
            **({"connect": request_from_query(connect).query()} if connect else {}),
            "exp": datetime.now(UTC) + STATE_TTL,
        },
        settings.JWT_SECRET_KEY,
        algorithm=security.ALGORITHM,
    )
    response = RedirectResponse(
        google_auth.authorize_url(state=state, nonce=nonce), status_code=302
    )
    response.set_cookie(
        NONCE_COOKIE,
        nonce,
        max_age=int(STATE_TTL.total_seconds()),
        httponly=True,
        secure=settings.ENVIRONMENT != "local",
        samesite="lax",
    )
    return response


@router.get("/callback", response_class=RedirectResponse, status_code=302)
async def callback(
    request: Request,
    session: SessionDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    if not settings.google_enabled:
        raise HTTPException(status_code=404, detail="Sign-in with Google is not set up")
    nonce = _nonce_from_state(state, request.cookies.get(NONCE_COOKIE))
    # Only a state this browser was given is believed.
    connect = _claim_from_state(state, "connect") if nonce is not None else None
    if error or not code or nonce is None:
        logger.info(
            "Google sign-in stopped: error=%s code=%s state_ok=%s",
            error,
            bool(code),
            nonce is not None,
        )
        return _back_to_sign_in(connect)

    try:
        identity = await google_auth.identity_from_code(code=code, nonce=nonce)
    except google_auth.GoogleAuthError as exc:
        logger.warning("Google sign-in failed: %s", exc)
        return _back_to_sign_in(connect)

    invite_token = _claim_from_state(state, "invite")
    if invite_token:
        joined = _join_by_invite(
            session, invite_token, identity.email, identity.full_name
        )
        if isinstance(joined, RedirectResponse):
            return joined
        user = joined
    else:
        user = crud.find_user_by_email_ignoring_case(
            session=session, email=identity.email
        )
    if user is None:
        user = crud.create_google_user(
            session=session, email=identity.email, full_name=identity.full_name
        )
    elif not user.is_active:
        logger.info("Google sign-in refused for an inactive account")
        return _back_to_sign_in(connect)
    elif not crud.has_a_workspace(
        session=session, user=user
    ) and not crud.may_be_without_a_workspace(session=session, user=user):
        logger.info("Google sign-in refused for an account with no workspace")
        return _back_to_sign_in(connect)

    access_token, expires = security.create_session_token(
        user_id=user.id,
        company_id=user.company_id,
        session_version=user.session_version,
    )
    query = urlencode(
        {"access_token": access_token, "expires": expires}
        | ({"connect": connect} if connect else {})
    )
    response = RedirectResponse(
        f"{site_url()}/api/auth/set-cookie?{query}", status_code=302
    )
    response.delete_cookie(NONCE_COOKIE)
    return response


def _claim_from_state(state: str | None, name: str) -> str | None:
    """What `/start` put into the state under this name, once the state is verified."""
    try:
        claims = jwt.decode(
            state or "",
            settings.JWT_SECRET_KEY,
            algorithms=[security.ALGORITHM],
            audience=STATE_AUDIENCE,
        )
    except jwt.InvalidTokenError:
        return None
    claim = claims.get(name)
    return claim if isinstance(claim, str) else None


def _join_by_invite(
    session: SessionDep, token: str, email: str, full_name: str | None
) -> User | RedirectResponse:
    """Join the invite's agency as the Google account, making the account when the
    email has none. A link that no longer works, or a Google account with another
    email, goes back to the invite page, which says so."""
    back = RedirectResponse(
        f"{site_url()}/invite/{token}?error=google", status_code=302
    )
    back.delete_cookie(NONCE_COOKIE)
    invite = crud.find_invite(session=session, token=token)
    if invite is None or invite.email != email.strip().lower():
        return back
    user = crud.find_user_by_email_ignoring_case(session=session, email=email)
    try:
        if user is None:
            return crud.create_invited_user(
                session=session, invite=invite, full_name=full_name, password=None
            )
        if not user.is_active:
            return back
        crud.accept_invite(session=session, invite=invite, user=user)
    except (crud.NoWorkspaceChosenError, crud.WrongEmailError, crud.AccountExistsError):
        return back
    return user


def _nonce_from_state(state: str | None, cookie_nonce: str | None) -> str | None:
    """The nonce, when the state was issued by `/start` to this same browser."""
    if not state or not cookie_nonce:
        return None
    try:
        claims = jwt.decode(
            state,
            settings.JWT_SECRET_KEY,
            algorithms=[security.ALGORITHM],
            audience=STATE_AUDIENCE,
        )
    except jwt.InvalidTokenError:
        return None
    nonce = claims.get("nonce")
    if not isinstance(nonce, str) or not secrets.compare_digest(nonce, cookie_nonce):
        return None
    return nonce


def _back_to_sign_in(connect: str | None = None) -> RedirectResponse:
    url = (
        connect_url(request_from_query(connect), error="google")
        if connect
        else f"{site_url()}/login?error=google"
    )
    response = RedirectResponse(url, status_code=302)
    response.delete_cookie(NONCE_COOKIE)
    return response
