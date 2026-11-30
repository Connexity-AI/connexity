"""An assistant's request to connect, from `/oauth/authorize` to the person's answer.

The request travels in the address of the web app's `/connect` page and is checked in
full on every step; nothing is stored until the person allows it
(plans/2026-11-30-connect-another-assistant.md).
"""

from urllib.parse import parse_qs, urlencode

from pydantic import BaseModel
from sqlmodel import Session

from app import crud
from app.core import oauth_redirects
from app.core.config import settings
from app.models import OAuthClient, User

SUPPORTED_SCOPE = "mcp:access"
DEFAULT_SITE_URL = "http://localhost:3000"


class InvalidConnectionRequestError(ValueError):
    """The request names no assistant Connexity can connect; its text says why."""


class ConnectionRequest(BaseModel):
    """What an assistant sends to `/oauth/authorize`."""

    response_type: str = ""
    client_id: str = ""
    redirect_uri: str = ""
    code_challenge: str = ""
    code_challenge_method: str = ""
    scope: str | None = None
    state: str | None = None
    resource: str | None = None

    def query(self) -> str:
        """The request as a query string, without what it does not have."""
        return urlencode({k: v for k, v in self.model_dump().items() if v})


def request_from_query(query: str) -> ConnectionRequest:
    """The request's own fields out of a query string; anything else is left out."""
    values = parse_qs(query)
    return ConnectionRequest(
        **{
            name: values[name][0]
            for name in ConnectionRequest.model_fields
            if name in values
        }
    )


def site_url() -> str:
    return settings.public_site_url or DEFAULT_SITE_URL


def connect_url(request: ConnectionRequest, *, error: str | None = None) -> str:
    """The web app's page where the person answers the request."""
    extra = f"&{urlencode({'error': error})}" if error else ""
    return f"{site_url()}/connect?{request.query()}{extra}"


def _resource(request: ConnectionRequest) -> str | None:
    asked = (request.resource or "").strip()
    return asked or settings.oauth_default_resource_url


def check_request(*, session: Session, request: ConnectionRequest) -> OAuthClient:
    """The assistant the request is from.

    Raises:
        InvalidConnectionRequestError: when any part of it is not valid.
    """
    if request.response_type != "code":
        raise InvalidConnectionRequestError("Unsupported response_type")
    if not _resource(request):
        raise InvalidConnectionRequestError("Missing resource")
    if not request.code_challenge:
        raise InvalidConnectionRequestError("Missing code_challenge")
    if request.code_challenge_method != "S256":
        raise InvalidConnectionRequestError("Unsupported code_challenge_method")
    client = session.get(OAuthClient, request.client_id)
    if client is None:
        raise InvalidConnectionRequestError("Unknown client_id")
    if not oauth_redirects.matches_registered(
        request.redirect_uri, client.redirect_uris
    ):
        raise InvalidConnectionRequestError("Invalid redirect_uri")
    return client


def allow(*, session: Session, request: ConnectionRequest, user: User) -> str:
    """Where to send the person once they allowed it: the assistant's callback, with its
    code. The caller has checked the request."""
    code = crud.create_authorization_code(
        session=session,
        user=user,
        client_id=request.client_id,
        redirect_uri=request.redirect_uri,
        scope=request.scope or SUPPORTED_SCOPE,
        resource=_resource(request) or "",
        code_challenge=request.code_challenge,
        code_challenge_method=request.code_challenge_method,
    )
    return _callback(request, {"code": code})


def cancel(*, request: ConnectionRequest) -> str:
    """Where to send the person who declined, telling the assistant as OAuth does."""
    return _callback(request, {"error": "access_denied"})


def _callback(request: ConnectionRequest, answer: dict[str, str]) -> str:
    params = answer | {"iss": settings.oauth_issuer_url}
    if request.state:
        params["state"] = request.state
    separator = "&" if "?" in request.redirect_uri else "?"
    return f"{request.redirect_uri}{separator}{urlencode(params)}"
