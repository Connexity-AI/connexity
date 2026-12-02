"""Routes for Connexity's own infrastructure, not for people or assistants.

`POST /internal/calls/pull` runs the scheduled call pull. Cloud Scheduler calls it
every minute with a Google-signed identity token; nothing else can. Hidden from the
OpenAPI schema and the generated client.
"""

import logging
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException

from app.api.deps import SessionDep
from app.core.config import settings
from app.crud.test_run import fail_stale_runs
from app.services.alert_sending import run_alerts
from app.services.alerts import record_spikes
from app.services.billing_notify import run_notifications
from app.services.call_pull import PullRun, run_pull
from app.services.feedback import post_unsent
from app.services.provider_cost import read_provider_costs
from app.services.top_up import run_auto_top_ups

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/internal", tags=["internal"], include_in_schema=False)

GOOGLE_CERTS = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")

_NOT_FOUND = HTTPException(status_code=404, detail="Not Found")
_REFUSED = HTTPException(status_code=401, detail="Not allowed")


@lru_cache(maxsize=1)
def _google_keys() -> jwt.PyJWKClient:
    # Fetches Google's public keys on first use and caches them.
    return jwt.PyJWKClient(GOOGLE_CERTS, cache_keys=True)


def google_signing_key(token: str) -> object:
    return _google_keys().get_signing_key_from_jwt(token).key


def require_scheduler(
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """Allow only Cloud Scheduler's service account, with a token for this address."""
    audience = settings.CALL_PULL_AUDIENCE
    invoker = settings.CALL_PULL_INVOKER
    if not audience or not invoker:
        raise _NOT_FOUND
    if not authorization or not authorization.lower().startswith("bearer "):
        raise _REFUSED
    token = authorization.split(" ", 1)[1].strip()
    try:
        claims = jwt.decode(
            token,
            key=google_signing_key(token),  # type: ignore[arg-type]
            algorithms=["RS256"],
            audience=audience,
            options={"require": ["exp", "iat", "iss", "aud", "email"]},
        )
    except (jwt.PyJWTError, ValueError) as exc:
        logger.warning("Call pull refused a token: %s", type(exc).__name__)
        raise _REFUSED from exc
    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise _REFUSED
    if claims.get("email") != invoker or claims.get("email_verified") is not True:
        raise _REFUSED


@router.post(
    "/calls/pull", response_model=PullRun, dependencies=[Depends(require_scheduler)]
)
async def pull_calls(session: SessionDep) -> PullRun:
    run = await run_pull(session=session)
    # Each tick also retries assistant feedback that has not reached Notion yet.
    await post_unsent(session=session)
    # And marks failed the test runs whose server stopped, so none reads "running"
    # for good.
    fail_stale_runs(session=session)
    # And, a few times a day, reads what Anthropic billed for the last days.
    await read_provider_costs(session=session)
    # And looks after each agency's money: auto top-up, then the emails about it.
    # Trouble here never stops the pull.
    # And records Spiking for each alert whose line an issue crossed. Trouble here never
    # stops the pull.
    # Then sends what is due, within 15 seconds.
    try:
        record_spikes(session)
        await run_alerts(session)
    except Exception:
        session.rollback()
        logger.exception("The alerts step of the scheduled run failed")
    try:
        await run_auto_top_ups(session=session)
        run_notifications(session=session)
    except Exception:
        session.rollback()
        logger.exception("The billing step of the scheduled run failed")
    return run
