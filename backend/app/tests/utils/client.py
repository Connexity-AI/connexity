"""The test client most tests use: it names a workspace the way the web app does."""

from typing import Any

import httpx
import jwt
from fastapi.testclient import TestClient

from app.api.deps import WORKSPACE_HEADER
from app.core.config import settings


class WorkspaceClient(TestClient):
    """Names the workspace its session was opened in (the cookie's `cid`) on every
    request that names none, as a page of that workspace would. It never reads the one
    the person opened last, so a test that switches must use the new session or name the
    workspace itself. `test_request_workspace.py` covers a request that names none."""

    def request(self, method: str, url: Any, **kwargs: Any) -> httpx.Response:  # type: ignore[override]
        headers = httpx.Headers(kwargs.get("headers"))
        token = (kwargs.get("cookies") or {}).get(settings.AUTH_COOKIE)
        if token and WORKSPACE_HEADER not in headers:
            claims = _claims(token)
            if claims.get("cid"):
                headers[WORKSPACE_HEADER] = claims["cid"]
                kwargs["headers"] = headers
        return super().request(method, url, **kwargs)


def _claims(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, options={"verify_signature": False})
    except jwt.InvalidTokenError:
        return {}
