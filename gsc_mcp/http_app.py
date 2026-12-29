"""ASGI app for remote deployments: health check and bearer-token protection."""

from __future__ import annotations

import hmac

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from gsc_mcp.config import Settings

HEALTH_PATH = "/health"


class BearerTokenMiddleware:
    """Require ``Authorization: Bearer <token>`` on every path except /health."""

    def __init__(self, app: ASGIApp, token: str) -> None:
        self._app = app
        self._token = token.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] == HEALTH_PATH:
            await self._app(scope, receive, send)
            return

        header = dict(scope["headers"]).get(b"authorization", b"")
        scheme, _, supplied = header.partition(b" ")
        if scheme.lower() == b"bearer" and hmac.compare_digest(
            supplied.strip(), self._token
        ):
            await self._app(scope, receive, send)
            return

        response = JSONResponse(
            {"error": "unauthorized"},
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
        await response(scope, receive, send)


def create_http_app(mcp: FastMCP, settings: Settings) -> ASGIApp:
    """Build the streamable-http app, failing closed when auth is required."""
    if settings.require_auth and not settings.auth_token:
        raise ValueError(
            "MCP_AUTH_TOKEN is required when MCP_REQUIRE_AUTH=true. "
            "Generate one with: openssl rand -hex 32"
        )

    @mcp.custom_route(HEALTH_PATH, methods=["GET"])
    async def health(_: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    app: ASGIApp = mcp.streamable_http_app()
    if settings.auth_token:
        app = BearerTokenMiddleware(app, settings.auth_token)
    return app
