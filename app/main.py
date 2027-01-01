import uvicorn
from starlette.responses import JSONResponse

from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI

from app.mcp_server import mcp
from app.audit.auth_audit_middleware import AuthenticationAuditMiddleware
from app.audit.rate_limit_middleware import RateLimitMiddleware
from app.audit.routes.reporting import router as audit_reporting_router
from app.config.settings import settings


# Create the MCP Streamable HTTP application.
mcp_app = AuthenticationAuditMiddleware(
    mcp.streamable_http_app()
)


# Retrieve the registered rate-limit middleware.
rate_limit_middleware = next(
    middleware
    for middleware in mcp._lowlevel_server.middleware
    if isinstance(middleware, RateLimitMiddleware)
)


# Manage application and MCP session lifecycle.
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:

    try:
        async with mcp.session_manager.run():
            yield

    finally:
        await rate_limit_middleware.rate_limiter.close()


class RequestSizeLimitMiddleware:
    """Enforce request-body size limits for MCP requests."""

    MAX_BODY_SIZE = 1 * 1024 * 1024  # 1 MB

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http" or scope["path"] != "/mcp":
            await self.app(scope, receive, send)
            return

        body = bytearray()

        while True:
            message = await receive()

            if message["type"] == "http.disconnect":
                return

            if message["type"] != "http.request":
                continue

            body.extend(message.get("body", b""))

            if len(body) > self.MAX_BODY_SIZE:
                response = JSONResponse(
                    status_code=413,
                    content={
                        "success": False,
                        "error": "Request body too large.",
                    },
                )

                await response(scope, receive, send)
                return

            if not message.get("more_body", False):
                break

        body_sent = False

        async def receive_body():
            nonlocal body_sent

            if not body_sent:
                body_sent = True

                return {
                    "type": "http.request",
                    "body": bytes(body),
                    "more_body": False,
                }

            return await receive()

        await self.app(scope, receive_body, send)

    def __init__(self, app):
        self.app = app

mcp_app = RequestSizeLimitMiddleware(mcp_app)

# Create the main FastAPI application.
app = FastAPI(
    title="MediAssist MCP Server",
    description="MCP integration service for MediAssist healthcare platform.",
    version="1.0.0",
    lifespan=lifespan,
)


# Health check endpoint.
@app.get("/health")
async def health_check():

    return {
        "success": True,
        "service": "MediAssist MCP Server",
        "status": "running"
    }

# Internal audit reporting endpoints.
app.include_router(audit_reporting_router)

# Mount the MCP application.
# Keep this after the normal FastAPI routes.
app.mount("/", mcp_app)


if __name__ == "__main__":
    reload_enabled = (
        settings.app_env.lower() == "development"
        and settings.app_host.lower() in {"localhost", "127.0.0.1", "::1"}
    )

    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=reload_enabled,
    )
