"""The web app's page where a person answers an assistant that asks to connect.

`/oauth/authorize` sends the browser to the web app's `/connect` with the request in its
address; these routes read it, allow it or cancel it. They need no workspace: an
assistant reaches every workspace its person can.
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser, SessionDep
from app.core.assistant_names import product_name
from app.models import OAuthClient
from app.services import assistant_connection
from app.services.assistant_connection import (
    ConnectionRequest,
    InvalidConnectionRequestError,
)

router = APIRouter(prefix="/assistant-connection", tags=["assistantConnection"])


class ConnectionRequestPublic(BaseModel):
    assistant: str = Field(description="The name of the assistant that asks")


class ConnectionAnswer(BaseModel):
    return_to: str = Field(
        description="The assistant's own callback address, where the person goes next"
    )


def checked(session: SessionDep, request: ConnectionRequest) -> OAuthClient:
    try:
        return assistant_connection.check_request(session=session, request=request)
    except InvalidConnectionRequestError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("", response_model=ConnectionRequestPublic)
def read_request(
    session: SessionDep, request: Annotated[ConnectionRequest, Query()]
) -> ConnectionRequestPublic:
    """Which assistant asks, or 400 for a request that is not valid."""
    client = checked(session, request)
    return ConnectionRequestPublic(assistant=product_name(client.client_name))


@router.post("/allow", response_model=ConnectionAnswer)
def allow_request(
    session: SessionDep, current_user: CurrentUser, request: ConnectionRequest
) -> ConnectionAnswer:
    """The signed-in person allowed it."""
    checked(session, request)
    return ConnectionAnswer(
        return_to=assistant_connection.allow(
            session=session, request=request, user=current_user
        )
    )


@router.post("/cancel", response_model=ConnectionAnswer)
def cancel_request(session: SessionDep, request: ConnectionRequest) -> ConnectionAnswer:
    """The person declined. No sign-in is needed to say no."""
    checked(session, request)
    return ConnectionAnswer(return_to=assistant_connection.cancel(request=request))
