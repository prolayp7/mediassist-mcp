import logging
from typing import Any

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.types import CallToolResult, TextContent

from app.config.settings import settings
from app.core.rate_limiter import RedisRateLimiter


logger = logging.getLogger(__name__)


class RateLimitMiddleware:
    """Enforce per-user, per-tool MCP rate limits using Redis."""

    TOOL_LIMITS = {
        "mcp_server_status": settings.mcp_status_rate_limit,
        "search_doctors": settings.mcp_doctor_search_rate_limit,
        "doctor_availability": settings.mcp_availability_rate_limit,
        "book_appointment": settings.mcp_booking_rate_limit,
    }

    def __init__(self) -> None:
        self.rate_limiter = RedisRateLimiter()

    async def __call__(
        self,
        ctx: Any,
        call_next: Any,
    ) -> Any:

        if ctx.method != "tools/call":
            return await call_next(ctx)

        params = ctx.params or {}
        tool_name = params.get("name")

        if tool_name not in self.TOOL_LIMITS and tool_name not in {
            "patient_profile",
            "my_appointments",
            "consultation_status",
        }:
            logger.warning("Unknown MCP tool requested.")
            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text="Unknown tool.",
                    )
                ],
                isError=True,
            )

        access_token = get_access_token()

        if access_token is None:
            return await call_next(ctx)

        user_id = str(access_token.client_id)

        limit = self.TOOL_LIMITS.get(
            tool_name,
            settings.mcp_default_tool_rate_limit,
        )

        try:
            allowed = await self.rate_limiter.is_allowed(
                user_id=user_id,
                tool_name=tool_name,
                limit=limit,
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