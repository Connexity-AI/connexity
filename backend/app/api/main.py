from typing import Any

from fastapi import APIRouter

from app.api.routes import (
    agencies,
    agent_list,
    alerts,
    assistant_connection,
    billing,
    call_screen,
    calls,
    checks,
    clarifications,
    component_versions,
    dashboard,
    google_auth,
    health,
    ingest,
    integrations,
    internal,
    invites,
    issues,
    login,
    mcp,
    oauth,
    onboarding,
    password_reset,
    personal_access_tokens,
    readiness,
    slack,
    spec,
    tests_tab,
    tool_backends,
    users,
    webhooks,
    work,
    workspace_calls,
    workspace_deletions,
    workspaces,
)
from app.models import ErrorResponse

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    status: {"model": ErrorResponse} for status in (400, 401, 403, 404, 409, 422, 500)
}

api_router = APIRouter(responses=ERROR_RESPONSES)
api_router.include_router(login.router)
api_router.include_router(agencies.router)
api_router.include_router(invites.router)
api_router.include_router(billing.router)
api_router.include_router(slack.router)
api_router.include_router(slack.callback_router)
api_router.include_router(workspace_deletions.router)
api_router.include_router(google_auth.router)
api_router.include_router(password_reset.router)
api_router.include_router(users.router)
api_router.include_router(workspaces.router)
api_router.include_router(readiness.router)
api_router.include_router(dashboard.router)
api_router.include_router(onboarding.router)
api_router.include_router(personal_access_tokens.router)
api_router.include_router(assistant_connection.router)
api_router.include_router(mcp.router)
api_router.include_router(agent_list.router)
api_router.include_router(clarifications.router)
api_router.include_router(work.router)
api_router.include_router(integrations.router)
api_router.include_router(workspace_calls.router)
api_router.include_router(call_screen.router)
api_router.include_router(calls.router)
api_router.include_router(ingest.router)
api_router.include_router(ingest.tokens_router)
api_router.include_router(webhooks.router)
api_router.include_router(internal.router)
api_router.include_router(tool_backends.router)
api_router.include_router(component_versions.router)
api_router.include_router(checks.router)
api_router.include_router(issues.router)
api_router.include_router(alerts.router)
api_router.include_router(spec.router)
api_router.include_router(tests_tab.router)

root_router = APIRouter()
root_router.include_router(health.router)
root_router.include_router(oauth.router)
