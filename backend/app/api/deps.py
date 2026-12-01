import contextlib
import uuid
from collections.abc import Generator
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import (
    APIKeyCookie,
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlmodel import Session

from app.core import security
from app.core.assistant_names import product_name
from app.core.config import settings
from app.core.db import engine
from app.models import TokenPayload, User
from app.models.company import Company
from app.models.mcp import GUIDE_WORKSPACES, McpErrorDetail
from app.models.personal_access_token import PERSONAL_ACCESS_TOKEN_PREFIX

cookie_scheme = APIKeyCookie(name=settings.AUTH_COOKIE, auto_error=False)
bearer_scheme = HTTPBearer(auto_error=False)


def get_db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
CookieDep = Annotated[str | None, Depends(cookie_scheme)]
BearerDep = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def get_current_user(session: SessionDep, cookie: CookieDep, bearer: BearerDep) -> User:
    token = cookie or (bearer.credentials if bearer else None)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    try:
        payload = jwt.decode(
            token, settings.JWT_SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except (InvalidTokenError, ValidationError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )

    user = session.get(User, token_data.sub)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")

    if token_data.sv != user.session_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Signed out; please log in again",
        )

    # The token names the workspace that was open when it was issued. It stays valid
    # while the person is still a member of that workspace, or after that workspace
    # was deleted while they reach another. It scopes nothing: each request names
    # its workspace (`get_current_company_id`).
    if not _is_member(session=session, user=user, cid=token_data.cid):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Workspace access changed; please log in again",
        )

    return user


def _is_member(*, session: Session, user: User, cid: str | None) -> bool:
    """Whether the person still belongs to the token's workspace and to the one they
    opened last."""
    from app import crud

    if cid is None:
        return False
    try:
        workspace_id = uuid.UUID(cid)
    except ValueError:
        return False
    needed = {workspace_id, user.company_id}
    token_workspace = session.get(Company, workspace_id)
    if token_workspace is not None and token_workspace.deleted_at is not None:
        # A deleted workspace is not a change to the person's access: the session
        # goes on in the workspace they opened last, when they reach one. The web
        # app tells them (`components/shell/workspace-deleted.tsx`).
        needed = {user.company_id}
    if crud.is_member_of_all(session=session, user=user, workspace_ids=needed):
        return True
    # A person who reaches no workspace at all has none to open. An Admin of an
    # agency is let in all the same, to create its next workspace and reach its
    # settings; a route scoped to a workspace has none they could name.
    return not crud.list_accessible_workspaces(
        session=session, user=user
    ) and crud.may_be_without_a_workspace(session=session, user=user)


CurrentUser = Annotated[User, Depends(get_current_user)]


WORKSPACE_HEADER = "X-Workspace-Id"
NO_WORKSPACE_NAMED = f"Name the workspace in the {WORKSPACE_HEADER} header."

# Left out of the schema: the web app adds it to every request in one place, so the
# generated calls do not each ask for it.
WorkspaceHeader = Annotated[
    str | None, Header(alias=WORKSPACE_HEADER, include_in_schema=False)
]


def get_current_company_id(
    session: SessionDep, current_user: CurrentUser, named: WorkspaceHeader = None
) -> uuid.UUID:
    """The workspace the request names, which every workspace route is scoped to
    (plans/2026-11-30-request-names-workspace.md). Nothing falls back to the one the
    person opened last: that would show one workspace's data on another's page.

    A workspace they cannot reach answers the same as one that does not exist."""
    from app import crud

    if not named:
        raise HTTPException(status_code=400, detail=NO_WORKSPACE_NAMED)
    workspace_id: uuid.UUID | None = None
    with contextlib.suppress(ValueError):
        workspace_id = uuid.UUID(named)
    if workspace_id is None or not crud.is_member_of_all(
        session=session, user=current_user, workspace_ids={workspace_id}
    ):
        raise HTTPException(status_code=404, detail="Workspace not found")
    return workspace_id


CurrentCompany = Annotated[uuid.UUID, Depends(get_current_company_id)]


def require_mcp_user(request: Request, session: SessionDep, bearer: BearerDep) -> User:
    """The person an MCP call acts for: an OAuth access token or a personal one."""
    token = bearer.credentials if bearer else None
    audience = settings.oauth_default_resource_url
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    if token.startswith(PERSONAL_ACCESS_TOKEN_PREFIX):
        return _personal_token_user(request=request, session=session, token=token)
    if not audience:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="MCP OAuth audience is not configured",
        )

    try:
        payload = jwt.decode(
            token,
            security.oauth_public_key(),
            algorithms=[security.OAUTH_ALGORITHM],
            audience=audience,
            issuer=settings.oauth_issuer_url,
        )
        token_data = TokenPayload(**payload)
    except (InvalidTokenError, ValidationError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
        )

    # Which assistant (OAuth client) is calling, for records of who did what.
    client_id = payload.get("client_id")
    request.state.mcp_client_id = client_id if isinstance(client_id, str) else None

    scopes = payload.get("scope")
    if not isinstance(scopes, str) or "mcp:access" not in scopes.split():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
        )
    if not token_data.sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
        )

    try:
        user_id = uuid.UUID(token_data.sub)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
        )

    user = session.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
        )
    return user


def _personal_token_user(*, request: Request, session: Session, token: str) -> User:
    from app import crud

    row = crud.use_personal_access_token(session=session, token=token)
    user = session.get(User, row.user_id) if row else None
    if row is None or user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
        )
    request.state.mcp_client_id = None
    request.state.mcp_token_name = row.name
    return user


McpCurrentUser = Annotated[User, Depends(require_mcp_user)]


def mcp_assistant_name(
    request: Request, session: SessionDep, _user: McpCurrentUser
) -> str | None:
    """The name of the assistant making this MCP call: its product name ("Claude Code"),
    or its personal access token's name, which is the person's own and never shortened."""
    from app.models.oauth import OAuthClient

    token_name = getattr(request.state, "mcp_token_name", None)
    if isinstance(token_name, str) and token_name.strip():
        return token_name.strip()[:255]
    client_id = getattr(request.state, "mcp_client_id", None)
    if not client_id:
        return None
    client = session.get(OAuthClient, client_id)
    name = (client.client_name or "").strip() if client else ""
    return product_name(name) if name else None


McpAssistantName = Annotated[str | None, Depends(mcp_assistant_name)]


def require_mcp_workspace(
    session: SessionDep, current_user: McpCurrentUser, workspace_id: uuid.UUID
) -> Company:
    """The workspace an MCP call is scoped to, if the person can reach it.

    A workspace they cannot reach answers the same as one that does not exist.
    """
    from app import crud

    workspace = crud.get_accessible_workspace(
        session=session, user=current_user, workspace_id=workspace_id
    )
    if workspace is None:
        raise HTTPException(
            status_code=404,
            detail=McpErrorDetail(
                error="Workspace not found",
                next_steps=[
                    "Call `list_workspaces` to see the workspaces you can reach, "
                    "then pass one of their ids as `workspace_id`."
                ],
                guide=GUIDE_WORKSPACES,
            ).model_dump(),
        )
    return workspace


McpWorkspaceDep = Annotated[Company, Depends(require_mcp_workspace)]


def require_approver(session: Session, user: User, company_id: uuid.UUID) -> None:
    """Refuse a critical decision (archiving or unarchiving an issue, changing a
    check) for a person who cannot approve in this workspace, naming who can."""
    from app import crud

    workspace = session.get(Company, company_id)
    if workspace is None or crud.can_approve_in(
        session=session, user=user, workspace=workspace
    ):
        return
    asking = crud.approver_names(session=session, workspace=workspace)
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"This needs someone who can approve. Ask {asking}.",
    )
