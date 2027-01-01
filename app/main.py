import os

import uvicorn

from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI

from app.mcp_server import mcp
from app.audit.auth_audit_middleware import AuthenticationAuditMiddleware
from app.audit.rate_limit_middleware import RateLimitMiddleware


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


# Mount the MCP application.
# Keep this after the normal FastAPI routes.
app.mount("/", mcp_app)


if __name__ == "__main__":

    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "8001"))

    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        reload=True
    )