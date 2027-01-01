import asyncio
import logging
from typing import Any

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.types import CallToolResult, TextContent

from app.core.rate_limiter import RedisRateLimiter


logger = logging.getLogger(__name__)


class RateLimitMiddleware:
    """Enforce per-user MCP tool rate limits using Redis."""

    def __init__(self) -> None:
        self.rate_limiter = RedisRateLimiter()

    async def __call__(
        self,
        ctx: Any,
        call_next: Any,
    ) -> Any:

        if ctx.method != "tools/call":
            return await call_next(ctx)

        access_token = get_access_token()

        if access_token is None:
            return await call_next(ctx)

        user_id = access_token.client_id

        try:
            allowed = await self.rate_limiter.is_allowed(
                str(user_id)
            )

        except Exception:
            logger.error("MCP rate-limit service unavailable.")

            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text="Service temporarily unavailable. Please try again later.",
                    )
                ],
                isError=True,
            )

        if not allowed:
            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text="Rate limit exceeded. Please try again later.",
                    )
                ],
                structuredContent={
                    "success": False,
                    "error_category": "rate_limited",
                    "message": "Rate limit exceeded.",
                },
                isError=True,
            )

        return await call_next(ctx)