import asyncio
import json
import logging
from typing import Any

from mcp.server.context import ServerMiddleware
from mcp.server.auth.middleware.auth_context import get_access_token

from app.audit.audit_logger import AuditLogger

logger = logging.getLogger(__name__)


class AuditMiddleware(ServerMiddleware[Any]):
    """Audit MCP tool executions centrally."""

    def __init__(self) -> None:
        self.audit_logger = AuditLogger()

    async def __call__(
        self,
        ctx: Any,
        call_next: Any,
    ) -> Any:

        # Audit only actual tool invocations.
        if ctx.method != "tools/call":
            return await call_next(ctx)

        params = ctx.params or {}

        tool_name = params.get("name")

        if not isinstance(tool_name, str):
            return await call_next(ctx)

        access_token = get_access_token()

        user_id = (
            access_token.client_id
            if access_token is not None
            else None
        )

        loop = asyncio.get_running_loop()
        start_time = loop.time()

        status = "success"
        error_category = None

        try:
            result = await call_next(ctx)

            if getattr(result, "is_error", False):
                status = "failure"
                error_category = "tool_execution_error"

            else:
                # Some tools return {"success": false}
                # instead of raising an exception.
                payload = self._extract_payload(result)

                if isinstance(payload, dict):
                    if payload.get("success") is False:
                        status = "failure"
                        error_category = self._classify_failure(
                            payload.get("message", "")
                        )

            return result

        except Exception as exc:
            status = "failure"
            error_category = self._classify_exception(exc)

            raise

        finally:
            execution_time_ms = int(
                (loop.time() - start_time) * 1000
            )

            try:
                await asyncio.to_thread(
                    self.audit_logger.log_tool_execution,
                    user_id=user_id,
                    tool_name=tool_name,
                    status=status,
                    execution_time_ms=execution_time_ms,
                    error_category=error_category,
                )

            except Exception:
                # Audit failures must not expose internal details
                # or change the tool's execution result.
                logger.exception(
                    "Failed to persist MCP tool audit record."
                )

    @staticmethod
    def _extract_payload(result: Any) -> dict | None:

        structured_content = getattr(
            result,
            "structured_content",
            None,
        )

        if isinstance(structured_content, dict):
            return structured_content

        for item in getattr(result, "content", []):

            text = getattr(item, "text", None)

            if not isinstance(text, str):
                continue

            try:
                payload = json.loads(text)

                if isinstance(payload, dict):
                    return payload

            except (ValueError, TypeError):
                continue

        return None

    @staticmethod
    def _classify_failure(message: Any) -> str:

        message = (
            message.lower()
            if isinstance(message, str)
            else ""
        )

        if "not authorized" in message:
            return "permission_denied"

        if "authentication" in message:
            return "authentication_failed"

        if "not found" in message:
            return "resource_not_found"

        if "invalid" in message:
            return "validation_failed"

        return "tool_execution_error"

    @staticmethod
    def _classify_exception(exc: Exception) -> str:

        from app.clients.mediassist_api import MediAssistAPIError

        if isinstance(exc, PermissionError):
            return "authentication_failed"

        if isinstance(exc, ValueError):
            return "validation_failed"

        if isinstance(exc, MediAssistAPIError):

            if exc.status_code == 401:
                return "authentication_failed"

            if exc.status_code == 403:
                return "permission_denied"

            if exc.status_code == 404:
                return "resource_not_found"

            if exc.status_code == 429:
                return "rate_limited"

            if exc.status_code and exc.status_code >= 500:
                return "upstream_server_error"

            return "api_request_failed"

        return "internal_error"